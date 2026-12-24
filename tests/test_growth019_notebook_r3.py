"""CPU-only tests for the approved Notebook handoff boundaries."""

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from contextlib import nullcontext
from datetime import timedelta
import ast
import json
import os
import shutil
import signal
import stat
import subprocess
import time
import zipfile

import pytest

from experiments import diagnose_rate027_baseline, growth019_baseline_policy as policy
from experiments.growth019_baseline_checks import SafetyFailure
from experiments.jobs import growth019_baseline as job
from experiments.runners import baseline_git, baseline_launch, baseline_notebook, launch_colab
from experiments.runners import remote_bootstrap, validation_cli_environment
from experiments.runners.collect_artifacts import unpack_notebook_artifacts
from scripts.verify_reapproval import verify_reapproval
from test_growth019_authorization_v2 import _state, fixture


@pytest.fixture
def notebook(fixture):
    for path in (policy.NOTEBOOK_CONFIG, policy.NOTEBOOK_CRITERIA):
        shutil.copyfile(policy.ROOT / path, fixture.root / path)
    fixture.draft = policy.study_draft(fixture.root, fixture.auth, fixture.session, mode=policy.NOTEBOOK)
    fixture.write_draft(fixture.draft)
    return fixture


@pytest.fixture
def clock(notebook, monkeypatch):
    original = policy.validate_start

    def fixed(*args, **kwargs):
        if kwargs.get("clock") is None:
            kwargs["clock"] = lambda: notebook.fixed
        return original(*args, **kwargs)

    monkeypatch.setattr(policy, "validate_start", fixed)
    return notebook.fixed.isoformat()


def test_candidate_criteria_and_config_have_exact_delta():
    original = policy.load_criteria()
    candidate = policy.load_criteria(mode=policy.NOTEBOOK)
    expected = deepcopy(original)
    l4 = expected["environment"]["l4"]
    assert l4["python"] == "3.13.16 (main, Oct  1 2026, 15:40:24) [GCC 13.3.0]"
    assert (l4["cudnn_version"], l4["packages"]["nvidia-cudnn-cu12"]) == (92801, "9.28.1.4")
    l4.update(python="3.13.18 (main, Oct 26 2026, 15:28:15) [GCC 13.3.0]", cudnn_version=92400)
    l4["packages"]["nvidia-cudnn-cu12"] = None
    assert candidate == expected
    assert policy.canonical(candidate) == policy.canonical(expected)
    old = (policy.ROOT / policy.CONFIG).read_bytes()
    assert (policy.ROOT / policy.NOTEBOOK_CONFIG).read_bytes() == old.replace(
        policy.CRITERIA.as_posix().encode(), policy.NOTEBOOK_CRITERIA.as_posix().encode(),
    )


def test_cli_draft_and_approval_do_not_gain_notebook_authority(fixture):
    approval = fixture.approve()
    assert "mode" not in fixture.plan()["draft"] and "mode" not in approval
    assert approval["limits"]["automatic_session_cleanup"] is True
    with pytest.raises(ValueError, match="mode"):
        policy.build_plan(authorization_id=fixture.auth, root=fixture.root, mode=policy.NOTEBOOK)


def test_notebook_approval_requires_matching_mode_config_and_environment(notebook, clock):
    notebook.approve()
    assert notebook.plan()["draft"]["mode"] == policy.NOTEBOOK
    assert notebook.plan()["draft"]["limits"]["automatic_session_cleanup"] is False
    with pytest.raises(ValueError, match="mode"):
        policy.build_plan(authorization_id=notebook.auth, root=notebook.root, mode=policy.CLI)
    with pytest.raises(ValueError, match="SHA"):
        policy.build_plan(notebook.root / policy.CONFIG, notebook.auth, root=notebook.root, mode=policy.NOTEBOOK)
    approval = json.loads((notebook.folder / "approval.json").read_bytes())
    notebook.write_approval(dict(approval, mode="cli"))
    with pytest.raises(ValueError, match="approval"):
        notebook.plan()
    notebook.write_approval(approval)
    criteria = notebook.root / policy.NOTEBOOK_CRITERIA
    criteria.write_bytes(criteria.read_bytes() + b" ")
    with pytest.raises(ValueError, match="SHA"):
        notebook.plan()


@pytest.fixture
def preflight(notebook, clock, monkeypatch):
    calls = []
    server = {"empty": True}
    monkeypatch.setattr(baseline_launch, "_cli_policy", lambda *_: {"gpu": "L4"})
    monkeypatch.setattr(validation_cli_environment, "verify_validation_cli_environment", lambda *_: None)
    monkeypatch.setattr(validation_cli_environment, "require_baseline_update_check_disabled", lambda: None)
    monkeypatch.setattr(baseline_git, "trust_gate", lambda *_: "a" * 40)
    monkeypatch.setattr(baseline_notebook, "verify_cli_inventory", lambda: calls.append("audit"))

    def capture(command, *args, **kwargs):
        calls.append(command)
        assert command in ("status", "sessions", "usage"), command
        return dict(returncode=int(not server["empty"]), stdout=_state(notebook.session, command), stderr="")

    monkeypatch.setattr(baseline_launch, "capture", capture)
    monkeypatch.setattr(launch_colab, "run_cmd", Mock(side_effect=AssertionError("CLI mutation")))
    monkeypatch.setattr(launch_colab, "run_cmd_retry", Mock(side_effect=AssertionError("CLI mutation")))
    return calls, server


def start(notebook):
    return launch_colab.launch_baseline(
        notebook.root / policy.NOTEBOOK_CONFIG, notebook.root, None, notebook.auth, gpu="L4",
        tpu=None, keep_session=False, exec_timeout=900, allocation_attempts=1,
        allocation_retry_delay=0, dry_run=False, mode=policy.NOTEBOOK,
    )


def test_pending_and_uncertain_server_do_not_consume(notebook, preflight):
    calls, server = preflight
    with pytest.raises(ValueError, match="PENDING"):
        start(notebook)
    assert calls == []
    notebook.approve()
    server["empty"] = False
    with pytest.raises(RuntimeError, match="empty server"):
        start(notebook)
    assert calls == ["audit", "status", "sessions", "usage"]
    assert not notebook.ledger.exists() and not (notebook.root / baseline_notebook.RESERVATION).exists()


def test_notebook_cancel_leaves_claim_consumed_but_closes_reservation(notebook, preflight, monkeypatch):
    notebook.approve()
    handoff = baseline_notebook.handoff
    monkeypatch.setattr(baseline_notebook, "handoff", lambda *a: handoff(*a, prompt=lambda _: "cancel"))
    run_dir = start(notebook)
    assert (run_dir / "notebook_reservation_closed.json").is_file()
    assert not (run_dir / "remote_bootstrap.py").exists()
    with pytest.raises(FileExistsError, match="consumed"):
        start(notebook)


def test_handoff_crash_and_unknown_cleanup_keep_cross_mode_barrier(notebook, preflight, monkeypatch):
    calls, server = preflight
    notebook.approve()
    handoff = baseline_notebook.handoff
    values = iter(("ready",))
    monkeypatch.setattr(baseline_notebook, "handoff", lambda *a: handoff(*a, prompt=lambda _: next(values)))
    with pytest.raises(StopIteration):
        start(notebook)
    run_dir = next((notebook.root / "results/runs").iterdir())
    record = json.loads((run_dir / "notebook_handoff.json").read_bytes())
    assert "allocation_started_at_utc" not in record and record[policy.NOTEBOOK_START]
    assert stat.S_IMODE((run_dir / "remote_bootstrap.py").stat().st_mode) == 0o600
    with pytest.raises(RuntimeError, match="Unresolved"):
        start(notebook)
    cli_id = "fixture-cli-after-handoff"
    cli_draft = policy.study_draft(notebook.root, cli_id, "fixture-cli-session")
    cli_draft.update(not_before="2026-12-10T04:00:00Z", not_after="2026-12-10T06:00:00Z")
    cli_folder = notebook.root / policy.AUTHORIZATIONS / cli_id
    cli_folder.mkdir()
    raw = policy.canonical(cli_draft)
    (cli_folder / "draft.json").write_bytes(raw)
    approval = policy.canonical(policy.expected_approval(cli_draft, policy.digest(raw),
                                                        "2026-12-10T04:30:00Z", risk_accepted=True))
    (cli_folder / "approval.json").write_bytes(approval)
    (cli_folder / "approval.sha256").write_text(policy.digest(approval) + "\n")
    with pytest.raises(RuntimeError, match="Unresolved"):
        launch_colab.launch_baseline(notebook.root / policy.CONFIG, notebook.root, None, cli_id,
                                     gpu="L4", tpu=None, keep_session=False, exec_timeout=900,
                                     allocation_attempts=1, allocation_retry_delay=0, dry_run=False)
    with pytest.raises(RuntimeError, match="Unresolved"):
        verify_reapproval(notebook.root, notebook.auth, "registered")
    with policy.execution_lock(notebook.root):
        with pytest.raises(RuntimeError, match="Unresolved"):
            baseline_notebook.require_no_reservation(notebook.root)
        server["empty"] = False
        with pytest.raises(RuntimeError, match="UNKNOWN"):
            baseline_notebook.finish(notebook.root, notebook.plan(), "deleted")
        with pytest.raises(RuntimeError, match="Unresolved"):
            baseline_notebook.require_no_reservation(notebook.root)
        server["empty"] = True
        with pytest.raises(RuntimeError, match="closed without"):
            baseline_notebook.finish(notebook.root, notebook.plan(), "deleted")
    assert calls[:4] == ["audit", "status", "sessions", "usage"]
    assert (notebook.ledger / f"{notebook.auth}.json").is_file()


@pytest.fixture
def transport(notebook, clock):
    notebook.approve()
    plan = notebook.plan()
    config = notebook.root / policy.NOTEBOOK_CONFIG
    output = notebook.root / "output"
    archive = notebook.root / "transport.zip"
    digest = policy.make_archive(notebook.root, archive, plan)
    assert policy.make_archive(notebook.root, notebook.root / "same-source.zip", plan) == digest
    claim = policy.claim_record(plan, digest, "a" * 40, clock)
    envelope = dict(job=policy.JOB, job_path="experiments/jobs/growth019_baseline.py", run_name=policy.RUN,
                    source="archive", validation_authorization=notebook.auth, repo_ref="a" * 40,
                    remote_repo_dir=str(notebook.root), remote_output_root=str(output), remote_config_path=str(config),
                    remote_source_archive=str(archive), source_archive_sha256=digest, launcher_claim=claim,
                    mode=policy.NOTEBOOK, **{policy.NOTEBOOK_START: clock},
                    **{key: plan[key] for key in policy.EXECUTION_FIELDS})
    envelope["handoff_sha256"] = policy.digest(policy.canonical(envelope))
    return plan, config, output, envelope


def reseal(envelope):
    envelope.pop("handoff_sha256", None)
    envelope["handoff_sha256"] = policy.digest(policy.canonical(envelope))
    return envelope


@pytest.mark.parametrize(("change", "error"), [
    ({"mode": "cli"}, "mode"),
    ({"config_sha256": "0" * 64}, "claim scope"),
    ({policy.NOTEBOOK_START: "2026-12-10T04:59:59Z"}, "predates"),
    ({policy.NOTEBOOK_START: "2026-12-10T05:00:01Z"}, "future"),
    ({"allocation_started_at_utc": "2026-12-10T05:00:00Z"}, "server allocation"),
])
def test_notebook_transport_rejects_resealed_mismatches(notebook, transport, change, error):
    plan, config, output, envelope = transport
    valid = policy.validate_transport(plan, envelope, config, output, notebook.root)
    assert "allocation_started_at_utc" not in valid
    with pytest.raises(ValueError, match=error):
        policy.validate_transport(plan, reseal(dict(envelope, **change)), config, output, notebook.root)


def test_notebook_transport_rejects_unsigned_edit_and_expiry(notebook, transport):
    plan, config, output, envelope = transport
    with pytest.raises(ValueError, match="handoff digest"):
        policy.validate_transport(plan, dict(envelope, repo_ref="b" * 40), config, output, notebook.root)
    with pytest.raises(ValueError, match="expired"):
        policy.validate_transport(plan, envelope, config, output, notebook.root,
                                  clock=lambda: notebook.fixed + timedelta(hours=2))


def test_rendered_worker_checks_config_before_extracting_notebook_sources(notebook, transport, monkeypatch):
    plan, config, _, envelope = transport
    tree = ast.parse(remote_bootstrap.render_bootstrap(envelope))
    launch = next(node for node in tree.body if isinstance(node, ast.Assign) and
                  any(isinstance(t, ast.Name) and t.id == "notebook_result" for t in node.targets))
    worker = launch.value.args[0].value
    namespace = {}
    exec(worker.rsplit("\nmain()", 1)[0], namespace)
    expected = policy.archive_hashes(notebook.root, plan)
    monkeypatch.setitem(namespace, "prepare_notebook_archive", lambda: expected)
    extract = Mock(side_effect=AssertionError("Archive reached extraction"))
    monkeypatch.setitem(namespace, "prepare_source", extract)
    original = config.read_bytes()
    config.write_bytes(original + b" ")
    with pytest.raises(ValueError, match="uploaded file SHA"):
        namespace["prepare_baseline"]()
    extract.assert_not_called()
    config.write_bytes(original)
    with pytest.raises(AssertionError, match="reached extraction"):
        namespace["prepare_baseline"]()
    extract.assert_called_once()


@pytest.mark.parametrize("drift", [None, "python", "cudnn", "package", "flags", "gpu", "measurement"])
def test_premodel_uses_measured_environment_before_runtime_claim(notebook, transport, monkeypatch, drift):
    import torch

    plan, config, output, envelope = transport
    ledger = notebook.root / "bootstrap"
    policy.exclusive_record(ledger, notebook.auth, envelope)
    monkeypatch.setattr(job, "ROOT", notebook.root)
    monkeypatch.setattr(job, "BOOTSTRAP_LEDGER", ledger)
    expected = plan["criteria"]["environment"]["l4"]
    value = deepcopy(expected)
    value.update(cuda_available=True, gpus=[deepcopy(expected["gpu"])], environment_variables=dict(expected["env"]))
    value["packages"] = {p: {"version": v} if v is not None else None for p, v in expected["packages"].items()}
    if drift == "python":
        value["python"] = "different"
    elif drift == "cudnn":
        value["cudnn_version"] = 92801
    elif drift == "package":
        value["packages"]["nvidia-cudnn-cu12"] = {"version": "9.28.1.4"}
    elif drift == "flags":
        value["environment_variables"]["PYTHONHASHSEED"] = "private-fixture-value"
    elif drift == "gpu":
        value["gpus"][0]["name"] = "T4"
    measure = Mock(side_effect=RuntimeError("measurement failed")) if drift == "measurement" else Mock(return_value=value)
    monkeypatch.setattr(diagnose_rate027_baseline, "runtime_environment", measure)
    monkeypatch.setattr(torch.cuda, "device", lambda _: nullcontext())
    monkeypatch.setattr(torch.cuda, "is_bf16_supported", lambda *, including_emulation: not including_emulation)
    backend = Mock()
    monkeypatch.setattr(job, "BaselineBackend", backend)
    phases = Mock(return_value={"technical": "PASS"})
    monkeypatch.setattr(job, "run_phases", phases)
    runtime_claim = notebook.root / policy.RUNTIME_LEDGER / f"{notebook.auth}.json"
    if drift:
        with pytest.raises(SafetyFailure, match="pre-model"):
            job.run(config, output, notebook.auth)
        assert not runtime_claim.exists()
        backend.assert_not_called()
        phases.assert_not_called()
    else:
        job.run(config, output, notebook.auth)
        backend.return_value.load.assert_called_once()
        assert runtime_claim.is_file()
        with pytest.raises(SafetyFailure, match="Existing Baseline artifact directory"):
            job.run(config, output, notebook.auth)
    measure.assert_called_once()
    report = (output / policy.RUN / "pre_model_environment.json").read_text()
    assert "private-fixture-value" not in report


@pytest.mark.parametrize("worker", [
    "import time; time.sleep(5)",
    "import time; print('partial', flush=True); time.sleep(5)",
    "import os, signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); os.fork(); time.sleep(5)",
    "import time; print('prepared', flush=True); time.sleep(.4); time.sleep(.4)",
])
def test_single_deadline_reaps_silent_output_fork_and_late_stage(tmp_path, worker):
    scope = {}
    exec(remote_bootstrap.NOTEBOOK_SUPERVISOR, scope)
    start_at = time.monotonic()
    result = scope["notebook_process_budget"](worker, tmp_path, seconds=.72, grace=.18)
    assert time.monotonic() - start_at < 2
    assert (result["status"], result["process_group_exit_observed"]) == ("TIMEOUT", True)
    assert next(tmp_path.glob("*/process_status.json")).is_file()
    if "print" in worker:
        assert next(tmp_path.glob("*/bootstrap.log")).read_bytes()


def test_notebook_worker_completes_within_budget(tmp_path):
    scope = {}
    exec(remote_bootstrap.NOTEBOOK_SUPERVISOR, scope)
    result = scope["notebook_process_budget"]("print('complete')", tmp_path, seconds=2, grace=.2)
    assert result["status"] == "COMPLETE"
    assert result["deadline_seconds"] == 2


def test_notebook_timeout_reports_unknown_when_group_exit_cannot_be_confirmed(tmp_path, monkeypatch):
    scope = {}
    exec(remote_bootstrap.NOTEBOOK_SUPERVISOR, scope)
    spawned = []

    def create(*args, **kwargs):
        child = subprocess.Popen(*args, **kwargs)
        spawned.append(child)
        return child

    fake_os = SimpleNamespace(**vars(os))
    fake_os.killpg = lambda *_: None
    monkeypatch.setitem(scope, "os", fake_os)
    monkeypatch.setitem(scope, "subprocess", SimpleNamespace(
        Popen=create, DEVNULL=subprocess.DEVNULL, STDOUT=subprocess.STDOUT,
    ))
    try:
        result = scope["notebook_process_budget"]("import time; time.sleep(3)", tmp_path, seconds=.6, grace=.15)
        assert result["status"] == "UNKNOWN"
        assert result["process_group_exit_observed"] is False
    finally:
        for child in spawned:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=2)


@pytest.mark.parametrize("names", [
    ("../escape",), ("/absolute",), ("nested\\escape",), ("Case.json", "case.json"),
    ("symlink",), tuple(f"file-{i}" for i in range(257)),
])
def test_notebook_archive_rejects_unsafe_and_oversized_index(tmp_path, names):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        for name in names:
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = ((stat.S_IFLNK if name == "symlink" else stat.S_IFREG) | 0o600) << 16
            bundle.writestr(entry, b"x")
    with pytest.raises(ValueError, match="Unsafe|limits"):
        unpack_notebook_artifacts(archive, tmp_path / "run")
    assert not (tmp_path / "run").exists()


def test_notebook_artifact_unpack_is_bounded_private_and_exclusive(tmp_path):
    archive = tmp_path / "good.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("job.log", "evidence")
    target = unpack_notebook_artifacts(archive, tmp_path / "run")
    assert stat.S_IMODE((target / "job.log").stat().st_mode) == 0o600
    with pytest.raises(FileExistsError):
        unpack_notebook_artifacts(archive, target)
    assert (target / "job.log").read_text() == "evidence"


def test_notebook_recovery_records_verification_and_technical_failure_separately(
    notebook, preflight, clock, monkeypatch,
):
    notebook.approve()
    handoff = baseline_notebook.handoff
    entries = iter(("ready",))
    monkeypatch.setattr(baseline_notebook, "handoff", lambda *a: handoff(*a, prompt=lambda _: next(entries)))
    with pytest.raises(StopIteration):
        start(notebook)
    run_dir = next((notebook.root / "results/runs").iterdir())
    received = json.loads((run_dir / "notebook_handoff.json").read_bytes())
    execution = dict(received["launcher_claim"], **{policy.NOTEBOOK_START: clock})
    manifest = dict(execution, status="succeeded", technical="FAIL", artifact_readback="PASS")
    files = {
        "execution_manifest.json": execution, "environment.json": {},
        "pre_model_environment.json": {"status": "PASS", "differs": []},
        "result.json": {"technical": "FAIL"},
        **{f"load_{name}.json": {} for name in ("files", "processor", "model", "sae")},
    }
    raw = {name: policy.canonical(value) for name, value in files.items()}
    inventory = {name: dict(sha256=policy.digest(data), nbytes=len(data)) for name, data in raw.items()}
    archive = notebook.root / "download.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        for name, data in raw.items():
            bundle.writestr(name, data)
        bundle.writestr("artifact_inventory.json", policy.canonical(inventory))
        bundle.writestr("job_manifest.json", policy.canonical(manifest))
        bundle.writestr("job.log", "synthetic CPU result")
    digest = policy.digest(archive.read_bytes())
    with policy.execution_lock(notebook.root):
        with pytest.raises(RuntimeError, match="closed without"):
            baseline_notebook.finish(notebook.root, notebook.plan(), "deleted", archive, observed_sha=digest)
    report = json.loads(next(run_dir.glob("notebook_finalization_*.json")).read_bytes())
    assert report["artifact_verification"] == "verified"
    assert report["technical"] == "FAIL"
    assert report["cleanup"] == "confirmed_empty"
    private_copy = next(run_dir.glob("notebook_recovery_*/downloaded_artifacts.zip"))
    assert private_copy.read_bytes() == archive.read_bytes()
