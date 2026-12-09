import csv
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zipfile

from experiments import growth019_baseline_policy as policy
from experiments import growth019_baseline as experiment
from experiments.growth019_baseline_checks import (
    Budget, SafetyFailure, ScientificFailure, bf16_ulp, capture_alignment,
    check_processed, classify_reference, processed_value_matches,
)
from experiments.jobs import growth019_baseline as job
from experiments.runners import launch_colab
from mindscopex_analysis import qwen_scope

import torch


def _model_fixture(criteria, *, shifts=None):
    """Small CPU model exercising the production binary generation helper and actual hooks."""
    cases = list(criteria["cases"].values())
    texts = {text: c["candidate_token_ids"][k]
             for c in cases for k, text in c["candidate_texts"].items()}

    class Tokenizer:
        eos_token_id = pad_token_id = 248044

        def __call__(self, prompt, **kwargs):
            ids = next(c["prompt_token_ids"] for c in cases if c["prompt"] == prompt)
            return dict(input_ids=torch.tensor([ids]), attention_mask=torch.ones(1, len(ids), dtype=torch.long))

        def encode(self, text, *, add_special_tokens=False):
            assert not add_special_tokens
            return texts[text]

        def decode(self, ids, **kwargs):
            return " ".join(map(str, ids))

    class Model(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.layers = torch.nn.ModuleList(torch.nn.Identity() for _ in range(6))
            self.p = torch.nn.Parameter(torch.ones(1))
            self.calls = 0

        def _get_logits_processor(self):
            return [type("PrefixConstrainedLogitsProcessor", (), {})(),
                    type("LogitNormalization", (), {})()]

        def forward(self, input_ids):
            hidden = torch.ones((*input_ids.shape, 2), dtype=torch.bfloat16)
            hidden[..., 0] = -0.0
            return self.layers[5](hidden)

        def generate(self, input_ids, prefix_allowed_tokens_fn, **kwargs):
            self._get_logits_processor()
            self.calls += 1
            assert kwargs["num_beams"] == kwargs["num_return_sequences"] == 1 and kwargs["use_cache"]
            ids = input_ids
            case = next(c for c in cases if c["prompt_token_ids"] == ids[0].tolist())
            correct, lure = case["branch_tokens"]["correct"], case["branch_tokens"]["lure"]
            margin = case["reference"].get("raw_margin", case["reference"].get("first_margin"))
            logits, scores = [], []
            for i in range(5):
                hidden = self(ids if i == 0 else ids[:, -1:])
                allowed = prefix_allowed_tokens_fn(0, ids[0])
                raw = torch.full((1, 248045), -5.0)
                raw[0, correct] = 20.25
                raw[0, lure] = 20.25 + margin
                raw[0, 1] = float(hidden[0, 0, -1])
                if shifts:
                    raw[0, 2] = shifts(self.calls)
                masked = torch.full_like(raw, -math.inf)
                masked[0, allowed] = raw[0, allowed]
                processed = torch.log_softmax(masked, dim=-1)
                ids = torch.cat((ids, processed.argmax(dim=-1, keepdim=True)), dim=1)
                logits.append(raw)
                scores.append(processed)
            return SimpleNamespace(logits=tuple(logits), scores=tuple(scores), sequences=ids)

    return Model().eval(), Tokenizer()


class CriteriaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = policy.build_plan()
        cls.criteria = cls.plan["criteria"]

    def test_preregistered_generation_and_tf_values_reextracted(self):
        refs = {k: Path(v["path"]) for k,v in self.criteria["sources"].items()}
        gen = json.loads(refs["generation"].read_bytes())["rows"][0]
        pilot = json.loads(refs["pilot"].read_bytes())["blocks"]
        with refs["tf_scores"].open() as fp:
            tf = {r["case_id"]:r for r in csv.DictReader(fp) if r["coefficient"] == "0.0"}
        with refs["tf_tokens"].open() as fp:
            tokens = list(csv.DictReader(fp))
        for case_id, case in self.criteria["cases"].items():
            ref = case["reference"]
            if case_id.endswith("019"):
                self.assertEqual(ref["type"], "GENERATION_REFERENCE")
                self.assertEqual(case["candidate_texts"]["lure"], " 28 days")
                self.assertEqual(case["candidate_token_ids"], gen["candidate_token_ids"])
                self.assertEqual(case["prompt_token_ids_sha256"], gen["prompt_sha256"])
                for block in pilot:
                    row = next(r for r in block["rows"] if r["condition_id"] == "baseline")
                    self.assertEqual(ref["generated_token_ids"], row["generated_token_ids"])
                    self.assertEqual(ref["raw_storage_dtype"], row["raw_logits_dtypes"][0])
                for label, tid in case["branch_tokens"].items():
                    branch = next(t for t in gen["branch"]["tokens"] if t["token_id"] == tid)
                    self.assertEqual(ref["raw_logits"][label], branch["raw_logit"])
                    self.assertEqual(ref["processed_scores"][label], branch["processed_score"])
            else:
                orig = tf[case_id]
                self.assertEqual(ref["type"], "TF_FIRST_REFERENCE")
                self.assertEqual(ref["first_margin"], float(orig["first_divergence_margin"]))
                self.assertNotEqual(ref["first_margin"], float(orig["full_margin"]))
                self.assertEqual(case["prompt_token_ids_sha256"], orig["prompt_token_ids_sha256"])
                self.assertEqual(case["first_divergence_zero_based"], int(orig["first_divergence_position"])-1)
                for label in ("correct", "lure"):
                    trace = [row for row in tokens if row["case_id"]==case_id and
                             row["candidate_type"]==label and row["coefficient"]=="0.0"]
                    self.assertEqual([int(t["token_id"]) for t in trace], case["candidate_token_ids"][label])
                    self.assertEqual(ref["branch_logprobs"][label], float(trace[1]["token_logprob"]))
        self.assertEqual({k:r["grade"] for k,r in self.criteria["reference_revision_evidence"].items()},
                         {"model":"R1", "tokenizer":"R0", "sae":"R0"})
        self.assertFalse(self.criteria["strict_same_revision"])

    def test_revision_evidence_grades(self):
        self.assertEqual(policy.revision_grade(None,None),"R0")
        self.assertEqual(policy.revision_grade("snapshot",None),"R1")
        self.assertEqual(policy.revision_grade("snapshot","different"),"R1")
        self.assertEqual(policy.revision_grade("snapshot","snapshot"),"R2")

    def test_bf16_boundaries(self):
        self.assertEqual(bf16_ulp(0), 2**-133)
        self.assertEqual(bf16_ulp(2**-127), 2**-133)
        self.assertEqual(bf16_ulp(2**-126), 2**-133)
        self.assertEqual(bf16_ulp(math.nextafter(16.0, 0)), 0.0625)
        self.assertEqual(bf16_ulp(16), 0.125)
        self.assertEqual(bf16_ulp(-18.875), 0.125)
        with self.assertRaises(ValueError):
            bf16_ulp(math.inf)

    def observed(self, case):
        ref = case["reference"]
        return dict(valid=True, prompt_token_ids=case["prompt_token_ids"],
                    candidate_token_ids=case["candidate_token_ids"],
                    prefix=case["common_prefix_token_ids"], first_divergence=case["first_divergence_zero_based"],
                    allowed=case["allowed_at_divergence"],
                    selected_token_id=ref.get("selected_token_id"), generated_token_ids=ref.get("generated_token_ids"),
                    eos_terminated=True, answer=ref.get("answer"), raw_rank=["correct","lure"],
                    processed_rank=["correct","lure"], raw_logits=ref["raw_logits"] or dict(correct=20, lure=18))

    def test_generation_reference_boundaries_and_precedence(self):
        case = next(iter(self.criteria["cases"].values()))
        row = self.observed(case)
        self.assertEqual(classify_reference(case,row)["margin_tolerance"], 0.25)
        self.assertEqual(classify_reference(case,row)["status"], "REPRODUCED")
        row["raw_logits"] = dict(correct=20.375, lure=18.75)
        self.assertEqual(classify_reference(case,row)["status"], "REPRODUCED")
        row["raw_logits"]["correct"] += 0.125
        self.assertEqual(classify_reference(case,row)["status"], "QUALITATIVE")
        row["generated_token_ids"] = [20]
        self.assertEqual(classify_reference(case,row)["status"], "NOT REPRODUCED")
        row["valid"] = False
        self.assertEqual(classify_reference(case,row)["status"], "INCONCLUSIVE")

    def test_tf_fallback_and_near_zero(self):
        case = list(self.criteria["cases"].values())[1]
        row = self.observed(case)
        result = classify_reference(case,row)
        self.assertEqual(result["status"], "REPRODUCED")
        self.assertEqual(result["ulp_basis"], 20)
        self.assertEqual(result["margin_tolerance"], .25)
        self.assertIsNone(result["candidate_ulp"])
        row["prefix"] = [999]
        self.assertEqual(classify_reference(case,row)["status"], "NOT REPRODUCED")
        ref = dict(case["reference"], first_margin=0.25)
        case = dict(case, reference=ref)
        row = dict(self.observed(case), raw_logits=dict(correct=20, lure=19.875))
        score = classify_reference(case,row)
        self.assertTrue(score["near_zero"])
        self.assertEqual(score["status"], "QUALITATIVE")
        ref["first_margin"] = 0
        score = classify_reference(case,row)
        self.assertTrue(score["reference_tie"])
        self.assertEqual(score["status"], "REPRODUCED")
        ref["type"] = "NEW_L4_BASELINE"
        self.assertEqual(classify_reference(case,row)["status"], "INCONCLUSIVE")

    def test_processed_dtype_mask_rounding_and_nonfinite(self):
        rule = self.criteria["processed_identity"]
        tolerance = rule["epsilon"] * rule["c"]
        self.assertTrue(processed_value_matches(tolerance,0,rule))
        self.assertFalse(processed_value_matches(math.nextafter(tolerance,math.inf),0,rule))
        raw = torch.tensor([[20.25,-2.0,18.875]], dtype=torch.float32)
        processed = torch.log_softmax(torch.tensor([[20.25,-math.inf,18.875]]), dim=1)
        check_processed(raw,processed,[0,2],rule)
        for invalid in (math.inf, math.nan, -5):
            row = processed.clone()
            row[0,1] = invalid
            with self.assertRaises(ScientificFailure):
                check_processed(raw,row,[0,2],rule)
        for invalid in (math.inf, math.nan, -math.inf, -3):
            row = processed.clone()
            row[0,0] = invalid
            with self.assertRaises(ScientificFailure):
                check_processed(raw,row,[0,2],rule)
        with self.assertRaises(ScientificFailure):
            check_processed(raw.bfloat16(),processed.bfloat16(),[0,2],rule)

    def test_budget_blocks_before_call_and_exact_counts(self):
        counts = {"forward":dict(expected=1, maximum=2)}
        budget = Budget(counts)
        operation = Mock(return_value=1)
        self.assertFalse(budget.exact())
        self.assertEqual(budget.call("forward", operation),1)
        self.assertTrue(budget.exact())
        budget.call("forward", operation)
        self.assertFalse(budget.exact())
        with self.assertRaises(SafetyFailure):
            budget.call("forward", operation)
        self.assertEqual(operation.call_count,2)
        self.assertEqual(budget.records["forward"],dict(attempted=3,succeeded=2,blocked=1))

    def test_capture_must_match_layer_step_and_bytes(self):
        base = dict(case_id="019",step=0,mode="prefill",input_ids=[1,2],module="model.layers.5",
                    shape=[1,2,2],dtype="torch.bfloat16",sha256="a")
        self.assertEqual(capture_alignment([base],[base]),"PASS")
        self.assertEqual(capture_alignment(None,[base]),"INCONCLUSIVE")
        for key, value in dict(sha256="b", step=1, mode="decode",module="model.layers.6",input_ids=[2,1]).items():
            with self.subTest(key=key):
                self.assertEqual(capture_alignment([base],[dict(base,**{key:value})]),"FAIL")


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.criteria = policy.build_plan()["criteria"]
        self.budget = Budget(self.criteria["counts"])
        self.backend = object.__new__(experiment.BaselineBackend)
        self.backend.criteria = self.criteria
        self.backend.artifacts = experiment.Artifacts(self.root,self.criteria["artifacts"])
        self.backend.torch = torch
        self.backend.model_object, self.backend.tokenizer = _model_fixture(self.criteria)
        self.backend.processor_object = self.backend.tokenizer
        self.backend.block = self.backend.model_object.layers[5]
        self.backend.layer_path = "layers.5"
        self.backend.initial_hooks = experiment.hook_registry(self.backend.model_object)
        self.backend.metrics = lambda: {"status":"CPU mock"}
        decoder = torch.ones(2,32768,dtype=torch.bfloat16)
        self.backend.sae_object = qwen_scope.QwenScopeSAE(
            "test",5,decoder.T.contiguous(),decoder,torch.zeros(32768,dtype=torch.bfloat16),
            torch.zeros(2,dtype=torch.bfloat16),2,
        )

    def phases(self, callback=None):
        return experiment.run_phases(callback or self.backend,self.criteria,self.budget,self.backend.artifacts.json)

    def test_nonidentity_layer_captures_output_and_zero_edits_same_output(self):
        class NonIdentityLayer(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.frames = []

            def forward(self, hidden):
                output = hidden + 1
                self.frames.append((hidden, output))
                return output

        layer = NonIdentityLayer()
        self.backend.model_object.layers[5] = self.backend.block = layer
        self.backend.initial_hooks = experiment.hook_registry(self.backend.model_object)
        case_id = next(iter(self.criteria["cases"]))
        b = self.backend.generate(case_id, "B", 0, self.budget)
        self.assertEqual(b["status"], "PASS", b.get("error"))
        self.assertEqual(len(layer.frames), len(b["captures"]))
        self.assertEqual(len(layer.frames), 5)
        for (hidden, output), capture in zip(layer.frames, b["captures"], strict=True):
            self.assertFalse(torch.equal(hidden, output))
            self.assertEqual(capture["sha256"], experiment.tensor_bytes(output)[1]["sha256"])
            self.assertNotEqual(capture["sha256"], experiment.tensor_bytes(hidden)[1]["sha256"])

        layer.frames.clear()
        edits = []
        make_hook = qwen_scope.make_feature_steering_hook

        def observed_factory(*args, **kwargs):
            hook = make_hook(*args, **kwargs)

            def observe(module, inputs, output):
                edits.append((module, output))
                return hook(module, inputs, output)

            return observe

        with patch.object(qwen_scope, "make_feature_steering_hook", side_effect=observed_factory):
            c = self.backend.generate(case_id, "C", 0, self.budget)
        self.assertEqual(c["status"], "PASS", c.get("error"))
        self.assertEqual(len(edits), 5)
        for (module, edited_output), (hidden, output) in zip(edits, layer.frames, strict=True):
            self.assertIs(module, layer)
            self.assertIs(edited_output, output)
            self.assertFalse(torch.equal(edited_output, hidden))
        self.assertEqual(capture_alignment(b["captures"], c["captures"]), "PASS")

    def test_effective_processor_order_and_missing_normalization(self):
        model = self.backend.model_object
        mask, normalize = model._get_logits_processor()
        case_id = next(iter(self.criteria["cases"]))
        cases = (([mask, normalize], "PASS"), ([normalize, mask], "FAIL"), ([mask], "FAIL"))
        for repeat, (processors, expected) in enumerate(cases):
            with self.subTest(processors=[type(p).__name__ for p in processors]):
                budget = Budget(self.criteria["counts"])
                with patch.object(model, "_get_logits_processor", return_value=processors):
                    result = self.backend.generate(case_id, "A", repeat, budget)
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["processor_orders"], [[type(p).__name__ for p in processors]])
                if expected == "FAIL":
                    self.assertIn("Unexpected effective logits processor order", result["error"])
                    self.assertEqual(budget.records["forward"]["attempted"], 0)

    def test_forward_outside_generation_is_blocked_before_model_execution(self):
        model = self.backend.model_object
        case_id, case = next(iter(self.criteria["cases"].items()))
        replace_method = experiment.replace_method

        @contextmanager
        def inject_before_generation(obj, name, replacement):
            with replace_method(obj, name, replacement):
                if name == "_get_logits_processor":
                    obj(torch.tensor([case["prompt_token_ids"]]))
                yield

        with patch.object(model, "forward", wraps=model.forward) as actual_forward:
            healthy = self.backend.generate(case_id, "D", 0, self.budget)
            self.assertEqual(healthy["status"], "PASS")
            self.assertEqual(actual_forward.call_count, 5)
            with patch.object(experiment, "replace_method", side_effect=inject_before_generation):
                result = self.phases()
            self.assertEqual(actual_forward.call_count, 5)
        self.assertEqual(result["technical"], "FAIL")
        self.assertEqual(set(result["phases"]), {"A"})
        self.assertIn("extra_forward budget exhausted", result["safety_failure"])
        self.assertEqual(self.budget.records["extra_forward"],
                         dict(attempted=1, succeeded=0, blocked=1))
        self.assertEqual(self.budget.records["forward"],
                         dict(attempted=5, succeeded=5, blocked=0))
        self.assertFalse(result["followup_design_allowed"])

    def test_production_pipeline_and_artifact_recovery(self):
        with patch.object(qwen_scope,"encode_qwen_scope_topk",wraps=qwen_scope.encode_qwen_scope_topk) as enc, \
             patch.object(qwen_scope,"decode_qwen_scope_topk",wraps=qwen_scope.decode_qwen_scope_topk) as dec:
            result = self.phases()
        self.assertEqual(result["technical"],"PASS",result)
        self.assertTrue(result["followup_design_allowed"])
        self.assertEqual(self.backend.model_object.calls,18)
        self.assertEqual(enc.call_count,15)
        self.assertEqual(dec.call_count,15)
        self.assertEqual(result["calls"]["zero_add"]["succeeded"],15)
        case_id = next(iter(self.criteria["cases"]))
        b = json.loads((self.root/f"B-{case_id}-0.json").read_bytes())
        c = json.loads((self.root/f"C-{case_id}-0.json").read_bytes())
        self.assertEqual(len(b["sae"][0]["tokens"]),109)
        self.assertEqual([row["token_id"] for row in b["sae"][0]["tokens"]],
                         self.criteria["cases"][case_id]["prompt_token_ids"])
        self.assertEqual(c["captures"][0]["value_changes"],0)
        self.assertGreater(c["captures"][0]["signed_zero_changes"],0)
        self.assertNotEqual(c["captures"][0]["sha256"],c["captures"][0]["post_sha256"])
        self.assertEqual(c["hook_counts"],dict(registered=1,invoked=5,returned=5,removed=1))
        self.assertEqual(len(list(self.root.glob("*.bin"))),15)
        self.backend.artifacts.finish()
        archive = self.root / "recovery.zip"
        with zipfile.ZipFile(archive,"w") as z:
            for name in self.backend.artifacts.entries:
                z.write(self.root/name,name)
        with zipfile.ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
            for name in self.backend.artifacts.entries:
                self.assertEqual(z.read(name),(self.root/name).read_bytes())
        raw = next(self.root.glob("*.bin")).read_bytes()
        recovered = torch.frombuffer(bytearray(raw),dtype=torch.float32)
        self.assertEqual(recovered.numel(),248045)
        self.assertEqual(experiment.tensor_bytes(recovered)[0],raw)

    def test_phase_a_bit_mismatch_stops_before_capture(self):
        model, tokenizer = _model_fixture(self.criteria, shifts=lambda n: n)
        self.backend.model_object = model
        self.backend.tokenizer = self.backend.processor_object = tokenizer
        self.backend.block = model.layers[5]
        result = self.phases()
        self.assertEqual(set(result["phases"]),{"A"},result)
        self.assertEqual(result["technical"],"FAIL")
        self.assertTrue(all(x["status"]=="INCONCLUSIVE" for x in result["reference"].values()))

    def test_reference_mismatch_does_not_block_bcd(self):
        with patch.object(experiment,"classify_reference",return_value={"status":"NOT REPRODUCED"}):
            result = self.phases()
        self.assertEqual(set(result["phases"]),set("ABCD"),result)
        self.assertEqual(result["technical"],"PASS")
        self.assertFalse(result["followup_design_allowed"])

    def test_b_failure_and_missing_capture_do_not_block_c(self):
        with patch.object(experiment,"sae_measure",side_effect=ScientificFailure("SAE shape failure")):
            result = self.phases()
        self.assertEqual(result["phases"]["B"]["status"],"FAIL")
        self.assertEqual(result["phases"]["C"]["status"],"PASS")
        self.assertEqual(result["phases"]["D"]["status"],"PASS")
        self.assertEqual(result["technical"],"FAIL")

    def test_c_failed_science_allows_restored_d(self):
        with patch.object(experiment.ZeroProbe,"calculate",return_value=torch.ones(2,dtype=torch.bfloat16)):
            result = self.phases()
        self.assertEqual(result["phases"]["C"]["status"],"FAIL")
        self.assertEqual(result["phases"]["D"]["status"],"PASS")
        self.assertEqual(experiment.hook_registry(self.backend.model_object),self.backend.initial_hooks)

    def test_safety_failure_stops_and_preserves_partial_observations(self):
        original = self.backend.generate

        def generate(case, phase, repeat, budget):
            if phase == "B":
                with patch.object(self.backend.artifacts,"tensor",side_effect=SafetyFailure("failure during capture")):
                    return original(case,phase,repeat,budget)
            return original(case,phase,repeat,budget)

        result = self.phases(SimpleNamespace(generate=generate))
        self.assertIn("safety_failure",result)
        self.assertEqual(set(result["phases"]),{"A","B"})
        case = next(iter(self.criteria["cases"]))
        row = json.loads((self.root/f"B-{case}-0.json").read_bytes())
        self.assertEqual(row["status"],"SAFETY FAIL")
        self.assertEqual(row["hook_counts"]["removed"],1)

    def test_absent_b_capture_is_inconclusive_in_c(self):
        original = self.backend.generate
        def wrapper(case,phase,repeat,budget):
            value = original(case,phase,repeat,budget)
            if phase == "B":
                value.update(status="FAIL",captures=[])
            return value
        result = self.phases(SimpleNamespace(generate=wrapper))
        self.assertTrue(all(case["capture_alignment"]=="INCONCLUSIVE"
                            for case in result["phases"]["C"]["cases"].values()))
        self.assertEqual(result["phases"]["D"]["status"],"PASS")

    def test_final_no_hook_score_mismatch_fails_restoration(self):
        model, tokenizer = _model_fixture(self.criteria,shifts=lambda n: n if n > 15 else 0)
        self.backend.model_object = model
        self.backend.tokenizer = self.backend.processor_object = tokenizer
        self.backend.block = model.layers[5]
        result = self.phases()
        self.assertEqual(result["phases"]["C"]["status"],"PASS")
        self.assertEqual(result["phases"]["D"]["status"],"FAIL")
        self.assertEqual(result["technical"],"FAIL")

    def test_all_phases_cannot_pass_with_missing_exact_sae_calls(self):
        with patch.object(experiment,"sae_measure",return_value={}):
            result = self.phases()
        self.assertTrue(all(p["status"]=="PASS" for p in result["phases"].values()))
        self.assertFalse(result["checks"]["exact_runtime_calls"])
        self.assertEqual(result["technical"],"FAIL")

    def test_recovery_byte_budget_precedes_write(self):
        store = experiment.Artifacts(self.root,{"tensor_max_bytes":4,"total_max_bytes":4})
        self.assertRaises(SafetyFailure,store.write,"large",b"12345")
        self.assertFalse((self.root/"large").exists())
        self.assertRaises(SafetyFailure,store.tensor,torch.ones(2),case_id="x",step=0)
        store.write("small",b"1234")
        (self.root/"small").write_bytes(b"3214")
        self.assertRaises(SafetyFailure,store.finish)

    def test_hook_registry_restoration_error(self):
        handle = self.backend.block.register_forward_hook(Mock())
        start = self.backend.initial_hooks
        with self.assertRaises(SafetyFailure):
            self.backend.generate(next(iter(self.criteria["cases"])),"D",0,self.budget)
        handle.remove()
        self.assertEqual(experiment.hook_registry(self.backend.model_object),start)


class PolicyTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        criteria = json.loads((policy.ROOT / policy.CRITERIA).read_bytes())
        files = [policy.CONFIG,policy.DRAFT,policy.CRITERIA]
        files += [Path(v["path"]) for v in criteria["sources"].values()]
        files += [Path("pyproject.toml"),Path("uv.lock")]
        for path in set(files):
            dst = self.root / path
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(policy.ROOT/path,dst)
        self.pending = policy.build_plan(root=self.root)

    def approve(self):
        draft = json.loads((self.root / policy.DRAFT).read_bytes())
        source_sha = policy.build_plan(root=self.root)["source_content_sha256"]
        approval = policy.expected_approval(draft,"2026-12-09",source_sha,risk_accepted=True)
        self.write_approval(approval)
        return approval

    def write_approval(self, approval):
        data = json.dumps(approval).encode()
        (self.root / policy.APPROVAL).write_bytes(data)
        (self.root / policy.REGISTRATION).write_text(policy.digest(data)+"\n")

    def test_pending_and_legacy_entry_points_block_before_work(self):
        self.assertFalse(self.pending["allocation_authorized"])
        with self.assertRaisesRegex(ValueError,"PENDING"):
            policy.require_approved(self.pending)
        with patch.object(policy,"ROOT",self.root), patch.object(job,"ROOT",self.root):
            with self.assertRaisesRegex(ValueError,"PENDING"):
                job.main(["--config",str(self.root/policy.CONFIG),"--output-root",str(self.root/"output")])
        self.assertFalse((self.root/"output").exists())
        for old in (experiment.runtime_smoke.ATTEMPT6_AUTHORIZATION,*experiment.runtime_smoke.RETIRED_AUTHORIZATIONS):
            with self.assertRaisesRegex(ValueError,"own authorization"):
                policy.require_approved(dict(self.pending,authorization_id=old))
        with self.assertRaises(ValueError):
            experiment.runtime_smoke.build_plan("generate",policy.AUTHORIZATION)

    def test_exact_mock_activation_and_atomic_claim(self):
        self.approve()
        with patch.object(policy,"ROOT",self.root):
            plan = policy.build_plan()
            policy.require_approved(plan)
            ledger = self.root/"ledger"
            path = policy.claim(plan,ledger)
            self.assertEqual(json.loads(path.read_bytes())["authorization_id"],policy.AUTHORIZATION)
            with self.assertRaises(FileExistsError):
                policy.claim(plan,ledger)
            symlink = self.root/"redirect"
            symlink.symlink_to(ledger)
            with self.assertRaises(FileExistsError):
                policy.claim(plan,symlink)
        self.assertFalse(self.pending["allocation_authorized"])

    def test_approval_date_bounds_in_kst_through_registration(self):
        # 2026-12-11 UTC is already 2026-12-12 in Seoul.
        instant = datetime(2026, 12, 11, 15, 1, tzinfo=timezone.utc)
        draft = json.loads((self.root / policy.DRAFT).read_bytes())
        source_sha = policy.build_plan(root=self.root)["source_content_sha256"]
        with patch.object(policy, "datetime") as clock:
            clock.now.side_effect = instant.astimezone
            approved = self.approve()
            for value in ("2026-12-09", "2026-12-12"):
                with self.subTest(value=value):
                    candidate = policy.expected_approval(draft, value, source_sha, risk_accepted=True)
                    self.write_approval(candidate)
                    self.assertTrue(policy.build_plan(root=self.root)["allocation_authorized"])
            for value in ("2026-12-01", "2026-12-08", "2026-12-13",
                          "2026-02-30", "20261212", "2026/12/12"):
                with self.subTest(value=value):
                    with self.assertRaises(ValueError):
                        policy.expected_approval(draft, value, source_sha, risk_accepted=True)
                    self.write_approval(dict(approved, approval_date=value))
                    with self.assertRaises(ValueError):
                        policy.build_plan(root=self.root)

    def test_bad_registration_pin_and_tampered_criteria_cannot_activate(self):
        approved = self.approve()
        registration = self.root / policy.REGISTRATION
        for invalid_pin in ("bad-sha", "0" * 64):
            with self.subTest(invalid_pin=invalid_pin):
                registration.write_text(invalid_pin + "\n")
                with self.assertRaisesRegex(ValueError, "SHA"):
                    policy.build_plan(root=self.root)
        self.write_approval(approved)
        criteria = self.root / policy.CRITERIA
        criteria.write_bytes(criteria.read_bytes() + b" ")
        self.write_approval(dict(approved, criteria_sha256=policy.digest(criteria.read_bytes())))
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            policy.build_plan(root=self.root)

    def test_approved_job_consumes_once_after_bootstrap_and_before_backend(self):
        self.approve()
        config = self.root / policy.CONFIG
        output = self.root / "output"
        with patch.object(policy,"ROOT",self.root), patch.object(job,"ROOT",self.root):
            plan = policy.build_plan()
            with patch.object(job,"BOOTSTRAP_LEDGER",self.root/"bootstrap"):
                with self.assertRaisesRegex(SafetyFailure,"Bootstrap claim"):
                    job.run(config,output)
                self.assertFalse(output.exists())
                archive = self.root / "transfer.zip"
                archive.write_bytes(b"archive fixture")
                ledger = self.root / "bootstrap"
                ledger.mkdir()
                record = dict(validation_authorization=policy.AUTHORIZATION, job=policy.JOB,
                    run_name=policy.RUN, baseline_session=plan["authorization_policy"]["session"],
                    remote_config_path=str(config), remote_output_root=str(output), source="archive",
                    remote_source_archive=str(archive), source_archive_sha256=policy.digest(archive.read_bytes()),
                    repo_ref="0"*40, **{k:plan[k] for k in ("authorization_sha256","source_content_sha256",
                                                           "criteria_sha256","config_sha256")})
                (ledger/f"{policy.AUTHORIZATION}.json").write_text(json.dumps(record))
                with patch.object(job,"BaselineBackend") as backend, patch.object(
                        job,"run_phases",return_value={"technical":"PASS"}):
                    run_dir = job.run(config,output)
                backend.assert_called_once_with(plan)
                self.assertTrue((self.root/"results/.runtime_authorization_claims"/f"{policy.AUTHORIZATION}.json").is_file())
                self.assertEqual(json.loads((run_dir/"job_manifest.json").read_bytes())["status"],"succeeded")
                with self.assertRaisesRegex(SafetyFailure,"Existing Baseline artifact"):
                    job.run(config,output)

    def test_launcher_cleanup_even_when_execution_or_recovery_fails(self):
        self.approve()
        with patch.object(policy,"ROOT",self.root):
            plan = policy.build_plan()
            run = self.root / "local-run"
            run.mkdir()
            (run/"source.zip").write_bytes(b"archive")
            def allocate(session,gpu,*,on_allocation_attempt,report_dir):
                on_allocation_attempt()
            with patch.object(launch_colab,"ensure_validation_session_once",side_effect=allocate), \
                 patch.object(launch_colab,"run_cmd_retry") as upload, \
                 patch.object(launch_colab,"run_cmd",return_value=SimpleNamespace(returncode=2)) as remote, \
                 patch.object(launch_colab,"recover_validation_artifacts",side_effect=RuntimeError("recovery")) as recovery, \
                 patch.object(launch_colab,"stop_validation_session") as stop, \
                 patch("experiments.runners.validation_cli_environment.verify_validation_cli_environment"):
                with self.assertRaisesRegex(RuntimeError,"recovery"):
                    launch_colab.launch_validation_once(prepared=plan,root=self.root,
                        session=plan["authorization_policy"]["session"],gpu="L4",local_run_dir=run,
                        local_config=self.root/policy.CONFIG,remote_config_path="/content/config.toml",
                        remote_source_archive="/content/source.zip",bootstrap=run/"bootstrap.py",exec_timeout=900,
                        remote_output_root="/content/artifacts",name=policy.RUN)
            self.assertEqual(upload.call_count,2)
            remote.assert_called_once()
            recovery.assert_called_once()
            stop.assert_called_once()
            self.assertTrue((self.root/"results/.authorization_claims"/f"{policy.AUTHORIZATION}.json").is_file())

    def test_mutated_approval_fields_require_new_scope_even_with_new_pin(self):
        original = self.approve()
        for override in [dict(criteria_sha256="0"*64),dict(authorization_id=experiment.runtime_smoke.ATTEMPT6_AUTHORIZATION),
                         dict(scope=dict(original["scope"],cases=[])),dict(scope=dict(original["scope"],layer=6)),
                         dict(scope=dict(original["scope"],zero_hook={"feature":12207,"coefficient":1}))]:
            self.write_approval(dict(original,**override))
            with self.assertRaisesRegex(ValueError,"scope mismatch"):
                policy.build_plan(root=self.root)

    def test_reference_draft_config_criteria_and_registration_tamper(self):
        self.approve()
        files = [policy.CONFIG,policy.DRAFT,policy.CRITERIA,policy.APPROVAL,
                 Path(self.pending["criteria"]["sources"]["tf_scores"]["path"])]
        for file in files:
            p = self.root/file
            data = p.read_bytes()
            p.write_bytes(data+b" ")
            with self.subTest(file=file),self.assertRaisesRegex(ValueError,"SHA-256 mismatch"):
                policy.build_plan(root=self.root)
            p.write_bytes(data)
        p = self.root/"scripts/extra.py"
        p.parent.mkdir(exist_ok=True)
        p.write_text("pass\n")
        with self.assertRaisesRegex(ValueError,"scope mismatch"):
            policy.build_plan(root=self.root)

    def test_launcher_pending_before_claim_or_remote(self):
        with patch.object(launch_colab,"run_cmd") as cli:
            with self.assertRaisesRegex(ValueError,"PENDING"):
                launch_colab.launch_one(self.root/policy.CONFIG,root=self.root,
                    session=self.pending["authorization_policy"]["session"],keep_session=False,
                    default_gpu="L4",default_tpu=None,exec_timeout=900,allocation_attempts=1,
                    allocation_retry_delay=0,dry_run=False)
        cli.assert_not_called()
        self.assertFalse((self.root/"results/runs").exists())
