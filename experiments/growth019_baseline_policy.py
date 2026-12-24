"""Study pins and execution-specific authorization for the Growth019 L4 Baseline."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RUN = "growth019_baseline_l4_2b"
JOB = "growth019_baseline"
CONFIG = Path(f"experiments/configs/{RUN}.toml")
CRITERIA = Path("experiments/inputs/growth019_baseline_criteria.json")
CRITERIA_SHA = "90ee14befdd420be963e90acacac0087a1cb685550b7acd52a437098b11c30ef"
CLI = "cli"
NOTEBOOK = "notebook_manual"
NOTEBOOK_CONFIG = Path(f"experiments/configs/{RUN}_notebook_r3.toml")
NOTEBOOK_CRITERIA = Path("experiments/inputs/growth019_baseline_criteria_notebook_r3.json")
NOTEBOOK_CRITERIA_SHA = "3aa70d7f414f40b1f364450bc3599f5afc66443bb3a395149a4c1493e4e75cd1"
NOTEBOOK_START = "notebook_preallocation_confirmed_at_utc"
AUTHORIZATIONS = Path("experiments/authorizations")
LAUNCHER_LEDGER = Path("results/.authorization_claims")
RUNTIME_LEDGER = Path("results/.runtime_authorization_claims")
LEGACY_ID = "growth019-baseline-20261209-l4"
LEGACY_SESSION = "mindscopex-growth019-baseline-20261209"
FILE_NAMES = ("draft.json", "approval.json", "approval.sha256")
SCHEMA = 2
INVENTORY_SCHEMA = 2
SHA = re.compile(r"[0-9a-f]{64}")
GIT_SHA = re.compile(r"[0-9a-f]{40}")
IDENTIFIER = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?", re.ASCII)
UTC_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)")
IDENTITY_SHA = "7de9a95e434d4d28038873d931ccb5936aab736f0fb9c8a2cc9522731d1f6704"
ENVIRONMENT = dict(gpu="L4", device_name="NVIDIA L4", cuda_capability=[8, 9], native_bf16=True,
                   execution_actor="user_wsl", identity_sha256=IDENTITY_SHA)
LIMITS = dict(max_allocation_attempts=1, automatic_execution_retries=0, allocation_retry_delay=0,
              automatic_session_cleanup=True, exec_timeout_seconds=900)
RISKS = dict(http_401_and_307_308_post_replay=True, duplicate_or_residual_assignments_possible=True,
             actual_cu_and_cost_limit="unenforceable", timeout_is_session_lifetime_limit=False)
DIGEST_FIELDS = ("source_content_sha256", "config_sha256", "criteria_sha256", "reference_sha256")
EXECUTION_FIELDS = ("authorization_id", "execution_instance_id", "run_id", "session",
                    "authorization_sha256", "draft_sha256", *DIGEST_FIELDS)
# Historical authorization data stays in Git. None is an input to this schema or its archive.
HISTORICAL_AUTHORIZATIONS = {f"experiments/inputs/{name}" for name in (
    "growth019_baseline_authorization.json",
    "growth019_baseline_authorization.sha256",
    "growth019_baseline_authorization_draft.json",
    "growth019_validation_only_authorization.json",
    "growth019_validation_only_authorization_20261114.json",
    "growth019_validation_only_authorization_20261114_attempt2.json",
    "growth019_validation_only_authorization_20261114_attempt2_draft.json",
    "growth019_validation_only_authorization_20261116_attempt3.json",
    "growth019_validation_only_authorization_20261116_attempt3_draft.json",
    "growth019_validation_only_authorization_20261121_attempt4.json",
    "growth019_validation_only_authorization_20261121_attempt4_draft.json",
    "growth019_validation_only_authorization_20261208_attempt5_draft.json",
    "growth019_validation_only_authorization_20261208_attempt6.json",
    "growth019_validation_only_authorization_20261208_attempt6_draft.json",
)}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _mode(path):
    try:
        return path.lstat().st_mode
    except FileNotFoundError:
        return None


def safe_parents(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError(f"Symlink in Baseline path: {path.name}")


def file_bytes(path):
    path = Path(path)
    safe_parents(path)
    mode = _mode(path)
    if mode is None or not stat.S_ISREG(mode):
        raise ValueError(f"Missing or unsafe Baseline file: {path.name}")
    return path.read_bytes()


def pinned_bytes(path, expected):
    data = file_bytes(path)
    if digest(data) != expected:
        raise ValueError(f"SHA-256 mismatch: {path.name}")
    return data


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def strict_json(data):
    def invalid_number(value):
        raise ValueError(f"Invalid JSON number: {value}")

    result = json.loads(data, object_pairs_hook=_unique_object, parse_constant=invalid_number)
    canonical(result)  # Also rejects arithmetic overflow during JSON float decoding.
    if type(result) is not dict:
        raise ValueError("Expected a JSON object")
    return result


def identifier(value):
    if type(value) is not str or not IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid Baseline authorization or session identifier")
    return value


def execution_mode(draft):
    if "mode" not in draft:
        return CLI
    if draft["mode"] != NOTEBOOK:
        raise ValueError("Unknown Baseline execution mode")
    return NOTEBOOK


def authorization_catalog(root):
    """Validate every exclusion, including unselected directories, before hashing source."""
    directory = root / AUTHORIZATIONS
    safe_parents(directory)
    if _mode(directory) is None:
        return {}
    if not directory.is_dir():
        raise ValueError("Invalid authorization root")
    catalog = {}
    sessions = {LEGACY_SESSION}
    for entry in sorted(directory.iterdir()):
        auth_id = identifier(entry.name)
        if auth_id == LEGACY_ID or not stat.S_ISDIR(entry.lstat().st_mode):
            raise ValueError("Retired ID or unsafe authorization directory")
        files = {p.name: file_bytes(p) for p in entry.iterdir() if p.name in FILE_NAMES}
        if set(p.name for p in entry.iterdir()) != set(files) or set(files) not in (
            {"draft.json"}, set(FILE_NAMES),
        ):
            raise ValueError("Unexpected authorization files or incomplete approval")
        draft = strict_json(files["draft.json"])
        execution_mode(draft)
        session = identifier(draft.get("session"))
        if (type(draft.get("schema")) is not int or draft["schema"] != SCHEMA
                or draft.get("authorization_id") != auth_id or draft.get("execution_instance_id") != auth_id
                or session in sessions):
            raise ValueError("Legacy schema, authorization ID mismatch, or duplicate Session")
        if "approval.json" in files:
            approval = strict_json(files["approval.json"])
            expected = expected_approval(draft, digest(files["draft.json"]), approval.get("approved_at"),
                                         risk_accepted=approval.get("risk_accepted"))
            if (canonical(approval) != canonical(expected)
                    or files["approval.sha256"] != (digest(files["approval.json"]) + "\n").encode()):
                raise ValueError("Baseline approval SHA-256 mismatch or invalid scope/draft binding")
        sessions.add(session)
        catalog[auth_id] = files
    return catalog


def _source_files(root, directory):
    for path in sorted(directory.iterdir()):
        mode = path.lstat().st_mode
        relative = path.relative_to(root)
        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
            raise ValueError(f"Unsafe source file or directory: {relative}")
        if relative == AUTHORIZATIONS or path.name == "__pycache__" or relative.as_posix() in HISTORICAL_AUTHORIZATIONS:
            continue
        if stat.S_ISDIR(mode):
            yield from _source_files(root, path)
        else:
            if path.suffix in (".pyc", ".pyo"):
                raise ValueError("Unexpected importable bytecode outside a cache directory")
            yield path


def source_inventory(root):
    root = Path(root)
    authorization_catalog(root)
    files = [root / "pyproject.toml", root / "uv.lock"]
    for name in ("experiments", "src", "scripts", "tests"):
        directory = root / name
        safe_parents(directory)
        if directory.exists():
            files.extend(_source_files(root, directory))
    return {p.relative_to(root).as_posix(): digest(file_bytes(p)) for p in files}


def inventory_digest(inventory):
    return digest(canonical(inventory))


def revision_grade(historical_sha, loaded_sha):
    if historical_sha is None:
        return "R0"
    return "R2" if loaded_sha == historical_sha else "R1"


def load_criteria(root=None, *, mode=CLI):
    root = ROOT if root is None else Path(root)
    path, fingerprint = {
        CLI: (CRITERIA, CRITERIA_SHA),
        NOTEBOOK: (NOTEBOOK_CRITERIA, NOTEBOOK_CRITERIA_SHA),
    }[mode]
    criteria = strict_json(pinned_bytes(root / path, fingerprint))
    for record in criteria["reference_revision_evidence"].values():
        if revision_grade(record["historical_sha"], record["loaded_sha"]) != record["grade"]:
            raise ValueError("Inconsistent historical revision evidence grade")
    for relative, fingerprint in references(criteria).items():
        pinned_bytes(root / relative, fingerprint)
    return criteria


def references(criteria):
    return {item["path"]: item["sha256"] for item in criteria["sources"].values()}


def study_draft(root, authorization_id, session, *, mode=CLI):
    identifier(authorization_id)
    identifier(session)
    if authorization_id == LEGACY_ID or session == LEGACY_SESSION:
        raise ValueError("Retired Baseline authorization")
    criteria = load_criteria(root, mode=mode)
    notebook = mode == NOTEBOOK
    config = file_bytes(root / (NOTEBOOK_CONFIG if notebook else CONFIG))
    criteria_path = NOTEBOOK_CRITERIA if notebook else CRITERIA
    expected_config = {"run": {"name": RUN, "job": JOB}, "colab": {"gpu": "L4"},
                       "remote": {"source": "archive"}, "baseline": {"criteria": criteria_path.as_posix()}}
    if tomllib.loads(config.decode()) != expected_config:
        raise ValueError("Baseline research config scope mismatch")
    scope = {key: criteria[key] for key in ("revisions", "layer", "zero_hook", "phases", "generation")}
    scope["cases"] = list(criteria["cases"])
    mode_fields = {"mode": NOTEBOOK} if notebook else {}
    environment, limits, risks = dict(ENVIRONMENT), dict(LIMITS), dict(RISKS)
    if notebook:
        environment.update(allocation_actor="same_user_notebook", cleanup_actor="same_user_notebook")
        limits.update(automatic_session_cleanup=False, require_server_empty_after_manual_cleanup=True,
                      exec_timeout_scope="notebook_bootstrap_process_budget")
        risks.update(http_401_and_307_308_post_replay="unknown",
                     cross_runtime_replay_prevented=False, server_allocation_time_verified=False)
    return dict(schema=SCHEMA, inventory_schema=INVENTORY_SCHEMA, authorization_id=authorization_id,
                execution_instance_id=authorization_id, job=JOB, run_id=RUN, session=session,
                not_before=None, not_after=None, authorization_status="pending",
                allocation_authorized=False, execution_ready=False,
                source_content_sha256=inventory_digest(source_inventory(root)),
                config_sha256=digest(config), criteria_sha256=NOTEBOOK_CRITERIA_SHA if notebook else CRITERIA_SHA,
                reference_sha256=inventory_digest(references(criteria)), environment=environment,
                scope=scope, calls=criteria["counts"], limits=limits, risks=risks, **mode_fields)


def utc_time(value):
    if type(value) is not str or not UTC_TIME.fullmatch(value):
        raise ValueError("Baseline timestamps must be timezone-aware UTC")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _window(draft):
    before, after = draft["not_before"], draft["not_after"]
    if before is None and after is None:
        return None
    first, last = utc_time(before), utc_time(after)
    if not timedelta(0) < last - first <= timedelta(hours=72):
        raise ValueError("Invalid Baseline approval window")
    return first, last


def expected_approval(draft, draft_sha256, approved_at, *, risk_accepted):
    window = _window(draft)
    if not window or risk_accepted is not True or not SHA.fullmatch(draft_sha256):
        raise ValueError("Finalized draft and explicit risk acceptance required")
    approved = utc_time(approved_at)
    if not window[0] <= approved < window[1]:
        raise ValueError("Approval timestamp outside the validity window")
    mode_fields = {"mode": NOTEBOOK} if execution_mode(draft) == NOTEBOOK else {}
    return dict(schema=SCHEMA, draft_sha256=draft_sha256, approved_at=approved_at,
                authorization_status="approved", risk_accepted=True, execution_actor="user_wsl",
                environment_sha256=digest(canonical(draft["environment"])),
                **{key: draft[key] for key in (*DIGEST_FIELDS, "authorization_id", "session",
                                               "scope", "calls", "limits")}, **mode_fields)


def validate_start(plan, started_at=None, *, clock=None):
    now = datetime.now(timezone.utc) if clock is None else clock()
    if now.tzinfo is None or now.utcoffset() != timedelta(0):
        raise ValueError("Execution clock must be timezone-aware UTC")
    if not plan["allocation_authorized"]:
        raise ValueError("Baseline approval PENDING")
    first, last = _window(plan["draft"])
    approved = utc_time(plan["approved_at"])
    instant = now if started_at is None else utc_time(started_at)
    if not first <= approved <= instant < last or instant > now:
        raise ValueError("Baseline approval not yet valid, expired or future-dated")
    return instant.isoformat()


def build_plan(config_path=None, authorization_id=None, *, root=None, mode=None):
    root = ROOT if root is None else Path(root)
    if authorization_id is None:
        raise ValueError("Baseline requires an explicit --authorization ID")
    authorization_id = identifier(authorization_id)
    if authorization_id == LEGACY_ID:
        raise ValueError("Retired Baseline authorization")
    try:
        files = authorization_catalog(root)[authorization_id]
    except KeyError as error:
        raise ValueError("Unknown Baseline authorization") from error
    draft_data = files["draft.json"]
    draft = strict_json(draft_data)
    actual_mode = execution_mode(draft)
    if mode is not None and mode != actual_mode:
        raise ValueError("Baseline approval and requested execution mode differ")
    expected = study_draft(root, authorization_id, draft["session"], mode=actual_mode)
    expected.update(not_before=draft.get("not_before"), not_after=draft.get("not_after"))
    if canonical(draft) != canonical(expected):
        raise ValueError("Baseline draft scope or research digest mismatch")
    _window(draft)
    if config_path is not None:
        pinned_bytes(Path(config_path), draft["config_sha256"])
    approved = "approval.json" in files
    draft_sha = digest(draft_data)
    authorization_sha, approved_at = None, None
    if approved:
        approval = strict_json(files["approval.json"])
        authorization_sha = digest(files["approval.json"])
        if files["approval.sha256"] != (authorization_sha + "\n").encode():
            raise ValueError("Baseline approval SHA mismatch")
        approved_at = approval.get("approved_at")
        if canonical(approval) != canonical(expected_approval(
            draft, draft_sha, approved_at, risk_accepted=approval.get("risk_accepted"),
        )):
            raise ValueError("Baseline approval scope or draft binding mismatch")
    criteria = load_criteria(root, mode=actual_mode)
    revision = criteria["sources"]["revision_evidence"]
    return dict(baseline=True, through="baseline", draft=draft, approved_at=approved_at,
                authorization_sha256=authorization_sha, draft_sha256=draft_sha,
                allocation_authorized=approved, execution_ready=approved,
                authorization_status="approved" if approved else "pending",
                authorization_policy={**draft["environment"], **draft["limits"], "session": draft["session"]},
                criteria=criteria, case_inputs=criteria["cases"],
                study_manifest=dict(revisions=criteria["revisions"], model_id=criteria["model_id"],
                                    sae_repo_id=criteria["sae_id"], revision_evidence_path=revision["path"]),
                **{key: draft[key] for key in EXECUTION_FIELDS if key in draft})


def require_approved(plan, *, root=None, started_at=None, clock=None):
    validate_start(plan, started_at, clock=clock)
    current = build_plan(authorization_id=plan["authorization_id"], root=root)
    if plan != current:
        raise ValueError("Baseline plan differs from the registered authorization")


def selected_paths(plan):
    folder = AUTHORIZATIONS / plan["authorization_id"]
    files = FILE_NAMES if plan["allocation_authorized"] else FILE_NAMES[:1]
    return [folder / name for name in files]


def authorization_hashes(plan):
    keys = {"draft.json": plan["draft_sha256"]}
    if plan["allocation_authorized"]:
        keys.update({"approval.json": plan["authorization_sha256"],
                     "approval.sha256": digest((plan["authorization_sha256"] + "\n").encode())})
    return {p.as_posix(): keys[p.name] for p in selected_paths(plan)}


def archive_hashes(root, plan):
    inventory = source_inventory(root)
    if inventory_digest(inventory) != plan["source_content_sha256"]:
        raise ValueError("Baseline research source changed")
    return inventory | references(plan["criteria"]) | authorization_hashes(plan)


def verify_archive(archive, hashes):
    with zipfile.ZipFile(archive) as zipped:
        entries = zipped.infolist()
        if len(entries) != len(hashes) or {p.filename for p in entries} != set(hashes):
            raise ValueError("Unexpected, duplicate or unsafe Baseline archive entries")
        for entry in entries:
            if not stat.S_ISREG(entry.external_attr >> 16) or digest(zipped.read(entry)) != hashes[entry.filename]:
                raise ValueError(f"Baseline archived bytes or entry type mismatch: {entry.filename}")
        if zipped.testzip() is not None:
            raise ValueError("Baseline archive CRC mismatch")


def make_archive(root, archive, plan):
    hashes = archive_hashes(root, plan)
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
        for relative, fingerprint in sorted(hashes.items()):
            entry = zipfile.ZipInfo(relative)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o600) << 16
            zipped.writestr(entry, pinned_bytes(root / relative, fingerprint), compress_type=zipfile.ZIP_DEFLATED)
    verify_archive(archive, hashes)
    return digest(file_bytes(archive))


def require_unconsumed(plan, root):
    for relative in (LAUNCHER_LEDGER, RUNTIME_LEDGER):
        path = root / relative / f"{plan['authorization_id']}.json"
        safe_parents(path)
        if _mode(path) is not None:
            raise FileExistsError("Baseline authorization already consumed")
        if relative == LAUNCHER_LEDGER and path.parent.exists():
            for previous in path.parent.glob("*.json"):
                if strict_json(file_bytes(previous)).get("session") == plan["session"]:
                    raise FileExistsError("Baseline Session was previously consumed")


def claim_record(plan, archive_sha, git_commit, started_at):
    if not SHA.fullmatch(archive_sha) or not GIT_SHA.fullmatch(git_commit):
        raise ValueError("Invalid Baseline archive or commit binding")
    mode_fields = {"mode": NOTEBOOK} if execution_mode(plan["draft"]) == NOTEBOOK else {}
    return dict(source_archive_sha256=archive_sha, git_commit=git_commit, consumed_at_utc=started_at,
                **{key: plan[key] for key in EXECUTION_FIELDS}, **mode_fields)


def exclusive_record(directory, authorization_id, record):
    path = directory / f"{identifier(authorization_id)}.json"
    safe_parents(path)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(canonical(record) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    return path


@contextmanager
def execution_lock(root):
    lock = root / "results/.baseline_execution.lock"
    safe_parents(lock)
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Unsafe Baseline execution lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another Baseline execution owns the host lock") from error
        yield
    finally:
        os.close(fd)


def validate_transport(plan, record, config, output_root, root, *, clock=None):
    mode = execution_mode(plan["draft"])
    if execution_mode(record) != mode:
        raise ValueError("Bootstrap and approval execution mode differ")
    start_field = NOTEBOOK_START if mode == NOTEBOOK else "allocation_started_at_utc"
    if mode == NOTEBOOK:
        if "allocation_started_at_utc" in record:
            raise ValueError("Notebook records cannot attest a server allocation time")
        envelope = {key: value for key, value in record.items() if key != "handoff_sha256"}
        if record.get("handoff_sha256") != digest(canonical(envelope)):
            raise ValueError("Notebook handoff digest mismatch")
        validate_start(plan, clock=clock)
    elif NOTEBOOK_START in record:
        raise ValueError("CLI records cannot use a Notebook handoff time")
    started_at = record[start_field]
    launcher_claim = record["launcher_claim"]
    consumed = launcher_claim["consumed_at_utc"]
    validate_start(plan, consumed, clock=clock)
    validate_start(plan, started_at, clock=clock)
    if utc_time(consumed) > utc_time(started_at):
        raise ValueError("Baseline allocation predates its Launcher Claim")
    archive_sha = record["source_archive_sha256"]
    expected_claim = claim_record(plan, archive_sha, record["repo_ref"], consumed)
    expected = dict(validation_authorization=plan["authorization_id"], source="archive", job=JOB,
                    run_name=RUN, job_path="experiments/jobs/growth019_baseline.py",
                    remote_repo_dir=str(root.resolve()), remote_config_path=str(config.resolve()),
                    remote_output_root=str(output_root.resolve()),
                    **{key: plan[key] for key in EXECUTION_FIELDS})
    if launcher_claim != expected_claim or any(record.get(k) != v for k, v in expected.items()):
        raise ValueError("Baseline Bootstrap claim scope mismatch")
    archive = Path(record["remote_source_archive"])
    pinned_bytes(archive, archive_sha)
    pinned_bytes(config, plan["config_sha256"])
    hashes = archive_hashes(root, plan)
    if mode == CLI and record["archive_entries"] != hashes:
        raise ValueError("Baseline Bootstrap archive inventory mismatch")
    verify_archive(archive, hashes)
    return dict(launcher_claim, **{start_field: started_at})
