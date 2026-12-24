"""Guarded Colab job and direct entry point for the Growth019 Baseline."""
import argparse
from importlib import metadata
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments import growth019_baseline_policy as policy  # noqa: E402
from experiments.growth019_baseline import Artifacts, BaselineBackend, run_phases, runtime_environment_differences  # noqa: E402
from experiments.growth019_baseline_checks import Budget, SafetyFailure  # noqa: E402


BOOTSTRAP_LEDGER = Path("/content/mindscopex_authorizations")


def require_bootstrap(plan, config, output_root):
    marker = BOOTSTRAP_LEDGER / f"{plan['authorization_id']}.json"
    try:
        record = policy.strict_json(policy.file_bytes(marker))
        return policy.validate_transport(plan, record, Path(config), Path(output_root), ROOT)
    except (ValueError, KeyError, OSError) as error:
        raise SafetyFailure(f"Missing or invalid Baseline Bootstrap claim: {error}") from error


def check_notebook_before_model(criteria, artifacts):
    expected = criteria["environment"]["l4"]
    try:
        # This Job process starts after Bootstrap's installation. No in-kernel imports are reused.
        import torch
        import transformers
        from experiments.diagnose_rate027_baseline import runtime_environment

        env = runtime_environment(torch, transformers)
        differences = runtime_environment_differences(env, expected)
        if env["environment_variables"] != expected["env"]:
            differences.append("environment_variables")
        native_bf16 = False
        if env["cuda_available"] is True and env["gpus"] == [expected["gpu"]]:
            with torch.cuda.device(0):
                native_bf16 = torch.cuda.is_bf16_supported(including_emulation=False)
        if native_bf16 is not True:
            differences.append("CUDA device or native BF16")
        optional_packages = {}
        for name in ("nnsight", "greenlet"):
            try:
                optional_packages[name] = metadata.version(name)
            except metadata.PackageNotFoundError:
                optional_packages[name] = None
        env["environment_variables"] = {
            key: None if value is None else "PRESENT" for key, value in env["environment_variables"].items()
        }
        env["packages"] = {name: entry["version"] if entry else None for name, entry in env["packages"].items()}
    except Exception as exc:
        artifacts.json("pre_model_environment.json", dict(status="UNKNOWN", error=type(exc).__name__))
        raise SafetyFailure("Notebook pre-model environment measurement failed") from exc
    artifacts.json("pre_model_environment.json", dict(
        status="FAIL" if differences else "PASS", differs=differences,
        observed=env, native_bf16=native_bf16, additional_packages=optional_packages,
        model_attention_dtype_eval_generation_and_kernel="NOT VERIFIED",
    ))
    if differences:
        raise SafetyFailure("Notebook pre-model environment drift: " + ", ".join(differences))


def run(config, output_root, authorization_id, *, bootstrap_observed_at=None):
    plan = policy.build_plan(config, authorization_id, root=ROOT)
    if not plan["allocation_authorized"]:
        raise ValueError("Baseline approval PENDING")
    bootstrap = require_bootstrap(plan, config, output_root)
    run_dir = Path(output_root) / policy.RUN
    if any(path.is_symlink() for path in (run_dir, *run_dir.parents)):
        raise SafetyFailure("Symlink Baseline artifact directory")
    run_dir.mkdir(parents=True, exist_ok=True)
    if any(path.name != "job.log" or path.is_symlink() or not path.is_file() for path in run_dir.iterdir()):
        raise SafetyFailure("Existing Baseline artifact directory")
    notebook = policy.execution_mode(plan["draft"]) == policy.NOTEBOOK
    runtime_claim = dict(bootstrap, output_dir=str(run_dir))
    if not notebook:
        policy.exclusive_record(ROOT / policy.RUNTIME_LEDGER, authorization_id, runtime_claim)
    artifacts = Artifacts(run_dir, plan["criteria"]["artifacts"])
    budget = Budget(plan["criteria"]["counts"])
    manifest = dict(bootstrap)
    start_field = policy.NOTEBOOK_START if notebook else "allocation_started_at_utc"
    if bootstrap_observed_at is not None:
        started_at = bootstrap[start_field]
        try:
            elapsed = policy.utc_time(bootstrap_observed_at) - policy.utc_time(started_at)
        except ValueError:
            # Optional telemetry is never an input to an authorization decision.
            manifest["bootstrap_clock_observation"] = {"status": "unavailable"}
        else:
            manifest["bootstrap_clock_observation"] = {
                start_field: started_at,
                "bootstrap_observed_at_utc": bootstrap_observed_at,
                "difference_seconds": elapsed.total_seconds(),
            }
    manifest["revisions"] = plan["criteria"]["revisions"]
    manifest["reference_sources"] = plan["criteria"]["sources"]
    artifacts.json("execution_manifest.json", manifest)
    try:
        if notebook:
            check_notebook_before_model(plan["criteria"], artifacts)
            policy.validate_start(plan)
            policy.exclusive_record(ROOT / policy.RUNTIME_LEDGER, authorization_id, runtime_claim)
        backend = BaselineBackend(plan, started_at=bootstrap[start_field])
        backend.load(artifacts)
        result = run_phases(backend, plan["criteria"], budget, artifacts.json)
        artifacts.json("result.json", result)
        artifacts.finish()
        if "safety_failure" in result:
            raise SafetyFailure(result["safety_failure"])
    except Exception as exc:
        artifacts.json("job_manifest.json", dict(manifest, status="failed", error=f"{type(exc).__name__}: {exc}",
                                                 calls=budget.records))
        raise
    artifacts.json("job_manifest.json", dict(manifest, status="succeeded", technical=result["technical"],
                                             artifact_readback="PASS"))
    return run_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--authorization", required=True)
    parser.add_argument("--bootstrap-observed-at-utc")
    args = parser.parse_args(argv)
    return run(args.config, args.output_root, args.authorization,
               bootstrap_observed_at=args.bootstrap_observed_at_utc)


if __name__ == "__main__":
    main()
