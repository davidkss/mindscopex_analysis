"""Guarded Colab job and direct entry point for the Growth019 Baseline."""
import argparse
import json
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
    marker = BOOTSTRAP_LEDGER / f"{policy.AUTHORIZATION}.json"
    if not marker.is_file() or any(p.is_symlink() for p in (marker, *marker.parents)):
        raise SafetyFailure("Missing or unsafe Baseline Bootstrap claim")
    record = json.loads(marker.read_bytes())
    expected = dict(validation_authorization=policy.AUTHORIZATION, job=policy.JOB, run_name=policy.RUN,
                    baseline_session=plan["authorization_policy"]["session"],
                    remote_config_path=str(Path(config).resolve()), remote_output_root=str(Path(output_root).resolve()),
                    source="archive", **{k:plan[k] for k in ("authorization_sha256","source_content_sha256",
                                                            "criteria_sha256","config_sha256")})
    if any(record.get(key) != value for key,value in expected.items()):
        raise SafetyFailure("Baseline Bootstrap claim scope mismatch")
    archive = Path(record["remote_source_archive"])
    if not archive.is_file() or archive.is_symlink():
        raise SafetyFailure("Missing Baseline uploaded source archive")
    policy.pinned_bytes(archive, record["source_archive_sha256"])
    return dict(session=record["baseline_session"], source_archive_sha256=record["source_archive_sha256"],
                git_ref=record["repo_ref"])


def run(config, output_root):
    plan = policy.build_plan(config)
    policy.require_approved(plan)
    bootstrap = require_bootstrap(plan, config, output_root)
    run_dir = Path(output_root) / policy.RUN
    if any(path.is_symlink() for path in (run_dir, *run_dir.parents)):
        raise SafetyFailure("Symlink Baseline artifact directory")
    run_dir.mkdir(parents=True, exist_ok=True)
    if any(path.name != "job.log" or path.is_symlink() or not path.is_file() for path in run_dir.iterdir()):
        raise SafetyFailure("Existing Baseline artifact directory")
    policy.claim(plan, ROOT / "results/.runtime_authorization_claims", output_dir=str(run_dir))
    artifacts = Artifacts(run_dir, plan["criteria"]["artifacts"])
    budget = Budget(plan["criteria"]["counts"])
    manifest = {key: plan[key] for key in ("authorization_id", "authorization_sha256", "run_id",
                                           "source_content_sha256", "criteria_sha256", "config_sha256")}
    manifest.update(bootstrap)
    manifest["revisions"] = plan["criteria"]["revisions"]
    manifest["reference_sources"] = plan["criteria"]["sources"]
    artifacts.json("execution_manifest.json", manifest)
    try:
        backend = BaselineBackend(plan)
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
    args = parser.parse_args(argv)
    return run(args.config, args.output_root)


if __name__ == "__main__":
    main()
