"""Local, single-use handoff and recovery for the Notebook Baseline."""

import hashlib
import os
from pathlib import Path
import stat
from uuid import uuid4
from zipfile import BadZipFile, LargeZipFile

from experiments import growth019_baseline_policy as policy
from experiments.runners import baseline_git, validation_cli_environment
from experiments.runners.collect_artifacts import unpack_notebook_artifacts


RESERVATION = Path("results/.notebook_baseline_reservation/active.json")
CLI_INVENTORY_SHA256 = "15c150d459f77eb1e1259a62630911428538304d9117a6218a1f5b85fa5363ec"


def verify_cli_inventory():
    root = Path(validation_cli_environment.PYTHON).parent.parent
    records = {}
    for directory, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            path = Path(directory) / name
            mode = path.lstat().st_mode
            record = {"mode": oct(stat.S_IMODE(mode))}
            if stat.S_ISLNK(mode):
                record.update(type="symlink", target=os.readlink(path))
            elif stat.S_ISREG(mode):
                record.update(type="file", sha256=policy.digest(policy.file_bytes(path)))
            elif stat.S_ISDIR(mode):
                record.update(type="dir")
            else:
                raise ValueError("Unexpected CLI inventory entry type")
            records[path.relative_to(root).as_posix()] = record
    if len(records) != 5220 or policy.digest(policy.canonical(records)) != CLI_INVENTORY_SHA256:
        raise ValueError("Notebook requires the audited 5,220-entry CLI inventory")


def require_no_reservation(root):
    path = root / RESERVATION
    policy.safe_parents(path)
    if os.path.lexists(path):
        raise RuntimeError("Unresolved Notebook Baseline reservation")


def sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def reserve(root, run_dir, claim):
    require_no_reservation(root)
    path = root / RESERVATION
    path.parent.mkdir(mode=0o700, exist_ok=True)
    parent = path.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or stat.S_IMODE(parent.st_mode) != 0o700 or parent.st_uid != os.geteuid():
        raise ValueError("Unsafe Notebook reservation directory")
    policy.exclusive_record(path.parent, path.stem, {
        "run_dir": run_dir.relative_to(root).as_posix(), "launcher_claim": claim,
    })
    sync_directory(path.parent)
    sync_directory(path.parent.parent)


def _read_reservation(root, plan):
    path = root / RESERVATION
    state = policy.strict_json(policy.file_bytes(path))
    actual = path.stat()
    if (set(state) != {"run_dir", "launcher_claim"} or stat.S_IMODE(actual.st_mode) != 0o600
            or actual.st_uid != os.geteuid()):
        raise ValueError("Invalid Notebook reservation")
    claim = state["launcher_claim"]
    auth = plan["authorization_id"]
    existing = policy.strict_json(policy.file_bytes(root / policy.LAUNCHER_LEDGER / f"{auth}.json"))
    if existing != claim or claim != policy.claim_record(
        plan, claim["source_archive_sha256"], claim["git_commit"], claim["consumed_at_utc"],
    ):
        raise ValueError("Notebook reservation and consumed Claim differ")
    run_dir = root / state["run_dir"]
    if run_dir.parent != root / "results/runs" or not run_dir.name.endswith(f"_{policy.RUN}_{auth}"):
        raise ValueError("Unsafe Notebook reservation directory")
    policy.safe_parents(run_dir / "placeholder")
    policy.pinned_bytes(run_dir / "source.zip", claim["source_archive_sha256"])
    policy.pinned_bytes(run_dir / "config.toml", plan["config_sha256"])
    return run_dir, claim


def _copy_artifact(user_zip, run_dir):
    source = Path(user_zip).absolute()
    policy.safe_parents(source)
    destination = run_dir / "downloaded_artifacts.zip"
    max_bytes = 80 * 1024 * 1024
    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode) or not 0 < metadata.st_size <= max_bytes:
            raise ValueError("Invalid downloaded Notebook ZIP")
        digest = hashlib.sha256()
        size = 0
        with os.fdopen(
            os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "wb",
        ) as output:
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > max_bytes:
                    raise ValueError("Downloaded Notebook ZIP exceeded size limit")
                digest.update(block)
                output.write(block)
            output.flush()
            os.fsync(output.fileno())
        if size != metadata.st_size or os.fstat(stream.fileno()).st_mtime_ns != metadata.st_mtime_ns:
            raise ValueError("Downloaded Notebook ZIP changed during preservation")
    return destination, size, digest.hexdigest()


def finish(root, plan, disposition, archive=None, *, observed_sha=None, observed_size=None, click_at=None):
    """Caller holds the Baseline lock. Failed research may still be safely closed."""
    from experiments.runners.baseline_launch import observe, verify_artifacts, write_record

    if disposition not in ("deleted", "cancelled"):
        raise ValueError("Explicit Notebook runtime disposition required")
    run_dir, claim = _read_reservation(root, plan)
    handoff_path = run_dir / "notebook_handoff.json"
    if disposition == "cancelled" and (archive is not None or click_at is not None):
        raise ValueError("Cancelled handoff cannot assert a completed run")
    if disposition == "deleted" and not handoff_path.is_file():
        raise ValueError("Notebook deletion requires a recorded handoff")
    report = dict(operator_disposition=disposition, automatic_colab_mutations=0,
                  automatic_reallocations=0, actual_http_post_count="UNKNOWN",
                  server_allocation_at_utc=None, artifact_verification="not_supplied",
                  technical="UNKNOWN", operator_reported_allocation_attempts="UNKNOWN",
                  operator_click_at_utc=None)
    if disposition == "deleted" and handoff_path.exists():
        handoff = policy.strict_json(policy.file_bytes(handoff_path))
        if handoff.get("launcher_claim") != claim:
            raise ValueError("Notebook handoff and reservation differ")
        handoff_at = handoff[policy.NOTEBOOK_START]
        if policy.utc_time(handoff_at) < policy.utc_time(claim["consumed_at_utc"]):
            raise ValueError("Notebook handoff predates consumption")
        report["operator_reported_allocation_attempts"] = 1
    else:
        handoff_at = None
    if click_at is not None:
        policy.validate_start(plan, click_at)
        if handoff_at is None or policy.utc_time(click_at) < policy.utc_time(handoff_at):
            raise ValueError("Notebook operator click observation predates handoff")
        report["operator_click_at_utc"] = click_at
    if archive:
        if handoff_at is None:
            raise ValueError("No verified Notebook handoff for Artifact recovery")
        try:
            attempt = run_dir / f"notebook_recovery_{uuid4().hex}"
            attempt.mkdir(mode=0o700)
            path, size, digest = _copy_artifact(archive, attempt)
            report.update(archive_sha256=digest, archive_bytes=size)
            if (observed_sha is not None and digest != observed_sha
                    or observed_size is not None and size != observed_size):
                raise ValueError("Downloaded Notebook ZIP differs from user observation")
            folder = unpack_notebook_artifacts(path, attempt / "artifacts")
            result = verify_artifacts(attempt, {"artifact_dir": str(folder)}, claim, handoff_at)
            report.update(artifact_verification="verified", technical=result)
        except (RuntimeError, ValueError, OSError, KeyError, TypeError, NotImplementedError,
                BadZipFile, LargeZipFile) as exc:
            report.update(artifact_verification="failed", artifact_error=type(exc).__name__)
    empty = observe(plan["session"], run_dir, f"notebook-final-{uuid4().hex}")
    report["cleanup"] = "confirmed_empty" if empty else "UNKNOWN"
    write_record(run_dir / f"notebook_finalization_{uuid4().hex}.json", report, durable=True)
    if not empty:
        raise RuntimeError("Notebook server state is UNKNOWN; reservation remains active")
    closed = run_dir / "notebook_reservation_closed.json"
    if os.path.lexists(closed):
        raise FileExistsError("Notebook reservation is already closed")
    sync_directory(run_dir)
    os.rename(root / RESERVATION, closed)
    sync_directory(run_dir)
    sync_directory((root / RESERVATION).parent)
    if disposition == "deleted" and report["technical"] != "PASS":
        raise RuntimeError("Notebook reservation closed without a verified research PASS")
    return run_dir


def handoff(root, plan, run_dir, payload, claim, bootstrap, *, prompt=input):
    from experiments.runners.baseline_launch import observe, write_record
    from experiments.runners.remote_bootstrap import render_bootstrap

    readiness = prompt("Type ready immediately before your single Notebook L4 allocation (or cancel): ")
    if readiness == "cancel":
        return finish(root, plan, "cancelled")
    if readiness != "ready":
        raise ValueError("Notebook allocation intent is UNKNOWN; reservation remains active")
    if _read_reservation(root, plan) != (run_dir, claim):
        raise ValueError("Notebook handoff reservation changed")
    if not observe(plan["session"], run_dir, "notebook-immediately-before"):
        raise RuntimeError("Notebook pre-allocation server state is UNKNOWN")
    handed_at = policy.validate_start(plan)
    if policy.utc_time(handed_at) < policy.utc_time(claim["consumed_at_utc"]):
        raise ValueError("Notebook WSL clock moved backwards")
    payload = {key: value for key, value in payload.items() if key != "archive_entries"}
    payload.update(mode=policy.NOTEBOOK, repo_ref=claim["git_commit"], launcher_claim=claim,
                   **{policy.NOTEBOOK_START: handed_at})
    payload["handoff_sha256"] = policy.digest(policy.canonical(payload))
    content = render_bootstrap(payload).encode()
    with os.fdopen(os.open(bootstrap, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "wb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    recorded_at = policy.validate_start(plan)
    if policy.utc_time(recorded_at) < policy.utc_time(handed_at):
        raise ValueError("Notebook WSL clock moved backwards during handoff")
    write_record(run_dir / "notebook_handoff.json", {
        "launcher_claim": claim, policy.NOTEBOOK_START: handed_at,
        "bootstrap_sha256": policy.digest(content), "automatic_session_cleanup": False,
        "server_allocation_at_utc": None, "recorded_at_utc": recorded_at,
    }, durable=True)
    sync_directory(run_dir)
    policy.validate_start(plan)
    print(f"Private Notebook Bootstrap: {bootstrap}", flush=True)
    disposition = prompt("Type deleted after one manual allocation and runtime deletion, or cancelled: ")
    archive = prompt("Path to a downloaded result ZIP (blank if unavailable): ").strip() if disposition == "deleted" else ""
    click_at = prompt("Observed click timestamp in UTC (blank if unavailable): ").strip() if disposition == "deleted" else ""
    return finish(root, plan, disposition, archive or None, click_at=click_at or None)
