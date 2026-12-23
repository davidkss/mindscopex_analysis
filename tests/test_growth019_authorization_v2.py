"""CPU-only policy and Launcher boundary tests with temporary roots and remotes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
import stat
import subprocess
import zipfile

import pytest

from experiments import growth019_baseline_policy as policy
from experiments.runners import baseline_git, baseline_launch, launch_colab, validation_cli_environment
from scripts.verify_reapproval import ANCHOR_NAME, verify_reapproval
import test_growth019_baseline as baseline_tests


@pytest.fixture
def fixture(request):
    scenario = baseline_tests.PolicyTests()
    request.addfinalizer(scenario.doCleanups)
    scenario.setUp()
    return scenario


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True, text=True).stdout.strip()


def _commit(root):
    _git(root, "add", "--all")
    _git(root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "Test fixture")
    return _git(root, "rev-parse", "HEAD")


@pytest.fixture
def remote(fixture):
    with TemporaryDirectory() as temporary:
        bare = Path(temporary) / "remote.git"
        _git(Path(temporary), "init", "--bare", "-b", "main", str(bare))
        _git(fixture.root, "init", "-b", "main")
        _git(fixture.root, "remote", "add", "origin", str(bare))
        yield str(bare)


def _publish(root):
    result = _commit(root)
    _git(root, "push", "origin", "main")
    return result


def _add_draft(fixture, auth="baseline-fixture-2", session="fixture-session-2"):
    draft = policy.study_draft(fixture.root, auth, session)
    directory = fixture.root / policy.AUTHORIZATIONS / auth
    directory.mkdir()
    (directory / "draft.json").write_bytes(policy.canonical(draft) + b"\n")
    return directory, draft


def test_source_stable_across_ids_windows_and_approval_states(fixture):
    directory, draft = _add_draft(fixture)
    assert draft["source_content_sha256"] == fixture.pending["source_content_sha256"]
    fixture.approve()
    approved = fixture.plan()
    past = dict(draft, not_before="2020-01-01T00:00:00Z", not_after="2020-01-01T01:00:00Z")
    raw = policy.canonical(past)
    (directory / "draft.json").write_bytes(raw)
    past_approval = policy.canonical(policy.expected_approval(
        past, policy.digest(raw), "2020-01-01T00:10:00Z", risk_accepted=True,
    ))
    (directory / "approval.json").write_bytes(past_approval)
    (directory / "approval.sha256").write_text(policy.digest(past_approval) + "\n")
    assert fixture.plan() == approved
    expired = policy.build_plan(authorization_id=draft["authorization_id"], root=fixture.root)
    assert expired["allocation_authorized"]
    with pytest.raises(ValueError, match="expired"):
        policy.validate_start(expired, clock=lambda: fixture.fixed)
    _add_draft(fixture, "baseline-fixture-3", "fixture-session-3")
    assert policy.inventory_digest(policy.source_inventory(fixture.root)) == draft["source_content_sha256"]
    archive = fixture.root / "archive.zip"
    policy.make_archive(fixture.root, archive, approved)
    with zipfile.ZipFile(archive) as zipped:
        assert {name for name in zipped.namelist() if str(policy.AUTHORIZATIONS) in name} == {
            path.as_posix() for path in policy.selected_paths(approved)}
        assert zipped.testzip() is None


@pytest.mark.parametrize("name", ["../escape", "/absolute", "UPPER", "유니코드", "tab\t", "a" * 65])
def test_id_cannot_escape_or_use_noncanonical_name(fixture, name):
    with pytest.raises(ValueError):
        policy.build_plan(authorization_id=name, root=fixture.root)


def test_malformed_authorization_entries_cannot_be_excluded(fixture):
    for name in ("shadow.py", "approval.json"):
        path = fixture.folder / name
        path.write_text("{}")
        with pytest.raises(ValueError, match="Unexpected authorization"):
            policy.source_inventory(fixture.root)
        path.unlink()
    link = fixture.folder / "approval.json"
    link.symlink_to(fixture.folder / "draft.json")
    with pytest.raises(ValueError, match="Symlink"):
        fixture.plan()
    link.unlink()
    (fixture.folder / "extra").mkdir()
    with pytest.raises(ValueError, match="Unexpected authorization"):
        fixture.plan()


def test_duplicate_json_keys_and_legacy_copies_rejected(fixture):
    path = fixture.folder / "draft.json"
    path.write_bytes(path.read_bytes().rstrip()[:-1] + b',"schema":2}')
    with pytest.raises(ValueError, match="Duplicate JSON"):
        fixture.plan()
    shutil.copyfile(policy.ROOT / "experiments/inputs/growth019_baseline_authorization_draft.json", path)
    with pytest.raises(ValueError, match="Legacy schema"):
        fixture.plan()
    with pytest.raises(ValueError, match="Retired"):
        policy.build_plan(authorization_id=policy.LEGACY_ID, root=fixture.root)


def test_same_session_under_another_id_is_rejected(fixture):
    _add_draft(fixture, session=fixture.session)
    with pytest.raises(ValueError, match="duplicate Session"):
        fixture.plan()


def test_claim_and_host_lock_are_exclusive_across_threads(fixture):
    def consume():
        try:
            return policy.exclusive_record(fixture.ledger, fixture.auth, {"session":fixture.session})
        except FileExistsError:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        claims = list(pool.map(lambda _: consume(), range(12)))
        assert sum(claim is not None for claim in claims) == 1
        with policy.execution_lock(fixture.root):
            with pytest.raises(ValueError, match="owns the host lock"):
                pool.submit(lambda: next(_hold_lock(fixture.root))).result()
    _hold = _hold_lock(fixture.root)
    next(_hold)
    _hold.close()


def _hold_lock(root):
    with policy.execution_lock(root):
        yield


def test_trust_gate_fresh_fetch_refuses_stale_local_main(fixture, remote):
    fixture.approve()
    head = _publish(fixture.root)
    assert baseline_git.trust_gate(fixture.root, fixture.plan(), trusted_origin=remote) == head
    with TemporaryDirectory() as temporary:
        second = Path(temporary)
        _git(second, "clone", remote, ".")
        (second / "advance.md").write_text("advance\n")
        _publish(second)
    with pytest.raises(ValueError, match="freshly fetched"):
        baseline_git.trust_gate(fixture.root, fixture.plan(), trusted_origin=remote)
    assert _git(fixture.root, "rev-parse", "origin/main") != head


def test_trust_gate_fails_closed_on_fetch_error_or_untrusted_origin(fixture, remote, monkeypatch):
    fixture.approve()
    _publish(fixture.root)
    plan = fixture.plan()
    with pytest.raises(ValueError, match="Untrusted"):
        baseline_git.trust_gate(fixture.root, plan)
    baseline_git.trust_gate(fixture.root, plan, trusted_origin=remote)
    run_git = baseline_git.git
    fetch_error = subprocess.CalledProcessError(77, ["git", "fetch"])

    def fail_fetch(root, *args):
        if args[0] == "fetch":
            raise fetch_error
        return run_git(root, *args)

    monkeypatch.setattr(baseline_git, "git", fail_fetch)
    with pytest.raises(subprocess.CalledProcessError) as rejected:
        baseline_git.trust_gate(fixture.root, plan, trusted_origin=remote)
    assert rejected.value is fetch_error
    _git(fixture.root, "checkout", "--detach")
    with pytest.raises(subprocess.CalledProcessError):
        baseline_git.trust_gate(fixture.root, plan, trusted_origin=remote)


def test_untracked_approval_and_three_file_rewrite_fail_trust_gate(fixture, remote):
    _publish(fixture.root)
    fixture.approve()
    with pytest.raises(ValueError, match="dirty"):
        baseline_git.trust_gate(fixture.root, fixture.plan(), trusted_origin=remote)
    _publish(fixture.root)
    for name in policy.FILE_NAMES:
        _git(fixture.root, "update-index", "--assume-unchanged", str(fixture.folder / name))
    draft = dict(fixture.plan()["draft"], not_after="2026-12-10T07:00:00Z")
    fixture.write_draft(draft)
    draft_sha = policy.digest((fixture.folder / "draft.json").read_bytes())
    fixture.write_approval(policy.expected_approval(draft, draft_sha, "2026-12-10T04:40:00Z", risk_accepted=True))
    with pytest.raises(ValueError, match="HEAD Git Blob"):
        baseline_git.trust_gate(fixture.root, fixture.plan(), trusted_origin=remote)


def test_reapproval_pending_finalized_registered_and_pre_execution(fixture, remote):
    head = _publish(fixture.root)
    plan = fixture.pending
    anchor = dict(schema=policy.SCHEMA, commit=head, authorization_id=fixture.auth,
                  draft_sha256=plan["draft_sha256"], **{key:plan[key] for key in policy.DIGEST_FIELDS})
    path = fixture.root / ".git" / ANCHOR_NAME
    path.write_bytes(policy.canonical(anchor))
    path.chmod(0o600)
    for stage in ("pending", "finalized", "registered", "pre-execution"):
        if stage == "finalized":
            fixture.approve()
            for name in policy.FILE_NAMES[1:]:
                (fixture.folder / name).unlink()
        elif stage == "registered":
            fixture.approve()
        elif stage == "pre-execution":
            _publish(fixture.root)
        result = verify_reapproval(fixture.root, fixture.auth, stage, trusted_origin=remote,
                                   clock=lambda: fixture.fixed)
        assert result["gpu_execution_granted_by_tool"] is False
        assert result["audited_commit"] == head
    extra = fixture.root / "research" / "arbitrary.md"
    extra.write_text("not a permitted review document")
    with pytest.raises(ValueError, match="scope"):
        verify_reapproval(fixture.root, fixture.auth, "registered", trusted_origin=remote,
                          clock=lambda: fixture.fixed)
    extra.unlink()
    policy.exclusive_record(fixture.ledger, fixture.auth, {"session":fixture.session})
    with pytest.raises(FileExistsError):
        verify_reapproval(fixture.root, fixture.auth, "registered", trusted_origin=remote,
                          clock=lambda: fixture.fixed)


def test_update_check_requires_explicit_supported_setting(fixture):
    setting = fixture.root / "settings.json"
    with pytest.raises(ValueError):
        validation_cli_environment.require_baseline_update_check_disabled(setting)
    setting.write_text('{"enable_update_check":0}')
    with pytest.raises(ValueError):
        validation_cli_environment.require_baseline_update_check_disabled(setting)
    setting.write_text('{"enable_update_check":false}')
    validation_cli_environment.require_baseline_update_check_disabled(setting)


@pytest.mark.parametrize("raw", [
    b'{"enable_update_check":true}', b'{}', b'{"enable_update_check":"false"}',
    b'{"enable_update_check":false,"last_check":"not a date"}',
    b'{"enable_update_check":false,"latest_version":["0.7.5"]}',
    b'{"enable_update_check":false,"update_url":null}',
    b'{"enable_update_check":false,', b' ',
])
def test_update_check_rejects_cli_fallback_and_nonboolean_settings(fixture, raw):
    setting = fixture.root / "settings.json"
    setting.write_bytes(raw)
    with pytest.raises(ValueError):
        validation_cli_environment.require_baseline_update_check_disabled(setting)
    assert setting.read_bytes() == raw


def test_update_check_uses_cli_optional_fields_and_ignores_unknown_fields(fixture):
    setting = fixture.root / "settings.json"
    raw = b'{"enable_update_check":false,"last_check":"2026-12-10T03:00:00Z","latest_version":null,"unknown":{}}'
    setting.write_bytes(raw)
    validation_cli_environment.require_baseline_update_check_disabled(setting)
    assert setting.read_bytes() == raw


def test_update_check_probe_failure_refuses_baseline(fixture, monkeypatch):
    setting = fixture.root / "settings.json"
    setting.write_text('{"enable_update_check":false}')
    monkeypatch.setattr(validation_cli_environment, "PYTHON", str(fixture.root / "missing-interpreter"))
    with pytest.raises(ValueError, match="validation unavailable"):
        validation_cli_environment.require_baseline_update_check_disabled(setting)


def _state(session, command):
    return {
        "status": f"[colab] Session '{session}' not found.",
        "sessions": "[colab] No active sessions found on server.",
        "usage": "Current balance: 1783.33 compute units\nUsage rate: 0.00/hr\nActive assignments: 0",
    }.get(command, "")


@pytest.mark.parametrize("bad", ["status", "sessions", "usage", "assignments", "usage_rate", "ambiguous", "stderr"])
def test_observation_rejects_incomplete_or_inconsistent_cli_output(fixture, monkeypatch, bad):
    def capture(command, *_):
        text = _state(fixture.session, command)
        if bad == "assignments":
            text = text.replace("assignments: 0", "assignments: 1")
        elif bad == "usage_rate":
            text = text.replace("0.00/hr", "0.01/hr")
        elif bad == "ambiguous" and command == "status":
            text += "\nUnrecognized"
        return dict(returncode=1 if bad == command else 0, stdout=text, stderr="warning" if bad=="stderr" else "")

    monkeypatch.setattr(baseline_launch, "capture", capture)
    assert not baseline_launch.observe(fixture.session, fixture.root, "test")


@pytest.mark.parametrize("case", ["confirmed", "unknown", "upload_error", "job_error", "stop_error",
                                   "cleanup_unknown", "success", "preexisting"])
def test_launcher_single_allocation_recovery_and_cleanup(fixture, monkeypatch, case):
    fixture.approve()
    plan = fixture.plan()
    original_validate = policy.validate_start
    monkeypatch.setattr(policy, "validate_start", lambda plan, *a, **kw: original_validate(
        plan, *a, clock=lambda: fixture.fixed))
    monkeypatch.setattr(baseline_launch, "_cli_policy", lambda plan, root: {"gpu":"L4"})
    monkeypatch.setattr(validation_cli_environment, "verify_validation_cli_environment", lambda *a: None)
    monkeypatch.setattr(validation_cli_environment, "require_baseline_update_check_disabled", lambda: None)
    monkeypatch.setattr(baseline_git, "trust_gate", lambda *a: "a" * 40)
    calls = []
    observes = 0

    def capture(command, *args, **kwargs):
        nonlocal observes
        calls.append((command, args))
        if command == "status":
            observes += 1
        text = _state(fixture.session, command)
        result = dict(returncode=0, stdout=text, stderr="")
        if command == "new":
            assert kwargs == {"allocation": True}
            result.update(returncode=1, stdout="Service Unavailable") if case in ("confirmed", "unknown") else (
                result.update(stdout="[colab] Session READY."))
        if command == "sessions" and (case == "preexisting" or
                (case in ("unknown", "cleanup_unknown") and observes > 1)):
            result.update(returncode=1)
        if command == "stop" and case in ("stop_error", "job_error"):
            result.update(returncode=1)
        return result

    def recover(session, *_):
        calls.append(("recover", (session,)))
        return {"artifact_dir":None, "attempts":[]}

    def transfer(args, **kwargs):
        calls.append(("upload", tuple(args)))
        if case == "upload_error":
            raise RuntimeError("original upload error")

    def execute(args, **kwargs):
        calls.append(("exec", tuple(args)))
        if case == "job_error":
            raise RuntimeError("original execution error")

    monkeypatch.setattr(baseline_launch, "capture", capture)
    monkeypatch.setattr(launch_colab, "recover_validation_artifacts", recover)
    monkeypatch.setattr(launch_colab, "run_cmd_retry", transfer)
    monkeypatch.setattr(launch_colab, "run_cmd", execute)
    monkeypatch.setattr(baseline_launch, "verify_artifacts", lambda *a: calls.append(("verified", ())))

    def invoke():
        return launch_colab.launch_one(
            fixture.root / policy.CONFIG, root=fixture.root, authorization_id=fixture.auth, session=None,
            keep_session=False, default_gpu=None, default_tpu=None, exec_timeout=900,
            allocation_attempts=1, allocation_retry_delay=0, dry_run=False,
        )

    if case == "success":
        invoke()
        assert ("verified", ()) in calls
    else:
        with pytest.raises(RuntimeError) as caught:
            invoke()
        if case in ("job_error", "upload_error"):
            assert "original" in str(caught.value)
        if case == "job_error":
            assert "cleanup" in caught.value.__notes__[0]
    names = [entry[0] for entry in calls]
    if case == "preexisting":
        assert "new" not in names and "stop" not in names
        assert not (fixture.ledger / (fixture.auth + ".json")).exists()
        return
    assert names.count("new") == names.count("stop") == 1
    assert calls[names.index("stop")][1] == ("-s", fixture.session)
    assert ("recover" in names) == (case != "confirmed")
    assert ("upload" in names) == (case not in ("confirmed", "unknown"))
    assert (fixture.ledger / (fixture.auth + ".json")).is_file()
    run = next((fixture.root / "results/runs").iterdir())
    cleanup = json.loads((run / "session_cleanup.json").read_bytes())
    assert (cleanup["status"] == "confirmed_empty") == (case not in ("unknown", "cleanup_unknown", "job_error", "stop_error"))


def test_launcher_cli_main_does_not_cleanup_a_pending_or_foreign_session(fixture, monkeypatch):
    monkeypatch.setattr(launch_colab, "repo_root", lambda: fixture.root)
    monkeypatch.setattr("sys.argv", [
        "launch", str(fixture.root / policy.CONFIG), "--authorization", fixture.auth,
        "--allocation-attempts", "1", "--allocation-retry-delay", "0", "--exec-timeout", "900",
    ])
    # If the old outer finally were reachable, this would fail even with PENDING.
    monkeypatch.setattr(launch_colab, "run_cmd", lambda *a, **kw: pytest.fail("unexpected CLI"))
    with pytest.raises(ValueError, match="PENDING"):
        launch_colab.main()


def test_reapproval_rejects_anchor_scope_and_preserves_existing_approval(fixture, remote):
    first = fixture.approve()
    folder, second = _add_draft(fixture)
    head = _publish(fixture.root)
    raw = (folder / "draft.json").read_bytes()
    anchor = dict(schema=policy.SCHEMA, commit=head, authorization_id=second["authorization_id"],
                  draft_sha256=policy.digest(raw), **{key:second[key] for key in policy.DIGEST_FIELDS})
    path = fixture.root / ".git" / ANCHOR_NAME
    path.write_bytes(policy.canonical(anchor))
    path.chmod(0o600)
    _, third = _add_draft(fixture, "candidate-3", "session-3")

    def verify():
        return verify_reapproval(fixture.root, third["authorization_id"], "pending", trusted_origin=remote)

    assert verify()["stage"] == "pending"
    path.write_bytes(policy.canonical(dict(anchor, config_sha256="0" * 64)))
    with pytest.raises(ValueError, match="Audit anchor"):
        verify()
    path.write_bytes(policy.canonical(anchor))
    approval_bytes = (fixture.folder / "approval.json").read_bytes()
    fixture.write_approval(dict(first, approved_at="2026-12-10T04:29:00Z"))
    with pytest.raises(ValueError, match="outside reapproval scope"):
        verify()
    (fixture.folder / "approval.json").write_bytes(approval_bytes)
    (fixture.folder / "approval.sha256").write_text(policy.digest(approval_bytes) + "\n")
    shutil.rmtree(fixture.folder)
    with pytest.raises(ValueError, match="outside reapproval scope"):
        verify()


def _rendered_bootstrap(payload):
    from experiments.runners import remote_bootstrap

    source, _, _ = remote_bootstrap.render_bootstrap(payload).rpartition("\nmain()")
    functions = {}
    exec(compile(source, "<test-rendered-bootstrap>", "exec"), functions)
    return functions


def test_rendered_bootstrap_verifies_archive_before_creating_claim(fixture, monkeypatch):
    plan, config, output, record = fixture.transport()
    extracted = fixture.root / "unpacked"
    record["remote_repo_dir"] = str(extracted)
    calls = []
    monkeypatch.setattr(policy, "exclusive_record", lambda *args: calls.append(args))
    validate = policy.validate_start
    monkeypatch.setattr(policy, "validate_start", lambda plan, *a, **kw: validate(
        plan, *a, clock=lambda: fixture.fixed))

    def prepare(payload):
        return _rendered_bootstrap(payload)["prepare_baseline"]()

    import sys
    monkeypatch.setattr(sys, "path", list(sys.path))
    with pytest.raises(ValueError, match="SHA mismatch"):
        prepare(dict(record, source_archive_sha256="0" * 64))
    assert not extracted.exists() and not calls
    assert prepare(record) == extracted
    assert len(calls) == 1 and calls[0][1] == plan["authorization_id"]
    assert not (extracted / ".git").exists()


def test_launcher_rejects_session_timeout_and_attempt_overrides(fixture):
    for options in (dict(session="other"), dict(exec_timeout=901), dict(allocation_attempts=2),
                    dict(default_gpu="A100"), dict(keep_session=True)):
        settings = dict(session=None, keep_session=False, default_gpu=None, default_tpu=None,
                        exec_timeout=900, allocation_attempts=1, allocation_retry_delay=0)
        with pytest.raises(ValueError, match="must match approval"):
            launch_colab.launch_one(fixture.root / policy.CONFIG, root=fixture.root,
                                   authorization_id=fixture.auth, dry_run=True, **(settings | options))
    assert not (fixture.root / "results/runs").exists()


def test_success_artifacts_require_full_inventory_and_execution_identity(fixture):
    plan, _, _, record = fixture.transport()
    claim = record["launcher_claim"]
    started = fixture.fixed.isoformat()
    local = fixture.root / "launcher"
    local.mkdir()
    recovered = fixture.root / "artifacts"
    recovered.mkdir()
    result = b'{"technical":"PASS"}'
    (recovered / "result.json").write_bytes(result)
    manifest = dict(claim, status="succeeded", technical="PASS", allocation_started_at_utc=started)
    (recovered / "job_manifest.json").write_bytes(policy.canonical(manifest))
    inventory = {"result.json": {"sha256":policy.digest(result), "nbytes":len(result)}}
    (recovered / "artifact_inventory.json").write_bytes(policy.canonical(inventory))
    recovery = {"artifact_dir":str(recovered)}
    baseline_launch.verify_artifacts(local, recovery, claim, started)
    assert (local / "baseline_launcher_verification.json").is_file()
    (recovered / "job_manifest.json").write_bytes(policy.canonical(dict(manifest, session="other")))
    with pytest.raises(RuntimeError, match="provenance"):
        baseline_launch.verify_artifacts(local, recovery, claim, started)
    (recovered / "job_manifest.json").write_bytes(policy.canonical(manifest))
    (recovered / "result.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        baseline_launch.verify_artifacts(local, recovery, claim, started)


def test_finalized_draft_enforces_72_hour_window_without_approval(fixture):
    draft = dict(fixture.draft, not_before="2026-12-10T04:00:00Z", not_after="2026-12-13T04:00:00Z")
    fixture.write_draft(draft)
    assert fixture.plan()["draft"] == draft
    fixture.write_draft(dict(draft, not_after="2026-12-13T04:00:00.000001Z"))
    with pytest.raises(ValueError, match="Invalid Baseline approval window"):
        fixture.plan()


def test_claim_from_different_id_blocks_consumed_session(fixture):
    fixture.approve()
    plan = fixture.plan()
    policy.exclusive_record(fixture.ledger, "prior-other-id", {"session": "different-session"})
    policy.require_unconsumed(plan, fixture.root)
    policy.exclusive_record(fixture.ledger, "another-prior-id", {"session": fixture.session})
    assert not (fixture.ledger / f"{fixture.auth}.json").exists()
    with pytest.raises(FileExistsError, match="Baseline Session was previously consumed"):
        policy.require_unconsumed(plan, fixture.root)


@pytest.mark.parametrize("path", ["../escape.py", ".git/config", "experiments\\shortcut.py"])
def test_bootstrap_checks_entry_safety_before_preparing_source(fixture, monkeypatch, path):
    _, _, _, record = fixture.transport()
    archive = Path(record["remote_source_archive"])
    data = b"isolated test entry"
    entry = zipfile.ZipInfo(path)
    entry.external_attr = (stat.S_IFREG | 0o600) << 16
    with zipfile.ZipFile(archive, "a") as compressed:
        compressed.writestr(entry, data)
    record["archive_entries"][path] = policy.digest(data)
    record["source_archive_sha256"] = policy.digest(archive.read_bytes())
    namespace = _rendered_bootstrap(record)
    calls = []

    class ReachedPrepare(Exception):
        pass

    def prepare():
        calls.append("prepare_source")
        raise ReachedPrepare

    monkeypatch.setitem(namespace, "prepare_source", prepare)
    with pytest.raises(ValueError, match="Unsafe Baseline archive entry"):
        namespace["prepare_baseline"]()
    assert not calls

    # A regular in-scope path with matching bytes reaches prepare_source.
    safe_archive = fixture.root / "safe.zip"
    safe_hashes = {}
    with zipfile.ZipFile(archive) as original, zipfile.ZipFile(safe_archive, "x") as safe:
        for item in original.infolist():
            content = original.read(item)
            if item.filename == path:
                item.filename = "experiments/control.py"
            safe.writestr(item, content)
            safe_hashes[item.filename] = policy.digest(content)
    namespace["PAYLOAD"].update(remote_source_archive=str(safe_archive), archive_entries=safe_hashes,
                                source_archive_sha256=policy.digest(safe_archive.read_bytes()))
    with pytest.raises(ReachedPrepare):
        namespace["prepare_baseline"]()
    assert calls == ["prepare_source"]


def test_remote_allocation_cannot_predate_claim_inside_approved_window(fixture):
    plan, config, output, record = fixture.transport()
    clock = lambda: fixture.fixed
    policy.validate_transport(plan, record, config, output, fixture.root, clock=clock)
    earlier = "2026-12-10T04:59:59Z"
    policy.validate_start(plan, earlier, clock=clock)
    with pytest.raises(ValueError, match="Baseline allocation predates its Launcher Claim"):
        policy.validate_transport(plan, dict(record, allocation_started_at_utc=earlier),
                                  config, output, fixture.root, clock=clock)


def test_bootstrap_passes_remote_clock_to_baseline_job_only(fixture, monkeypatch):
    class CapturedJob(BaseException):
        pass

    def run_bootstrap(job_name):
        config = fixture.root / policy.CONFIG
        payload = dict(job=job_name, job_path="job.py", remote_config_path=str(config),
                       remote_output_root=str(fixture.root / job_name), run_name=policy.RUN,
                       authorization_id=fixture.auth)
        namespace = _rendered_bootstrap(payload)
        calls = []

        class FixedClock:
            @staticmethod
            def now(zone):
                assert zone == timezone.utc
                return fixture.fixed

        def capture(command, log, **kwargs):
            calls.append(command)
            raise CapturedJob

        monkeypatch.setitem(namespace, "datetime", FixedClock)
        monkeypatch.setitem(namespace, "prepare_baseline", lambda: fixture.root)
        monkeypatch.setitem(namespace, "prepare_source", lambda: fixture.root)
        monkeypatch.setitem(namespace, "ensure_dependencies", lambda root: None)
        monkeypatch.setitem(namespace, "run_capturing", capture)
        # Preserve caller process state when simulating the rendered script in-process.
        monkeypatch.chdir(fixture.root)
        monkeypatch.setenv("MINDSCOPEX_ROOT", str(fixture.root))
        with pytest.raises(CapturedJob):
            namespace["main"]()
        return calls[0]

    baseline = run_bootstrap(policy.JOB)
    assert baseline[baseline.index("--bootstrap-observed-at-utc") + 1] == fixture.fixed.isoformat()
    assert "--bootstrap-observed-at-utc" not in run_bootstrap("first_divergence_trace")


@pytest.mark.parametrize(("observed", "seconds"), [
    ("2026-12-10T05:00:03.5Z", 3.5), ("2026-12-10T04:59:58Z", -2), ("invalid", None),
])
def test_bootstrap_clock_diagnostic_survives_artifact_validation(fixture, monkeypatch, observed, seconds):
    from experiments.jobs import growth019_baseline as job
    from unittest.mock import Mock

    plan, config, output, record = fixture.transport()
    ledger = fixture.root / "bootstrap"
    policy.exclusive_record(ledger, fixture.auth, record)
    monkeypatch.setattr(job, "ROOT", fixture.root)
    monkeypatch.setattr(job, "BOOTSTRAP_LEDGER", ledger)
    validate = policy.validate_start
    monkeypatch.setattr(policy, "validate_start", lambda *a, **kw: validate(*a, clock=lambda: fixture.fixed))
    backend = Mock()
    monkeypatch.setattr(job, "BaselineBackend", backend)
    monkeypatch.setattr(job, "run_phases", lambda *a: {"technical": "PASS"})
    run = job.run(config, output, fixture.auth, bootstrap_observed_at=observed)
    backend.assert_called_once_with(plan, started_at=fixture.fixed.isoformat())
    for name in ("execution_manifest.json", "job_manifest.json"):
        diagnostic = json.loads((run / name).read_text())["bootstrap_clock_observation"]
        if seconds is None:
            assert diagnostic == {"status": "unavailable"}
        else:
            assert diagnostic == dict(allocation_started_at_utc=fixture.fixed.isoformat(),
                                      bootstrap_observed_at_utc=observed, difference_seconds=seconds)
    claim = json.loads((fixture.root / policy.RUNTIME_LEDGER / f"{fixture.auth}.json").read_text())
    assert "bootstrap_clock_observation" not in claim
    baseline_launch.verify_artifacts(fixture.root, {"artifact_dir": str(run)},
                                     record["launcher_claim"], fixture.fixed.isoformat())
