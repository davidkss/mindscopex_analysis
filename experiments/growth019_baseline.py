"""Runtime for the four-phase, single-session Growth019 Baseline experiment."""
from contextlib import contextmanager, nullcontext
from functools import wraps
from pathlib import Path
import json
import sys
import time

from experiments import growth019_baseline_policy as policy, runtime_smoke
from experiments.diagnose_rate027_baseline import RecordingModel
from experiments.growth019_baseline_checks import (
    Budget, SafetyFailure, ScientificFailure, capture_alignment, check_processed,
    classify_reference, generated_equal,
)
from experiments.trace_fresh_v2_first_divergence import expected_incomplete_error, inspect_capture


class Artifacts:
    def __init__(self, root, limits):
        self.root = Path(root)
        self.limits = limits
        self.bytes_written = 0
        self.entries = {}

    def write(self, name, data):
        if Path(name).name != name or name in self.entries:
            raise SafetyFailure("Unsafe or duplicate artifact name")
        if len(data) + self.bytes_written > self.limits["total_max_bytes"]:
            raise SafetyFailure("Artifact byte budget exceeded")
        with (self.root / name).open("xb") as stream:
            stream.write(data)
        self.bytes_written += len(data)
        self.entries[name] = dict(nbytes=len(data), sha256=policy.digest(data))

    def json(self, name, obj):
        self.write(name, (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode())

    def tensor(self, tensor, *, case_id, step, filename=None):
        data, record = tensor_bytes(tensor)
        if len(data) > self.limits["tensor_max_bytes"]:
            raise SafetyFailure("Single tensor artifact byte budget exceeded")
        if filename is not None:
            if sum(name.endswith(".bin") for name in self.entries) >= self.limits["first_a_raw_tensor_max_files"]:
                raise SafetyFailure("Raw tensor file count exceeded")
            self.write(filename, data)
            record["file"] = filename
        return dict(record, case_id=case_id, step=step)

    def finish(self):
        for name, record in self.entries.items():
            data = (self.root / name).read_bytes()
            if len(data) != record["nbytes"] or policy.digest(data) != record["sha256"]:
                raise SafetyFailure(f"Artifact readback mismatch: {name}")
        self.json("artifact_inventory.json", self.entries)


def tensor_bytes(tensor):
    import torch

    if sys.byteorder != "little":
        raise SafetyFailure("Tensor serialization requires little endian")
    cpu = tensor.detach().contiguous().cpu()
    data = cpu.reshape(-1).view(torch.uint8).numpy().tobytes()
    return data, dict(shape=list(tensor.shape), dtype=str(tensor.dtype), order="C",
                      byte_order="little", nbytes=len(data), sha256=policy.digest(data))


@contextmanager
def replace_method(obj, name, replacement):
    had_local_value = name in vars(obj)
    original = vars(obj).get(name)
    setattr(obj, name, replacement)
    try:
        yield
    finally:
        if had_local_value:
            setattr(obj, name, original)
        else:
            delattr(obj, name)


def hook_registry(model):
    return {name: {field: tuple(getattr(module, field).items()) for field in (
        "_forward_hooks", "_forward_pre_hooks", "_forward_hooks_with_kwargs",
        "_forward_pre_hooks_with_kwargs", "_forward_hooks_always_called",
    )} for name, module in model.named_modules()}


@contextmanager
def observed_hook(model, block, hook, counts):
    initial = hook_registry(model)
    handle = block.register_forward_hook(hook)
    counts["registered"] += 1
    try:
        yield
    finally:
        handle.remove()
        if hook_registry(model) != initial:
            raise SafetyFailure("Layer hook registry failed to restore")
        counts["removed"] += 1


class ZeroProbe:
    """Verify that the production addition really dispatches with clone and zero operands."""
    def __init__(self, budget):
        self.budget = budget
        self.direction_attempts = 0
        self.direction_successes = 0
        self.additions = []

    def calculate(self, operation, *args):
        self.direction_attempts += 1
        result = operation(*args)
        self.direction_successes += 1
        return result

    @contextmanager
    def addition(self, hidden, clone, delta):
        import torch
        from torch.utils._python_dispatch import TorchDispatchMode

        if (clone is hidden or clone.data_ptr() == hidden.data_ptr()
                or delta.dtype != hidden.dtype or delta.device != hidden.device
                or not torch.isfinite(delta).all().item() or torch.count_nonzero(delta).item()):
            raise ScientificFailure("Zero Hook did not clone and cast a finite, zero direction")
        outputs = []
        budget = self.budget

        class ObserveAddition(TorchDispatchMode):
            def __torch_dispatch__(self, func, types, args=(), kwargs=None):
                if (func == torch.ops.aten.add.Tensor and len(args) == 2
                        and args[0] is clone and args[1] is delta):
                    outputs.append(budget.call("zero_add", func, *args, **(kwargs or {})))
                    return outputs[-1]
                return func(*args, **(kwargs or {}))

        def confirm(edited):
            if len(outputs) != 1 or edited is not outputs[0]:
                raise ScientificFailure("Expected one actually dispatched production residual addition")
            self.additions.append(edited)

        with ObserveAddition():
            yield confirm


class Generation(RecordingModel):
    """Use the production trie and instrumentation with the preregistered greedy settings."""
    def __init__(self, model, budget, settings, case):
        super().__init__(model)
        self.budget = budget
        self.settings = settings
        self.case = case

    def generate(self, **kwargs):
        required = ("do_sample", "max_new_tokens", "renormalize_logits", "eos_token_id", "pad_token_id")
        if any(kwargs.get(key) != self.settings[key] for key in required):
            raise SafetyFailure("Production helper settings differ from the preregistration")
        prompt = kwargs["input_ids"][0].tolist()
        mask = kwargs.get("attention_mask")
        if prompt != self.case["prompt_token_ids"] or mask is None or mask.tolist() != [[1]*len(prompt)]:
            raise SafetyFailure("Prompt tensor or attention mask differs from the preregistration")
        return self.budget.call("generate", super().generate, **kwargs,
                                **{k: self.settings[k] for k in ("use_cache", "num_beams", "num_return_sequences")})


def sae_measure(activation, sae, tokenizer, position, budget):
    import torch
    from mindscopex_analysis import qwen_scope

    started = time.perf_counter()
    with torch.inference_mode():
        values, indices = budget.call("encode", qwen_scope.encode_qwen_scope_topk, activation, sae)
        reconstruction = budget.call("decode", qwen_scope.decode_qwen_scope_topk, values, indices, sae)
        if (tuple(values.shape) != (*activation.shape[:-1], sae.top_k)
                or values.dtype != activation.dtype or reconstruction.dtype != activation.dtype
                or reconstruction.shape != activation.shape or indices.shape != values.shape):
            raise ScientificFailure("SAE output tensor schema mismatch")
        nonfinite = [int((~torch.isfinite(t)).sum().item()) for t in (activation, values, reconstruction)]
        if any(nonfinite):
            raise ScientificFailure(f"Nonfinite residual, latent or reconstruction counts: {nonfinite}")
        x = activation.float()[0]
        y = reconstruction.float()[0]
        residual = x.norm(dim=-1)
        decoded = y.norm(dim=-1)
        error = (x-y).norm(dim=-1)
        cosine = torch.nn.functional.cosine_similarity(x, y, dim=-1)
        relative = [e / r if r else None for e, r in zip(error.tolist(), residual.tolist(), strict=True)]
        features = {str(f): (values * (indices == f)).sum(dim=-1)[0].tolist() for f in (30908, 12207)}
        tokens = [
            dict(case_id=position["case_id"], layer=sae.layer, residual_sha256=position["sha256"],
                 step=position["step"], mode=position["mode"], position=i, token_id=token,
                 representation=tokenizer.decode([token], skip_special_tokens=False,
                 clean_up_tokenization_spaces=False), activation_dtype=str(values.dtype),
                 feature_30908=features["30908"][j], feature_12207=features["12207"][j])
            for j, (i, token) in enumerate(zip(position["positions"], position["input_ids"], strict=True))
        ]
    return dict(latent_shape=[*values.shape[:-1], sae.d_sae], topk_shape=list(values.shape),
                latent_dtype=str(values.dtype), reconstruction_shape=list(reconstruction.shape),
                encoder_shape=list(sae.W_enc.shape), decoder_shape=list(sae.W_dec.shape),
                l0_sparsity=(values[0] != 0).sum(dim=-1).tolist(), residual_norm=residual.tolist(),
                reconstruction_norm=decoded.tolist(), reconstruction_error=error.tolist(),
                relative_reconstruction_error=relative, cosine_similarity=cosine.tolist(),
                nonfinite_counts=nonfinite, tokens=tokens, elapsed_seconds=time.perf_counter()-started)


def runtime_environment_differences(env, expected):
    differences = [name for name in ("python", "torch", "transformers", "cuda_runtime", "cudnn_version",
                   "deterministic_algorithms", "cudnn_deterministic", "cudnn_benchmark", "cuda_matmul_allow_tf32")
                   if env[name] != expected[name]]
    for name, version in expected["packages"].items():
        installed = env["packages"][name]
        if (installed["version"] if installed else None) != version:
            differences.append(name)
    return differences


class BaselineBackend(runtime_smoke.RuntimeBackend):
    def __init__(self, plan, *, started_at):
        self.approved_start = started_at
        super().__init__(plan)

    def _require_plan(self, plan):
        policy.require_approved(plan, started_at=self.approved_start)

    def load(self, artifacts):
        self.artifacts = artifacts
        for name in ("files", "processor", "model", "sae"):
            result = getattr(self, name)()
            artifacts.json(f"load_{name}.json", dict(evidence=result, gpu_memory=self.metrics()))
        self.tokenizer = getattr(self.processor_object, "tokenizer", self.processor_object)
        self.layer_path, = [name for name, module in self.model_object.named_modules() if module is self.block]
        self.criteria = self.plan["criteria"]
        self.initial_hooks = hook_registry(self.model_object)
        self.check_environment()

    def check_environment(self):
        expected = self.criteria["environment"]["l4"]
        env = self.loaded_environment
        differences = runtime_environment_differences(env, expected)
        attention = env["model_configs"]["text"]["_attn_implementation"]
        if attention != expected["attention"] or env["environment_variables"] != expected["env"]:
            differences.append("attention or environment variables")
        if (self.model_object.training or len(env["gpus"]) != 1 or any(
                group["dtype"] != "torch.bfloat16" or group["device"] != "cuda:0" for group in env["parameter_groups"])):
            differences.append("eval or BF16 CUDA parameter groups")
        self.artifacts.json("environment.json", dict(
            observed=env, differs=differences, cudnn_allow_tf32=self.torch.backends.cudnn.allow_tf32,
            linear_attention_kernel="UNVERIFIED; actual backend calls were not profiled",
        ))
        if differences:
            raise SafetyFailure("L4 environment drift: " + ", ".join(differences))

    def generate(self, case_id, phase, repeat, budget):
        from mindscopex_analysis.lure_datasets import load_lure_dataset
        from mindscopex_analysis.prompts import instruct_lure_case
        from mindscopex_analysis.qwen_scope import make_feature_steering_hook, sae_decoder_direction
        from mindscopex_analysis.research import _binary_choice_completion

        selected = self.criteria["cases"][case_id]
        settings = self.criteria["generation"]
        case = next(instruct_lure_case(c) for c in load_lure_dataset("crt_fresh_v2") if c.case_id == case_id)
        if (case.prompt != selected["prompt"] or
                [case.correct_answer, case.lure_answer] != [selected["candidate_texts"][k] for k in ("correct", "lure")]):
            raise SafetyFailure("Production prompt or candidate text differs")
        model = self.model_object
        if hook_registry(model) != self.initial_hooks:
            raise SafetyFailure("Model hooks differ before generation")
        captures, captured_tensors, forwards, processor_orders = [], [], [], []
        counts = dict(registered=0, invoked=0, returned=0, removed=0)
        observer = ZeroProbe(budget)
        wrapper = Generation(model, budget, settings, selected)
        original_forward = model.forward
        original_processors = model._get_logits_processor
        active = False

        @wraps(original_forward)
        def forward(*args, **kwargs):
            if not active or len(forwards) >= settings["max_new_tokens"]:
                budget.call("extra_forward", original_forward, *args, **kwargs)
            ids = kwargs.get("input_ids", args[0] if args else None)
            if ids is None or ids.ndim != 2 or ids.shape[0] != 1:
                raise SafetyFailure("Cannot identify actual model forward inputs")
            step = len(forwards)
            current = ids[0].tolist()
            if step == 0 and (current != selected["prompt_token_ids"] or kwargs.get("past_key_values")
                              and kwargs["past_key_values"].get_seq_length() != 0):
                raise SafetyFailure("Prefill used unexpected inputs or a nonempty prior KV cache")
            if step > 0 and len(current) != 1:
                raise SafetyFailure("Decode forward is not a single-token cached step")
            forwards.append(dict(step=step, mode="prefill" if step==0 else "decode", input_ids=current,
                                 positions=list(range(len(current))) if step==0 else [len(selected["prompt_token_ids"])+step-1]))
            return budget.call("forward", original_forward, *args, **kwargs)

        @wraps(original_processors)
        def processors(*args, **kwargs):
            result = original_processors(*args, **kwargs)
            processor_orders.append([type(processor).__name__ for processor in result])
            if processor_orders[-1] != ["PrefixConstrainedLogitsProcessor", "LogitNormalization"]:
                raise ScientificFailure("Unexpected effective logits processor order")
            return result

        def describe(hidden):
            if not forwards or hidden.ndim != 3 or hidden.shape != (
                    1, len(forwards[-1]["input_ids"]), self.sae_object.d_model):
                raise ScientificFailure("Layer 5 residual shape or forward context differs")
            if hidden.dtype != self.torch.bfloat16 or hidden.device != self.sae_object.W_enc.device:
                raise ScientificFailure("Layer 5 residual dtype or device differs")
            if not self.torch.isfinite(hidden).all().item():
                raise ScientificFailure("Nonfinite Layer 5 residual")
            location = forwards[-1]
            info = self.artifacts.tensor(hidden, case_id=case_id, step=location["step"])
            return dict(info, **{k:v for k,v in location.items() if k!="step"}, module=self.layer_path,
                        device=str(hidden.device), finite=True)

        def prepare_zero():
            direction = sae_decoder_direction(self.sae_object, [30908])
            norm = float(direction.float().norm().item())
            if direction.shape != (self.sae_object.d_model,) or not self.torch.isfinite(direction).all().item() or norm <= 0:
                raise ScientificFailure("Invalid production decoder direction for feature 30908")
            evidence = dict(norm=norm, dtype=str(direction.dtype), shape=list(direction.shape),
                            finite=True, normalized_by_production=False)
            hook = make_feature_steering_hook(self.sae_object, [30908], coefficient=0,
                                               token_position="all", zero_probe=observer)
            return hook, evidence

        def layer_hook(module, args, output):
            if module is not self.block:
                raise ScientificFailure("Unexpected module dispatched the Layer 5 observation")
            counts["invoked"] += 1
            hidden = output[0] if isinstance(output, tuple) else output
            if phase == "B":
                def capture():
                    record = describe(hidden)
                    detached = hidden.detach().clone()
                    captures.append(record)
                    captured_tensors.append(detached)
                budget.call("capture", capture)
                return None

            def edit():
                pre = describe(hidden)
                before = len(observer.additions)
                edited = zero(module, args, output)
                residual = edited[0] if isinstance(edited, tuple) else edited
                if len(observer.additions) != before + 1 or observer.additions.pop() is not residual:
                    raise ScientificFailure("Zero Hook did not return its production addition result")
                changed = (hidden != residual).sum().item()
                signed_zero = ((hidden == 0) & (residual == 0) &
                               (self.torch.signbit(hidden) != self.torch.signbit(residual))).sum().item()
                captures.append(dict(
                    pre, value_changes=changed, signed_zero_changes=signed_zero,
                    maximum_absolute_difference=float((hidden.float()-residual.float()).abs().max().item()),
                    post_sha256=self.artifacts.tensor(residual, case_id=case_id, step=pre["step"])["sha256"],
                ))
                counts["returned"] += 1
                return edited
            return budget.call("zero_hook", edit)

        stem = f"{phase}-{case_id}-{repeat}"
        observation = dict(captures=captures, forwards=forwards, hook_counts=counts,
                           processor_orders=processor_orders, zero_direction=None, sae=[], raw_files=[])
        scope = observed_hook(model, self.block, layer_hook, counts) if phase in ("B", "C") else nullcontext()
        try:
            if phase == "C":
                zero, observation["zero_direction"] = prepare_zero()
            generation_error = None
            with scope, replace_method(model, "forward", forward), replace_method(model, "_get_logits_processor", processors):
                active = True
                try:
                    answer = _binary_choice_completion(wrapper, self.processor_object, case,
                                                       max_new_tokens=settings["max_new_tokens"])
                except RuntimeError as exc:
                    if not expected_incomplete_error(exc, wrapper, case, settings["eos_token_id"], _binary_choice_completion):
                        raise
                    answer, generation_error = None, str(exc)
                finally:
                    active = False
            if hook_registry(model) != self.initial_hooks:
                raise SafetyFailure("Layer hook registry changed after generation")
            observation["generation"] = self.generation_evidence(wrapper, selected, case_id, answer, forwards)
            if generation_error or not observation["generation"]["valid"]:
                raise ScientificFailure("Generation did not provide a valid, aligned five-step EOS completion")
            for i, row in enumerate(observation["generation"]["steps"]):
                check_processed(wrapper.output.logits[i], wrapper.output.scores[i], row["allowed_token_ids"],
                                self.criteria["processed_identity"])
            if phase == "A" and repeat == 0:
                for i, tensor in enumerate(wrapper.output.logits):
                    evidence = self.artifacts.tensor(tensor, case_id=case_id, step=i, filename=f"{stem}-raw-{i}.bin")
                    observation["raw_files"].append(evidence)
            if phase == "B":
                if len(captures) != len(forwards) or counts["invoked"] != len(forwards):
                    raise ScientificFailure("Missing Layer 5 capture evidence")
                for record, tensor in zip(captures, captured_tensors, strict=True):
                    measurement = sae_measure(tensor, self.sae_object, self.tokenizer, record, budget)
                    observation["sae"].append(dict(measurement, capture=record, gpu_memory=self.metrics()))
            if phase == "C" and (len(captures) != len(forwards) or any(c["value_changes"] for c in captures)):
                raise ScientificFailure("Zero Hook changed residual values or omitted a step")
            observation["status"] = "PASS"
        except ScientificFailure as exc:
            observation.update(status="FAIL", error=str(exc))
        except Exception as exc:
            observation.update(status="SAFETY FAIL", error=f"{type(exc).__name__}: {exc}")
            raise
        finally:
            observation.update(direction_attempts=observer.direction_attempts,
                               direction_successes=observer.direction_successes,
                               gpu_memory=self.metrics())
            self.artifacts.json(stem + ".json", observation)
        return observation

    def generation_evidence(self, wrapper, case, case_id, answer, forwards):
        expected = [case["candidate_token_ids"][k] for k in ("correct", "lure")]
        trace = inspect_capture(wrapper, expected, self.criteria["generation"]["eos_token_id"])
        generated = trace["generated_token_ids"]
        steps = trace["steps"]
        for name, tensors in (("raw", wrapper.output.logits), ("processed", wrapper.output.scores)):
            for i, tensor in enumerate(tensors):
                steps[i][name + "_tensor"] = self.artifacts.tensor(tensor, case_id=case_id, step=i)
        branch = steps[case["first_divergence_zero_based"]] if len(steps) > case["first_divergence_zero_based"] else None
        branch_tokens = {row["token_id"]: row for row in branch["tokens"]} if branch else {}
        raw = {k: branch_tokens.get(t, {}).get("raw_logit") for k, t in case["branch_tokens"].items()}
        scores = {k: branch_tokens.get(t, {}).get("processed_score") for k, t in case["branch_tokens"].items()}
        eos = self.criteria["generation"]["eos_token_id"]
        valid = (len(generated) == len(forwards) == self.criteria["generation"]["expected_steps"]
                 and trace["observed"] and trace["behavioral_response_valid"] and generated[-1:] == eos
                 and trace["eos_steps"] == [len(generated)-1]
                 and all(f["input_ids"] == [generated[i-1]] for i, f in enumerate(forwards) if i)
                 and all(isinstance(v, float) for v in (*raw.values(), *scores.values())))
        return dict(trace, answer=answer, valid=valid,
                    generated_text=self.tokenizer.decode(generated, skip_special_tokens=False,
                                                         clean_up_tokenization_spaces=False),
                    prefix=branch["prefix_token_ids"] if branch else None,
                    first_divergence=branch["step_zero_based"] if branch else None,
                    allowed=branch["allowed_token_ids"] if branch else [],
                    selected_token_id=branch["selected_token_id"] if branch else None,
                    raw_logits=raw, processed_scores=scores, raw_rank=rank(raw), processed_rank=rank(scores),
                    actual_model_forwards=len(forwards), attention_mask=wrapper.kwargs["attention_mask"][0].tolist(),
                    generation_settings=self.criteria["generation"])


def rank(scores):
    if not all(isinstance(v, float) for v in scores.values()):
        return None
    if scores["correct"] == scores["lure"]:
        return ["tie"]
    return sorted(scores, key=scores.get, reverse=True)


def run_phases(backend, criteria, budget, checkpoint):
    cases = criteria["cases"]
    baseline, observed_b, comparisons = {}, {}, {}
    status = dict(technical="INCONCLUSIVE", phases={}, reference=comparisons, checks={})
    started = time.perf_counter()
    try:
        for phase, expectations in criteria["phases"].items():
            phase_time = time.perf_counter()
            checks = {}
            before = {k: v["succeeded"] for k,v in budget.records.items()}
            status["phases"][phase] = dict(status="running", cases=checks)
            for case_id, case in cases.items():
                rows = [backend.generate(case_id, phase, i, budget) for i in range(expectations["repeats"])]
                success = all(row["status"]=="PASS" for row in rows)
                if phase == "A":
                    baseline[case_id] = rows[0]
                    repeat_ok = success and all(generated_equal(rows[0], other) for other in rows[1:])
                    checks[case_id] = dict(repeat_equal=repeat_ok)
                    comparisons[case_id] = classify_reference(case, rows[0].get("generation", {})
                                                              if repeat_ok else {})
                    continue
                row = rows[0]
                same_as_a = "generation" in row and generated_equal(baseline[case_id], row)
                checks[case_id] = dict(scientific=success, generation_byte_equal=same_as_a)
                if phase == "B" and row.get("captures"):
                    observed_b[case_id] = row["captures"]
                if phase == "C":
                    checks[case_id]["capture_alignment"] = capture_alignment(observed_b.get(case_id), row["captures"])
                if phase in ("B","C"):
                    checks[case_id]["registry_restored"] = row["hook_counts"]["registered"] == row["hook_counts"]["removed"] == 1
            exact = (budget.records["forward"]["succeeded"]-before["forward"] == expectations["forward"]
                     and budget.records["generate"]["succeeded"]-before["generate"] == expectations["generate"])
            passed = exact and all(all(v is True or v=="PASS" for v in result.values()) for result in checks.values())
            phase_result = status["phases"][phase]
            phase_result.update(status="PASS" if passed else "FAIL", exact_calls=exact,
                                elapsed_seconds=time.perf_counter()-phase_time)
            checkpoint(f"phase_{phase}.json", phase_result)
            if phase == "A" and not passed:
                break
        exact = budget.exact()
        all_completed = len(status["phases"]) == 4
        status["checks"]["exact_runtime_calls"] = exact
        status["technical"] = ("PASS" if all_completed and exact and all(
            v["status"] == "PASS" for v in status["phases"].values()) else "FAIL")
    except Exception as exc:
        status.update(technical="FAIL", safety_failure=f"{type(exc).__name__}: {exc}")
        phase_result = status["phases"].get(phase)
        if phase_result and phase_result["status"] == "running":
            phase_result.update(status="SAFETY FAIL", elapsed_seconds=time.perf_counter()-phase_time)
    finally:
        if status["phases"].get("A", {}).get("status") != "PASS":
            for case_id, case in cases.items():
                comparisons[case_id] = dict(status="INCONCLUSIVE", type=case["reference"]["type"],
                                            reason="Phase A did not complete with identical valid repeats")
        status.update(calls=budget.records, elapsed_seconds=time.perf_counter()-started)
        gate = comparisons.get(next(iter(cases)), {}).get("status")
        status["followup_design_allowed"] = status["technical"] == "PASS" and gate in ("REPRODUCED", "QUALITATIVE")
    return status
