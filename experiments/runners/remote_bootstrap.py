"""Render the self-contained Python bootstrap sent to a Colab VM."""

from __future__ import annotations

import json
from typing import Any

QWEN35_TRANSFORMERS_REVISION = "b70d02fc724d04c916832ca4ead03ff05e8fb1ee"


def render_bootstrap(payload: dict[str, Any]) -> str:
    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    return f'''\
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
import shutil
import subprocess
import sys
import stat
import zipfile
from pathlib import Path, PurePosixPath

PAYLOAD = json.loads(r"""{serialized}""")
QWEN35_TRANSFORMERS_REVISION = "{QWEN35_TRANSFORMERS_REVISION}"


def run(cmd, *, cwd=None):
    print("+ " + " ".join(str(part) for part in cmd), flush=True)
    subprocess.check_call([str(part) for part in cmd], cwd=str(cwd) if cwd else None)


def run_capturing(cmd, log_path, *, env=None):
    """Run a command, teeing stdout+stderr live to our stdout and to log_path."""
    print("+ " + " ".join(str(part) for part in cmd), flush=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [str(part) for part in cmd],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
        )
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            log.write(line)
            log.flush()
        proc.wait()
    return proc.returncode


def prepare_source():
    repo_dir = Path(PAYLOAD["remote_repo_dir"])
    source = PAYLOAD.get("source", "archive")
    if source == "archive":
        archive = Path(PAYLOAD["remote_source_archive"])
        if PAYLOAD.get("validation_authorization") and (repo_dir.exists() or repo_dir.is_symlink()):
            raise FileExistsError("Validation-only refuses existing source; no automatic cleanup")
        if repo_dir.exists():
            shutil.rmtree(repo_dir)
        repo_dir.mkdir(parents=True, exist_ok=True)
        shutil.unpack_archive(str(archive), str(repo_dir))
        return repo_dir

    if source == "git":
        repo_url = PAYLOAD["repo_url"]
        repo_ref = PAYLOAD.get("repo_ref", "main")
        if (repo_dir / ".git").exists():
            run(["git", "-C", repo_dir, "fetch", "--all", "--tags"])
        else:
            if repo_dir.exists():
                shutil.rmtree(repo_dir)
            run(["git", "clone", repo_url, repo_dir])
        run(["git", "-C", repo_dir, "checkout", repo_ref])
        return repo_dir

    raise ValueError(f"Unknown source mode: {{source!r}}")


def prepare_baseline():
    archive = Path(PAYLOAD["remote_source_archive"])
    for key, path in (("source_archive_sha256", archive),
                      ("config_sha256", Path(PAYLOAD["remote_config_path"]))):
        if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
            raise ValueError("Missing or unsafe Baseline upload")
        if hashlib.sha256(path.read_bytes()).hexdigest() != PAYLOAD[key]:
            raise ValueError("Baseline uploaded file SHA mismatch")
    expected = PAYLOAD["archive_entries"]
    with zipfile.ZipFile(archive) as zipped:
        entries = zipped.infolist()
        if len(entries) != len(expected) or set(zipped.namelist()) != set(expected):
            raise ValueError("Unexpected or duplicate Baseline archive entries")
        for entry in entries:
            path = PurePosixPath(entry.filename)
            if (path.is_absolute() or ".." in path.parts or path.as_posix() != entry.filename
                    or chr(92) in entry.filename or ".git" in path.parts
                    or not stat.S_ISREG(entry.external_attr >> 16)
                    or hashlib.sha256(zipped.read(entry)).hexdigest() != expected[entry.filename]):
                raise ValueError("Unsafe Baseline archive entry")
    repo_dir = prepare_source()
    sys.path.insert(0, str(repo_dir))
    from experiments import growth019_baseline_policy as policy
    plan = policy.build_plan(Path(PAYLOAD["remote_config_path"]), PAYLOAD["authorization_id"], root=repo_dir)
    policy.validate_transport(plan, PAYLOAD, Path(PAYLOAD["remote_config_path"]),
                              Path(PAYLOAD["remote_output_root"]), repo_dir)
    policy.exclusive_record(Path("/content/mindscopex_authorizations"), plan["authorization_id"], PAYLOAD)
    return repo_dir


def ensure_dependencies(repo_dir):
    probe = subprocess.run(
        [sys.executable, "-c", "from transformers import AutoModelForMultimodalLM"],
        capture_output=True,
    )
    if probe.returncode != 0:
        run([
            sys.executable,
            "-m",
            "pip",
            "install",
            "-q",
            "transformers @ "
            f"git+https://github.com/huggingface/transformers.git@{{QWEN35_TRANSFORMERS_REVISION}}",
            "torchvision",
            "pillow",
        ])
    run([sys.executable, "-m", "pip", "install", "-q", "-e", "."], cwd=repo_dir)


def main():
    baseline = PAYLOAD.get("job") == "growth019_baseline"
    observed_at = datetime.now(timezone.utc).isoformat() if baseline else None
    if not baseline and PAYLOAD.get("validation_authorization"):
        # Persist outside the unpacked source so a second bootstrap cannot erase this claim.
        ledger = Path("/content/mindscopex_authorizations")
        if ledger.is_symlink():
            raise FileExistsError("Refusing symlink authorization ledger")
        ledger.mkdir(parents=True, exist_ok=True)
        with (ledger / (PAYLOAD["validation_authorization"] + ".json")).open("x") as stream:
            json.dump(PAYLOAD, stream, indent=2)
        for key, filename in (("config_sha256", "remote_config_path"),
                              ("source_archive_sha256", "remote_source_archive")):
            if hashlib.sha256(Path(PAYLOAD[filename]).read_bytes()).hexdigest() != PAYLOAD[key]:
                raise ValueError("Validation-only uploaded file SHA mismatch")
    repo_dir = prepare_baseline() if baseline else prepare_source()
    os.environ["MINDSCOPEX_ROOT"] = str(repo_dir.resolve())
    os.chdir(repo_dir)
    ensure_dependencies(repo_dir)
    job_path = repo_dir / PAYLOAD["job_path"]
    output_root = Path(PAYLOAD["remote_output_root"])
    run_dir = output_root / PAYLOAD["run_name"]
    import tomllib
    with open(PAYLOAD["remote_config_path"], "rb") as stream:
        config = tomllib.load(stream)
    guarded_mode = config.get("behavioral", {{}}).get("output_mode")
    is_letter = (PAYLOAD["job"] == "research_experiments" and
                 guarded_mode in ("binary_choice_letter", "open_ended_crt"))
    is_diagnostic = PAYLOAD["job"] in ("matched_branch_margin", "full_answer_likelihood", "first_divergence_trace", "growth019_baseline")
    letter_token = None
    if is_letter:
        sys.path.insert(0, str(repo_dir))
        from experiments.runners.letter_run_directory import settings, prepare, finish

        _, TOKEN_ENV, _ = settings(guarded_mode)

        # Reject prior archives too, before opening logs or packaging anything.
        for archive in (run_dir.with_suffix(".zip"),
                        Path("/content") / f"{{PAYLOAD['run_name']}}_artifacts.zip"):
            if archive.exists() or archive.is_symlink():
                raise FileExistsError(f"Refusing to overwrite letter archive: {{archive}}")
        letter_token = prepare(run_dir, Path(PAYLOAD["remote_config_path"]), mode=guarded_mode)
    elif is_diagnostic:
        # Diagnostic outputs and logs must never replace a previous run.
        for existing in (run_dir, run_dir.with_suffix(".zip"),
                         Path("/content") / f"{{PAYLOAD['run_name']}}_artifacts.zip"):
            if existing.exists() or existing.is_symlink():
                raise FileExistsError(f"Refusing to overwrite diagnostic artifacts: {{existing}}")
        run_dir.mkdir(parents=True, exist_ok=False)
    else:
        run_dir.mkdir(parents=True, exist_ok=True)
    job_log = run_dir / "job.log"
    command = [sys.executable, job_path, "--config", PAYLOAD["remote_config_path"],
               "--output-root", output_root]
    if baseline:
        command.extend(["--authorization", PAYLOAD["authorization_id"]])
        command.extend(["--bootstrap-observed-at-utc", observed_at])
    if is_letter:
        child_env = dict(os.environ, **{{TOKEN_ENV: letter_token}})
        try:
            returncode = run_capturing(command, job_log, env=child_env)
        except Exception as exc:
            print(f"LETTER_JOB_START_FAILED: {{exc}}", flush=True)
            returncode = 1
        finish(run_dir, letter_token, returncode, mode=guarded_mode)
    elif is_diagnostic:
        try:
            returncode = run_capturing(command, job_log)
        except Exception as exc:
            print(f"DIAGNOSTIC_JOB_START_FAILED: {{exc}}", flush=True)
            returncode = 1
    else:
        returncode = run_capturing(command, job_log)

    # Always archive whatever exists (incl. job.log) so partial artifacts and the
    # captured stdout/stderr survive even when the job crashed or OOM-ed.
    archive_base = output_root / PAYLOAD["run_name"]
    if PAYLOAD["job"] in ("first_divergence_trace", "growth019_baseline"):
        for existing in (archive_base.with_suffix(".zip"),
                         Path("/content") / f"{{PAYLOAD['run_name']}}_artifacts.zip"):
            if existing.exists() or existing.is_symlink():
                raise FileExistsError(f"Refusing existing trace archive: {{existing}}")
    if archive_base.with_suffix(".zip").exists():
        archive_base.with_suffix(".zip").unlink()
    archive_path = Path(shutil.make_archive(str(archive_base), "zip", str(run_dir)))
    fallback_path = Path("/content") / f"{{PAYLOAD['run_name']}}_artifacts.zip"
    shutil.copy2(archive_path, fallback_path)
    print(
        f"REMOTE_ARTIFACT_ZIP={{archive_path}} "
        f"size={{archive_path.stat().st_size}}",
        flush=True,
    )
    print(
        f"REMOTE_ARTIFACT_FALLBACK={{fallback_path}} "
        f"size={{fallback_path.stat().st_size}}",
        flush=True,
    )
    if returncode != 0:
        print(f"JOB_FAILED returncode={{returncode}}", flush=True)
        sys.exit(returncode)


main()
'''
