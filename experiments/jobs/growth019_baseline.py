"""Guarded Colab job and direct entry point for the Growth019 Baseline."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments import growth019_baseline_policy as policy  # noqa: E402
from experiments.growth019_baseline import Artifacts, BaselineBackend, run_phases  # noqa: E402
from experiments.growth019_baseline_checks import Budget, SafetyFailure  # noqa: E402


BOOTSTRAP_LEDGER = Path("/content/mindscopex_authorizations")


def require_bootstrap(plan, config, output_root):
    marker = BOOTSTRAP_LEDGER / f"{plan['authorization_id']}.json"
    try:
        record = policy.strict_json(policy.file_bytes(marker))
        return policy.validate_transport(plan, record, Path(config), Path(output_root), ROOT)
    except (ValueError, KeyError, OSError) as error:
        raise SafetyFailure(f"Missing or invalid Baseline Bootstrap claim: {error}") from error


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
    policy.exclusive_record(ROOT / policy.RUNTIME_LEDGER, authorization_id,
                            dict(bootstrap, output_dir=str(run_dir)))
    artifacts = Artifacts(run_dir, plan["criteria"]["artifacts"])
    budget = Budget(plan["criteria"]["counts"])
    manifest = dict(bootstrap)
    if bootstrap_observed_at is not None:
        started_at = bootstrap["allocation_started_at_utc"]
        try:
            elapsed = policy.utc_time(bootstrap_observed_at) - policy.utc_time(started_at)
        except ValueError:
            # Optional telemetry is never an input to an authorization decision.
            manifest["bootstrap_clock_observation"] = {"status": "unavailable"}
        else:
            manifest["bootstrap_clock_observation"] = {
                "allocation_started_at_utc": started_at,
                "bootstrap_observed_at_utc": bootstrap_observed_at,
                "difference_seconds": elapsed.total_seconds(),
            }
    manifest["revisions"] = plan["criteria"]["revisions"]
    manifest["reference_sources"] = plan["criteria"]["sources"]
    artifacts.json("execution_manifest.json", manifest)
    try:
        backend = BaselineBackend(plan, started_at=bootstrap["allocation_started_at_utc"])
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
