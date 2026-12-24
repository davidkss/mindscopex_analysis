"""Verify an isolated change to a Baseline execution authorization on CPU."""

import argparse
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments import growth019_baseline_policy as policy
from experiments.runners import baseline_git, baseline_notebook

ANCHOR_NAME = "mindscopex-baseline-audit.json"
STAGES = ("pending", "finalized", "registered", "pre-execution")
DOCS = {
    "research/guides/growth019_baseline_l4.md",
    "research/guides/growth019_baseline_authorization_v2.md",
}
ANCHOR_FIELDS = {"schema", "commit", "authorization_id", "draft_sha256", *policy.DIGEST_FIELDS}


def _blob(root, commit, name):
    return baseline_git.git(root, "show", f"{commit}:{name}")


def _audit_anchor(root, trusted_origin):
    baseline_git.check_repository(root, trusted_origin=trusted_origin)
    git_dir = Path(baseline_git.git(root, "rev-parse", "--absolute-git-dir").decode().strip())
    path = git_dir / ANCHOR_NAME
    data = policy.file_bytes(path)
    meta = path.stat()
    if meta.st_uid != os.getuid() or stat.S_IMODE(meta.st_mode) != 0o600:
        raise ValueError("Audit anchor must belong to the local reviewer/operator with mode 0600")
    anchor = policy.strict_json(data)
    if (set(anchor) != ANCHOR_FIELDS or type(anchor["schema"]) is not int or anchor["schema"] != policy.SCHEMA
            or not policy.GIT_SHA.fullmatch(anchor["commit"])):
        raise ValueError("Invalid locally installed audit anchor")
    commit = anchor["commit"]
    baseline_git.git(root, "merge-base", "--is-ancestor", commit, "refs/remotes/origin/main")
    baseline_git.git(root, "merge-base", "--is-ancestor", commit, "HEAD")
    path = policy.AUTHORIZATIONS / policy.identifier(anchor["authorization_id"]) / "draft.json"
    raw = _blob(root, commit, path.as_posix())
    draft = policy.strict_json(raw)
    if (policy.digest(raw) != anchor["draft_sha256"]
            or any(draft[k] != anchor[k] for k in policy.DIGEST_FIELDS)
            or draft["authorization_status"] != "pending"):
        raise ValueError("Audit anchor does not bind the committed audited Draft")
    return commit, draft


def _validate_changes(root, commit, plan):
    selected = {path.as_posix() for path in policy.selected_paths(plan)}
    protected = policy.source_inventory(root) | policy.references(plan["criteria"])
    initial = baseline_git.tree_entries(root, commit)
    added = baseline_git.git(root, "ls-files", "--others", "--exclude-standard", "-z")
    changed = baseline_git.git(root, "diff", "--no-renames", "--name-only", "-z", commit, "--")
    staged = baseline_git.git(root, "diff", "--cached", "--no-renames", "--name-only", "-z", commit, "--")
    for entry in set((added + changed + staged).decode().split("\0")) - {""}:
        journal = re.fullmatch(r"research/journal/[0-9]{4}-[0-9]{2}-[0-9]{2}\.md", entry)
        if entry in selected:
            continue
        if entry in protected or (entry not in DOCS and not journal):
            raise ValueError(f"Change outside reapproval scope: {entry}")
        data = policy.file_bytes(root / entry)
        if journal and entry in initial and not data.startswith(_blob(root, commit, entry)):
            raise ValueError("Journal changes must be append-only")
    prefix = policy.AUTHORIZATIONS.as_posix() + "/"
    folder = prefix + plan["authorization_id"] + "/"
    audited = {p: v for p, v in initial.items() if p.startswith(prefix)}
    # Preserve approvals introduced after the initial audit as well as audited ones.
    for rev in ("HEAD", "refs/remotes/origin/main"):
        ref = baseline_git.git(root, "rev-parse", rev).decode().strip()
        entries = baseline_git.tree_entries(root, ref)
        if folder + "approval.json" in entries or folder + "approval.sha256" in entries:
            for path in (folder + name for name in policy.FILE_NAMES):
                current = policy.file_bytes(root / path)
                if path not in entries or baseline_git.file_blob(current) != entries[path][2]:
                    raise ValueError("A registered authorization cannot be rewritten or removed")
        for path, value in entries.items():
            if path.startswith(prefix) and not path.startswith(folder):
                if path in audited and audited[path] != value:
                    raise ValueError("Existing approval differs between trusted Git snapshots")
                audited[path] = value
    if any(p.startswith(folder) and p != folder + "draft.json" for p in audited):
        raise ValueError("Authorization ID was already approved at the audit anchor")
    for path, (mode, kind, blob) in audited.items():
        if path == folder + "draft.json":
            old = policy.strict_json(_blob(root, commit, path))
            new = plan["draft"]
            fields = set(old) | set(new)
            if any(old.get(k) != new.get(k) for k in fields - {"not_before", "not_after"}):
                raise ValueError("Only audited Draft validity fields may change")
            if policy._window(old) is not None and old != new:
                raise ValueError("A finalized audited Draft cannot be changed")
        elif mode not in ("100644", "100755") or kind != "blob" or baseline_git.file_blob(policy.file_bytes(root / path)) != blob:
            raise ValueError(f"Existing approval changed or removed: {path}")


def verify_reapproval(root, authorization_id, stage, *, trusted_origin=baseline_git.TRUSTED_ORIGIN, clock=None):
    if stage not in STAGES:
        raise ValueError("Unknown reapproval verification stage")
    plan = policy.build_plan(authorization_id=authorization_id, root=root)
    baseline_notebook.require_no_reservation(root)
    if stage == "pre-execution":
        baseline_git.trust_gate(root, plan, trusted_origin=trusted_origin)
    commit, audited = _audit_anchor(root, trusted_origin)
    equivalent = (*policy.DIGEST_FIELDS, "scope", "calls", "environment", "limits", "risks")
    if (policy.execution_mode(plan["draft"]) != policy.execution_mode(audited)
            or any(policy.canonical(plan["draft"][key]) != policy.canonical(audited[key]) for key in equivalent)):
        raise ValueError("Candidate differs from the independently audited research baseline")
    policy.require_unconsumed(plan, root)
    _validate_changes(root, commit, plan)
    window = policy._window(plan["draft"])
    if stage in ("registered", "pre-execution"):
        policy.require_approved(plan, root=root, clock=clock)
    elif plan["allocation_authorized"] or (stage == "pending") != (window is None):
        raise ValueError("Approval files or validity do not match requested verification stage")
    return dict(audited_commit=commit, authorization_id=authorization_id, stage=stage,
                draft_sha256=plan["draft_sha256"], research_source_sha256=plan["source_content_sha256"],
                gpu_execution_granted_by_tool=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True)
    parser.add_argument("--stage", choices=STAGES, required=True)
    args = parser.parse_args(argv)
    try:
        result = verify_reapproval(ROOT, args.authorization, args.stage)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Baseline reapproval verification failed: {error}\n")
    print(policy.canonical(result).decode())


if __name__ == "__main__":
    main()
