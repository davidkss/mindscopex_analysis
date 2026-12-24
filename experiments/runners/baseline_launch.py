"""The single-attempt Baseline lifecycle and private CLI evidence."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess

from experiments import growth019_baseline_policy as policy
from experiments.runners import baseline_git, validation_cli_environment
from experiments.runners.remote_bootstrap import render_bootstrap

USAGE = re.compile(
    r"Current balance: (?P<balance>-?[0-9]+\.[0-9]{2}) compute units\n"
    r"Usage rate: (?P<usage>[0-9]+\.[0-9]{2})/hr\nActive assignments: (?P<assignments>[0-9]+)"
)


def write_record(path, value, *, durable=False):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
        if durable:
            stream.flush()
            os.fsync(stream.fileno())


def capture(*args, allocation=False):
    command = ["colab", *args]
    record = dict(command=command, at_utc=datetime.now(timezone.utc).isoformat())
    env = dict(os.environ, COLAB_CLI_ASSIGN_RETRIES="0", COLAB_CLI_RETRY_BACKOFF="0") if allocation else None
    try:
        result = subprocess.run(command, capture_output=True, text=True, env=env, check=False, timeout=180)
        record.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr)
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as error:
        def output(name):
            value = getattr(error, name, "") or ""
            return value.decode(errors="replace") if isinstance(value, bytes) else value
        record.update(returncode=None, stdout=output("stdout"), stderr=output("stderr"), error=type(error).__name__)
    return record


def _successful_stdout(record):
    if record["returncode"] == 0 and not record["stderr"].strip():
        return record["stdout"].strip()


def observe(session, run_dir, phase):
    status = capture("status", "-s", session)
    sessions = capture("sessions")
    usage = capture("usage")
    absent = _successful_stdout(status) == f"[colab] Session '{session}' not found."
    no_sessions = _successful_stdout(sessions) == "[colab] No active sessions found on server."
    match = USAGE.fullmatch(_successful_stdout(usage) or "")
    counts = match.groupdict() if match else None
    empty = bool(absent and no_sessions and counts and counts["usage"] == "0.00" and counts["assignments"] == "0")
    write_record(run_dir / f"server_state_{phase}.json", dict(
        status=status, sessions=sessions, usage=usage, parsed=dict(
            target_absent=absent, no_active_sessions=no_sessions, usage=counts, empty=empty),
    ))
    return empty


def allocation_status(result, post_failure_empty):
    if result["returncode"] == 0 and "[colab] Session READY." in result["stdout"].splitlines():
        return "SUCCESS"
    if result["returncode"] not in (None, 0) and post_failure_empty:
        return "FAILED_CONFIRMED"
    return "UNKNOWN"


def _cli_policy(plan, root):
    # The Attempt6 identity is a fixed local prerequisite, never part of the Baseline ZIP.
    from experiments import runtime_smoke

    identity = runtime_smoke._read_pinned_draft(
        root / runtime_smoke.ATTEMPT6_DRAFT.relative_to(runtime_smoke.ROOT),
        runtime_smoke.ATTEMPT6_DRAFT_SHA, "Attempt6",
    )["execution_environment"]
    if policy.digest(policy.canonical(identity)) != plan["draft"]["environment"]["identity_sha256"]:
        raise ValueError("Baseline environment identity mismatch")
    return dict(plan["authorization_policy"], execution_environment=identity)


def _cleanup(session, run_dir):
    stop = capture("stop", "-s", session)
    empty = observe(session, run_dir, "cleanup")
    write_record(run_dir / "session_cleanup.json", dict(
        stop=stop, stop_attempts=1, server_empty=empty,
        status="confirmed_empty" if empty and stop["returncode"] == 0 else "manual_confirmation_required",
    ))
    if not empty or stop["returncode"] != 0:
        raise RuntimeError("Baseline cleanup requires user confirmation")


def run(*, plan, root, run_dir, payload, local_config, bootstrap, recover, transfer, execute, verify_result):
    from experiments.runners import baseline_notebook

    archive = run_dir / "source.zip"
    session = plan["session"]
    notebook = policy.execution_mode(plan["draft"]) == policy.NOTEBOOK
    environment = _cli_policy(plan, root)
    with policy.execution_lock(root):
        baseline_notebook.require_no_reservation(root)
        policy.require_approved(plan, root=root)
        policy.require_unconsumed(plan, root)
        validation_cli_environment.verify_validation_cli_environment(environment, root)
        validation_cli_environment.require_baseline_update_check_disabled()
        initial_head = baseline_git.trust_gate(root, plan)
        if notebook:
            baseline_notebook.verify_cli_inventory()
        if not observe(session, run_dir, "before"):
            raise RuntimeError("Baseline requires unambiguous empty server state before allocation")
        head = baseline_git.trust_gate(root, plan)
        if head != initial_head:
            raise ValueError("Baseline Git HEAD changed before allocation")
        write_record(run_dir / "git_gate.json", dict(remote="origin", branch="main", head=head,
                                                   fetches=2, result="verified"))
        policy.verify_archive(archive, policy.archive_hashes(root, plan))
        policy.pinned_bytes(archive, payload["source_archive_sha256"])
        policy.pinned_bytes(local_config, plan["config_sha256"])
        policy.require_unconsumed(plan, root)
        start = policy.validate_start(plan)
        claim = policy.claim_record(plan, payload["source_archive_sha256"], head, start)
        if notebook:
            baseline_notebook.reserve(root, run_dir, claim)
        policy.exclusive_record(root / policy.LAUNCHER_LEDGER, plan["authorization_id"], claim)
        if notebook:
            baseline_notebook.sync_directory(root / policy.LAUNCHER_LEDGER)
            baseline_notebook.sync_directory(root / "results")
            return baseline_notebook.handoff(root, plan, run_dir, payload, claim, bootstrap)
        request_start = policy.validate_start(plan)
        if policy.utc_time(request_start) < policy.utc_time(start):
            raise ValueError("Baseline clock moved backwards before allocation")
        payload.update(repo_ref=head, launcher_claim=claim, allocation_started_at_utc=request_start)
        write_record(run_dir / "authorization_execution.json", dict(
            launcher_claim=claim, allocation_started_at_utc=request_start, automatic_session_cleanup=True,
        ))
        with bootstrap.open("w", encoding="utf-8") as stream:
            stream.write(render_bootstrap(payload))
        # Recheck again after writing evidence, directly before starting the assignment child.
        policy.validate_start(plan)
        allocation_attempted = False
        original = None
        try:
            allocation_attempted = True
            result = capture("new", "-s", session, "--gpu", environment["gpu"], allocation=True)
            post_failure_empty = False
            if allocation_status(result, False) != "SUCCESS":
                post_failure_empty = observe(session, run_dir, "after_failed_allocation")
            status = allocation_status(result, post_failure_empty)
            write_record(run_dir / "allocation_attempt.json", dict(
                status=status, result=result, logical_attempts=1, automatic_reallocations=0,
                cleanup_required=True, http_post_count="UNKNOWN",
            ))
            if status != "SUCCESS":
                if status == "FAILED_CONFIRMED":
                    write_record(run_dir / "artifact_recovery.json", dict(
                        artifact_dir=None, attempts=[], status="skipped",
                        reason="observed_empty_after_failed_allocation", remote_execution_started=False,
                    ))
                else:
                    try:
                        recover()
                    except Exception as recovery_error:
                        error = RuntimeError("Baseline allocation status UNKNOWN")
                        error.add_note(f"Artifact recovery error: {recovery_error}")
                        raise error from recovery_error
                raise RuntimeError(f"Baseline allocation {status}")
            try:
                policy.pinned_bytes(archive, payload["source_archive_sha256"])
                policy.pinned_bytes(local_config, plan["config_sha256"])
                transfer()
                execute()
            except BaseException as error:
                try:
                    recover()
                except Exception as recovery_error:
                    error.add_note(f"Artifact recovery error: {recovery_error}")
                raise
            verify_result(recover(), claim, request_start)
        except BaseException as error:
            original = error
            raise
        finally:
            if allocation_attempted:
                try:
                    _cleanup(session, run_dir)
                except Exception as error:
                    if original is None:
                        raise
                    original.add_note(f"Baseline cleanup requires confirmation: {error}")
    return run_dir


def verify_artifacts(run_dir, recovery, claim, started_at):
    if not recovery.get("artifact_dir"):
        raise RuntimeError("Baseline artifacts could not be recovered")
    folder = Path(recovery["artifact_dir"])
    record = policy.strict_json(policy.file_bytes(folder / "job_manifest.json"))
    notebook = policy.execution_mode(claim) == policy.NOTEBOOK
    start_field = policy.NOTEBOOK_START if notebook else "allocation_started_at_utc"
    expected = dict(claim, **{start_field: started_at})
    if record.get("status") != "succeeded" or any(record.get(key) != value for key, value in expected.items()):
        raise RuntimeError("Recovered Baseline job does not match Launcher provenance")
    if policy.execution_mode(record) != policy.execution_mode(claim):
        raise RuntimeError("Recovered Baseline mode differs from Launcher provenance")
    inventory_path = folder / "artifact_inventory.json"
    inventory = policy.strict_json(policy.file_bytes(inventory_path))
    if set(inventory) != {p.name for p in folder.iterdir()} - {
        "job.log", "job_manifest.json", "artifact_inventory.json",
    }:
        raise RuntimeError("Baseline artifact inventory is incomplete")
    for name, fingerprint in inventory.items():
        if Path(name).name != name:
            raise RuntimeError("Unsafe Baseline artifact inventory")
        data = policy.pinned_bytes(folder / name, fingerprint["sha256"])
        if len(data) != fingerprint["nbytes"]:
            raise RuntimeError("Recovered Baseline artifact size mismatch")
    if notebook:
        if "allocation_started_at_utc" in record:
            raise ValueError("Notebook artifact claims an automatic allocation timestamp")
        execution = policy.strict_json(policy.file_bytes(folder / "execution_manifest.json"))
        if any(execution.get(key) != value for key, value in expected.items()) or "allocation_started_at_utc" in execution:
            raise ValueError("Notebook execution manifest does not match Launcher provenance")
        result = policy.strict_json(policy.file_bytes(folder / "result.json"))
        technical = record.get("technical")
        if (technical not in ("PASS", "FAIL") or result.get("technical") != technical
                or record.get("artifact_readback") != "PASS"):
            raise ValueError("Notebook technical result differs from Job manifest")
        required = {"execution_manifest.json", "environment.json", "pre_model_environment.json", "result.json"}
        required.update(f"load_{stage}.json" for stage in ("files", "processor", "model", "sae"))
        if technical == "PASS":
            required.update(f"phase_{phase}.json" for phase in "ABCD")
            required.update(f"{phase}-crt_fresh_v2_growth_{case}-{repeat}.json"
                            for phase in "ABCD" for case in ("019", "004", "016")
                            for repeat in range(3 if phase == "A" else 1))
            required.update(f"A-crt_fresh_v2_growth_{case}-0-raw-{step}.bin"
                            for case in ("019", "004", "016") for step in range(5))
        if not required <= inventory.keys() or not (folder / "job.log").is_file():
            raise ValueError("Notebook artifacts missing required results")
        pre_model = policy.strict_json(policy.file_bytes(folder / "pre_model_environment.json"))
        if pre_model.get("status") != "PASS" or pre_model.get("differs") != []:
            raise ValueError("Notebook pre-model gate was not verified")
    write_record(run_dir / "baseline_launcher_verification.json", dict(
        status="verified", logical_allocation_attempts=1, automatic_reallocations=0,
        source_archive_sha256=claim["source_archive_sha256"],
        remote_artifact_inventory_sha256=policy.digest(policy.file_bytes(inventory_path)),
        technical=record["technical"],
    ))
    return record["technical"]
