"""Preregistered comparisons and phase budgets, independent of CUDA."""
import math


class ScientificFailure(ValueError):
    """Evidence failed a scientific check; a clean model may still be used."""


class SafetyFailure(RuntimeError):
    """Stop the session before any further model work."""


class Budget:
    def __init__(self, counts):
        self.limits = counts
        self.records = {key: dict(attempted=0, succeeded=0, blocked=0) for key in counts}

    def call(self, key, operation, *args, **kwargs):
        counts = self.records[key]
        counts["attempted"] += 1
        if counts["attempted"] > self.limits[key]["maximum"]:
            counts["blocked"] += 1
            raise SafetyFailure(f"{key} budget exhausted before operation")
        result = operation(*args, **kwargs)
        counts["succeeded"] += 1
        return result

    def exact(self):
        return all(self.records[key] == dict(attempted=rule["expected"],
                                             succeeded=rule["expected"], blocked=0)
                   for key, rule in self.limits.items() if key not in ("allocation", "reallocation"))


def bf16_ulp(value):
    value = abs(value)
    if not math.isfinite(value):
        raise ValueError("BF16 ULP requires a finite reference")
    if value < 2**-126:
        return 2**-133
    return math.ldexp(1.0, math.frexp(value)[1] - 8)


def processed_value_matches(actual, expected, settings):
    return (math.isfinite(actual) and math.isfinite(expected) and
            abs(actual - expected) <= settings["c"] * settings["epsilon"] * max(1, abs(expected)))


def check_processed(raw, processed, allowed, settings):
    import torch

    expected_dtype = getattr(torch, settings["dtype"].split(".")[-1])
    if (raw.dtype != expected_dtype or processed.dtype != expected_dtype or raw.ndim != 2
            or raw.shape[0] != 1 or raw.shape != processed.shape or not 1 <= len(allowed) <= 2
            or len(set(allowed)) != len(allowed)
            or any(not 0 <= index < raw.shape[1] for index in allowed)):
        raise ScientificFailure("Invalid score dtype, vocabulary shape or allowed set")
    mask = torch.ones(raw.shape[-1], dtype=torch.bool, device=raw.device)
    mask[allowed] = False
    if not torch.isfinite(raw).all().item() or not torch.isneginf(processed[0, mask]).all().item():
        raise ScientificFailure("Nonfinite raw vocabulary or invalid processed mask")
    values = raw[0, allowed].tolist()
    top = max(values)
    terms = [value - top for value in values]
    normalizer = math.log(math.fsum(math.exp(value) for value in terms))
    for actual, shifted in zip(processed[0, allowed].tolist(), terms, strict=True):
        if not processed_value_matches(actual, shifted - normalizer, settings):
            raise ScientificFailure("Processed scores disagree with allowed-set log_softmax")


def classify_reference(case, observed):
    reference = case["reference"]
    kind = reference["type"]
    if kind == "NEW_L4_BASELINE" or not observed.get("valid") or (
            kind == "TF_FIRST_REFERENCE" and reference.get("tf_first_comparable") is not True):
        return dict(status="INCONCLUSIVE", type=kind, reason="Comparison evidence insufficient")
    if kind not in {"TF_FIRST_REFERENCE", "GENERATION_REFERENCE"}:
        raise ValueError(f"Unknown reference type {kind}")
    expected_logits = reference["raw_logits"]
    raw = observed["raw_logits"]
    reference_margin = reference["raw_margin" if kind == "GENERATION_REFERENCE" else "first_margin"]
    actual = raw["lure"] - raw["correct"]
    if expected_logits is None:
        anchor = max(abs(raw["lure"]), abs(raw["correct"]), abs(reference_margin))
        tolerance = 2 * bf16_ulp(anchor)
        candidate_ulp = None
    else:
        anchor = expected_logits
        candidate_ulp = {name: bf16_ulp(value) for name, value in expected_logits.items()}
        tolerance = sum(candidate_ulp.values())
    exact = (observed["prompt_token_ids"] == case["prompt_token_ids"]
             and observed["candidate_token_ids"] == case["candidate_token_ids"]
             and observed["prefix"] == case["common_prefix_token_ids"]
             and observed["first_divergence"] == case["first_divergence_zero_based"]
             and observed["allowed"] == case["allowed_at_divergence"])
    if kind == "GENERATION_REFERENCE":
        exact &= (observed["selected_token_id"] == reference["selected_token_id"]
                  and observed["generated_token_ids"] == reference["generated_token_ids"]
                  and observed["eos_terminated"] == reference["eos_valid"]
                  and observed["answer"] == reference["answer"]
                  and observed["raw_rank"] == ["correct", "lure"]
                  and observed["processed_rank"] == ["correct", "lure"])
    near_zero = abs(reference_margin) <= tolerance
    sign_matches = near_zero or (actual != 0 and (actual < 0) == (reference_margin < 0))
    magnitude_matches = (abs(actual - reference_margin) <= tolerance and
                         (candidate_ulp is None or all(abs(raw[k] - expected_logits[k]) <= v
                                                      for k, v in candidate_ulp.items())))
    status = ("NOT REPRODUCED" if not exact or not sign_matches else
              "REPRODUCED" if magnitude_matches else "QUALITATIVE")
    return dict(status=status, type=kind, reference_margin=reference_margin, actual_margin=actual,
                candidate_ulp=candidate_ulp, margin_tolerance=tolerance, ulp_basis=anchor,
                near_zero=near_zero, reference_tie=reference_margin == 0, actual_tie=actual == 0,
                exact=exact, sign_matches=sign_matches, magnitude_matches=magnitude_matches)


def capture_alignment(before, current):
    keys = ("case_id", "step", "mode", "input_ids", "module", "shape", "dtype", "sha256")
    if before is None:
        return "INCONCLUSIVE"
    return "PASS" if [{k: row[k] for k in keys} for row in before] == [
        {k: row[k] for k in keys} for row in current] else "FAIL"


def generated_equal(first, other):
    """Compare full score bytes via digests and the exact generation evidence."""
    return first["generation"] == other["generation"]
