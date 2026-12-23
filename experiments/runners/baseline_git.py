"""Local trust gate for the approved Baseline archive."""

import os
import hashlib
from pathlib import Path
import subprocess

from experiments import growth019_baseline_policy as policy

TRUSTED_ORIGIN = "https://github.com/davidkss/mindscopex_analysis.git"
REMOTE_MAIN = "refs/remotes/origin/main"


def git(root, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "filter.nbstripout.clean=cat",
         "-c", "filter.nbstripout.smudge=cat", "-c", "filter.nbstripout.required=false", *args],
        cwd=root, env=env, capture_output=True, timeout=60, check=True,
    )
    return result.stdout


def _sha(output):
    value = output.decode("ascii").strip()
    if not policy.GIT_SHA.fullmatch(value):
        raise ValueError("Invalid Git commit output")
    return value


def check_repository(root, *, trusted_origin=TRUSTED_ORIGIN):
    if Path(git(root, "rev-parse", "--show-toplevel").decode().strip()) != root.resolve():
        raise ValueError("Baseline requires the designated Git checkout")
    configured = git(root, "config", "--get-all", "remote.origin.url").decode().splitlines()
    effective = git(root, "remote", "get-url", "--all", "origin").decode().splitlines()
    if configured != [trusted_origin] or effective != [trusted_origin]:
        raise ValueError("Untrusted Baseline Git remote")
    if git(root, "symbolic-ref", "HEAD").strip() != b"refs/heads/main":
        raise ValueError("Baseline requires branch main")


def tree_entries(root, commit):
    if not policy.GIT_SHA.fullmatch(commit):
        raise ValueError("Invalid Git tree commit")
    entries = {}
    for line in git(root, "ls-tree", "-rz", commit).split(b"\0"):
        if not line:
            continue
        metadata, name = line.split(b"\t", 1)
        mode, kind, object_id = metadata.split()
        entries[name.decode("utf-8")] = (mode.decode("ascii"), kind.decode("ascii"), _sha(object_id))
    return entries


def file_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def verify_blobs(root, head, hashes):
    entries = tree_entries(root, head)
    for name, fingerprint in hashes.items():
        data = policy.pinned_bytes(root / name, fingerprint)
        expected = entries.get(name)
        if expected not in (("100644", "blob", file_blob(data)), ("100755", "blob", file_blob(data))):
            raise ValueError(f"Approved Baseline file differs from HEAD Git Blob: {name}")


def trust_gate(root, plan, *, trusted_origin=TRUSTED_ORIGIN):
    """Always fetch before comparing HEAD. Local URLs are used only by isolated tests."""
    check_repository(root, trusted_origin=trusted_origin)
    git(root, "fetch", "--no-tags", "--no-recurse-submodules", "origin",
        f"+refs/heads/main:{REMOTE_MAIN}")
    head = _sha(git(root, "rev-parse", "HEAD"))
    origin = _sha(git(root, "rev-parse", REMOTE_MAIN))
    fetched = _sha(git(root, "rev-parse", "FETCH_HEAD"))
    if head != origin or origin != fetched:
        raise ValueError("Baseline HEAD differs from freshly fetched origin/main")
    if git(root, "status", "--porcelain=v1", "--untracked-files=all", "-z"):
        raise ValueError("Baseline Git working tree or index is dirty")
    verify_blobs(root, head, policy.archive_hashes(root, plan))
    if _sha(git(root, "rev-parse", "HEAD")) != head:
        raise ValueError("Baseline HEAD changed during verification")
    return head
