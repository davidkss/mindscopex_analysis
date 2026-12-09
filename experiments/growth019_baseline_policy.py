"""Pinned authorization for the separate Growth019 Baseline experiment."""
import hashlib
import json
import re
import tomllib
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from experiments import runtime_smoke

ROOT = Path(__file__).resolve().parents[1]
RUN = "growth019_baseline_l4_2b"
AUTHORIZATION = "growth019-baseline-20261209-l4"
JOB = "growth019_baseline"
CONFIG = Path(f"experiments/configs/{RUN}.toml")
INPUTS = Path("experiments/inputs")
CRITERIA = INPUTS / "growth019_baseline_criteria.json"
DRAFT = INPUTS / "growth019_baseline_authorization_draft.json"
APPROVAL = INPUTS / "growth019_baseline_authorization.json"
REGISTRATION = INPUTS / "growth019_baseline_authorization.sha256"
DRAFT_SHA = "a8153ff19641b37320b11cccbb729034a6cc5a4fee709887b20203047690657f"
SHA = re.compile(r"[0-9a-f]{64}")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pinned_bytes(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"SHA-256 mismatch: {path.name}")
    return data


def source_inventory(root):
    """Hash executable/configuration content separately from final approval and registration."""
    files = [root / "pyproject.toml", root / "uv.lock"]
    for directory in ("experiments", "src", "scripts"):
        files.extend(p for p in (root / directory).rglob("*")
                     if p.is_file() and p.suffix in {".py", ".sh", ".json", ".toml", ".csv"})
    inventory = {}
    for p in sorted(files):
        relative = p.relative_to(root)
        if relative == APPROVAL:
            continue
        if p.is_symlink() or any(d.is_symlink() for d in p.parents if d != root):
            raise ValueError(f"Symlink source file: {relative}")
        inventory[relative.as_posix()] = digest(p.read_bytes())
    return inventory


def inventory_digest(inventory):
    return digest(json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode())


def expected_approval(draft, approval_date, source_sha, *, risk_accepted):
    if (not isinstance(approval_date, str)
            or risk_accepted is not True or not isinstance(source_sha, str) or not SHA.fullmatch(source_sha)):
        raise ValueError("Explicit approval date, source content SHA-256 and risk acceptance required")
    parsed_date = date.fromisoformat(approval_date)
    latest_date = datetime.now(timezone(timedelta(hours=9))).date()
    if parsed_date.isoformat() != approval_date or not date(2026, 12, 9) <= parsed_date <= latest_date:
        raise ValueError("Baseline approval date is outside the permitted KST range or format")
    return dict(draft, approval_date=approval_date, committed_source_content_sha256=source_sha,
                risk_accepted=True, authorization_status="approved", allocation_authorized=True)



def revision_grade(historical_sha, loaded_sha):
    if historical_sha is None:
        return "R0"
    if isinstance(loaded_sha, str) and loaded_sha == historical_sha:
        return "R2"
    return "R1"

def build_plan(config_path=None, *, root=None):
    root = ROOT if root is None else Path(root)
    config_path = root / CONFIG if config_path is None else Path(config_path)
    draft = json.loads(pinned_bytes(root / DRAFT, DRAFT_SHA))
    config = tomllib.loads(pinned_bytes(config_path, draft["config_sha256"]).decode())
    criteria = json.loads(pinned_bytes(root / CRITERIA, draft["criteria_sha256"]))
    if (config["run"] != {"name": RUN, "job": JOB}
            or config["baseline"] != {"authorization": AUTHORIZATION, "criteria": str(CRITERIA)}
            or draft["authorization_id"] != AUTHORIZATION or draft["run_id"] != RUN):
        raise ValueError("Baseline authorization scope mismatch")
    for record in criteria["reference_revision_evidence"].values():
        if revision_grade(record["historical_sha"], record["loaded_sha"]) != record["grade"]:
            raise ValueError("Inconsistent historical revision evidence grade")
    for item in criteria["sources"].values():
        pinned_bytes(root / item["path"], item["sha256"])
    source_sha = inventory_digest(source_inventory(root))
    registration = root / REGISTRATION
    approved = registration.exists() or registration.is_symlink()
    policy, policy_sha = draft, DRAFT_SHA
    if approved:
        if registration.is_symlink() or (root / APPROVAL).is_symlink():
            raise ValueError("Symlink Baseline authorization or registration")
        policy_sha = registration.read_text().strip()
        if not SHA.fullmatch(policy_sha):
            raise ValueError("Invalid Baseline approval registration SHA")
        policy = json.loads(pinned_bytes(root / APPROVAL, policy_sha))
        expected = expected_approval(draft, policy["approval_date"], source_sha,
                                     risk_accepted=policy["risk_accepted"])
        if json.dumps(expected, sort_keys=True) != json.dumps(policy, sort_keys=True):
            raise ValueError("Baseline approved source or policy scope mismatch")

    # Use the existing pinned company WSL policy solely as identity/CLI configuration.
    identity = runtime_smoke._read_pinned_draft(
        runtime_smoke.ATTEMPT6_DRAFT, runtime_smoke.ATTEMPT6_DRAFT_SHA, "Attempt6"
    )["execution_environment"]
    revision = criteria["sources"]["revision_evidence"]
    return dict(baseline=True, run_id=RUN, through="baseline", authorization_id=AUTHORIZATION,
                authorization_status=policy["authorization_status"], allocation_authorized=approved,
                authorization_policy=dict(policy, execution_environment=identity),
                authorization_sha256=policy_sha, criteria_sha256=draft["criteria_sha256"],
                config_sha256=draft["config_sha256"], source_content_sha256=source_sha,
                criteria=criteria, case_inputs=criteria["cases"], execution_ready=approved,
                study_manifest=dict(revisions=criteria["revisions"], model_id=criteria["model_id"],
                                    sae_repo_id=criteria["sae_id"], revision_evidence_path=revision["path"]))


def require_approved(plan, *, root=None):
    if plan.get("authorization_id") != AUTHORIZATION:
        raise ValueError("Baseline requires its own authorization; prior and retired approvals are forbidden")
    if plan.get("authorization_status") != "approved" or plan.get("allocation_authorized") is not True:
        raise ValueError("Baseline approval PENDING")
    expected = build_plan(root=root)
    if expected["allocation_authorized"] is not True or plan != expected:
        raise ValueError("Baseline plan differs from the registered approval and preregistration")


def claim(plan, directory, **context):
    require_approved(plan)
    return runtime_smoke._write_authorization_claim(plan, directory, **context)


def include_and_verify_archive(root, archive, plan):
    """Bind transported bytes to approved content; append only enumerated reference inputs."""
    with zipfile.ZipFile(archive, "a", compression=zipfile.ZIP_DEFLATED) as z:
        entries = z.namelist()
        if len(entries) != len(set(entries)):
            raise ValueError("Duplicate Baseline archive path")
        names = set(entries)
        for item in plan["criteria"]["sources"].values():
            relative = item["path"]
            if relative not in names:
                z.write(root / relative, relative)
            if digest(z.read(relative)) != item["sha256"]:
                raise ValueError(f"Baseline archived reference SHA mismatch: {relative}")
        inventory = source_inventory(root)
        if inventory_digest(inventory) != plan["source_content_sha256"]:
            raise ValueError("Baseline source content changed before archive creation")
        for relative, sha in inventory.items():
            if digest(z.read(relative)) != sha:
                raise ValueError(f"Baseline archived source mismatch: {relative}")
        if plan["allocation_authorized"] and (digest(z.read(str(APPROVAL))) != plan["authorization_sha256"]
                or z.read(str(REGISTRATION)).decode().strip() != plan["authorization_sha256"]):
            raise ValueError("Baseline archived approval mismatch")
        if z.testzip() is not None:
            raise ValueError("Baseline archive CRC mismatch")
