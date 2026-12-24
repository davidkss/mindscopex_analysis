"""Launch configured experiments on Google Colab through google-colab-cli."""
# ruff: noqa: E402

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.runners.collect_artifacts import make_source_archive, unpack_archive  # noqa: E402
from experiments.runners.config import job_name, load_toml, run_name, table  # noqa: E402
from experiments.runners.remote_bootstrap import render_bootstrap  # noqa: E402

JOB_PATHS = {
    "first_divergence_trace": "experiments/jobs/first_divergence_trace.py",
    "growth019_baseline": "experiments/jobs/growth019_baseline.py",
    "crt_text_responses": "experiments/jobs/crt_text_responses.py",
    "cross_layer_siblings": "experiments/jobs/cross_layer_siblings.py",
    "feature_diagnostics": "experiments/jobs/feature_diagnostics.py",
    "feature_falsification": "experiments/jobs/feature_falsification.py",
    "feature_modules": "experiments/jobs/feature_modules.py",
    "full_answer_likelihood": "experiments/jobs/full_answer_likelihood.py",
    "matched_branch_margin": "experiments/jobs/matched_branch_margin.py",
    "multisite_ablation": "experiments/jobs/multisite_ablation.py",
    "reasoning_trajectory": "experiments/jobs/reasoning_trajectory.py",
    "research_experiments": "experiments/jobs/research_experiments.py",
}
HARDWARE_RE = re.compile(r"\bHardware:\s*([^|]+)", re.IGNORECASE)


def repo_root() -> Path:
    result = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True)
    return Path(result.strip()).resolve()


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def run_cmd(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    check: bool = True,
    capture_output: bool = False,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess:
    print("+ " + " ".join(cmd), flush=True)
    options = {} if env is None else {"env": env}
    if capture_output:
        result = subprocess.run(cmd, cwd=cwd, check=check, text=True, **options,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if result.stdout:
            print(result.stdout, flush=True)
        return result
    return subprocess.run(cmd, cwd=cwd, check=check, text=True, **options)


def run_cmd_retry(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    attempts: int = 6,
    delay: float = 5.0,
) -> subprocess.CompletedProcess:
    """Run a flaky file-transfer command, retrying on non-zero exit.

    ``colab upload``/``download`` intermittently report a just-created remote
    file as "not found" right after ``colab exec`` finishes; a short retry loop
    lets the remote filesystem settle and makes the transfer reliable.
    """

    result: subprocess.CompletedProcess | None = None
    for attempt in range(1, attempts + 1):
        print(f"+ {' '.join(cmd)}  (attempt {attempt}/{attempts})", flush=True)
        result = subprocess.run(cmd, cwd=cwd, check=False, text=True)
        if result.returncode == 0:
            return result
        if attempt < attempts:
            print(
                f"  command failed (exit {result.returncode}); retrying in {delay:.0f}s",
                flush=True,
            )
            time.sleep(delay)
    raise subprocess.CalledProcessError(result.returncode if result else 1, cmd)


def check_colab_cli() -> None:
    if shutil.which("colab") is None:
        raise SystemExit(
            "Could not find `colab`. Install it in WSL with "
            "`uv tool install google-colab-cli` or `pipx install google-colab-cli`."
        )


def git_value(args: list[str], root: Path) -> str:
    try:
        return subprocess.check_output(
            [
                "git",
                "-c",
                "filter.nbstripout.clean=cat",
                "-c",
                "filter.nbstripout.smudge=cat",
                "-c",
                "filter.nbstripout.required=false",
                *args,
            ],
            cwd=root,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def resolve_configs(path: Path) -> list[Path]:
    config = load_toml(path)
    suite = config.get("suite")
    if not isinstance(suite, dict):
        return [path]
    raw_configs = suite.get("configs")
    if not isinstance(raw_configs, list) or not all(isinstance(item, str) for item in raw_configs):
        raise ValueError("[suite].configs must be a list of config paths")
    base = path.parent
    return [
        (base / item).resolve() if not Path(item).is_absolute() else Path(item)
        for item in raw_configs
    ]


def session_hardware(status_output: str) -> str | None:
    match = HARDWARE_RE.search(status_output)
    return match.group(1).strip().upper() if match else None


def requested_hardware(gpu: str | None, tpu: str | None) -> str:
    return (gpu or tpu or "CPU").upper()


def ensure_session(
    session: str,
    gpu: str | None,
    tpu: str | None,
    *,
    allocation_attempts: int,
    allocation_retry_delay: float,
) -> None:
    cmd = ["colab", "status", "-s", session]
    print("+ " + " ".join(cmd), flush=True)
    status = subprocess.run(
        cmd,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if status.stdout:
        print(status.stdout, end="" if status.stdout.endswith("\n") else "\n", flush=True)
    if status.returncode == 0 and "not found" not in status.stdout.lower():
        actual = session_hardware(status.stdout)
        requested = requested_hardware(gpu, tpu)
        if actual == requested:
            return
        print(
            f"[launch] session {session!r} has {actual or 'unknown hardware'}, "
            f"but this run requires {requested}; replacing the session.",
            flush=True,
        )
        run_cmd(["colab", "stop", "-s", session])

    cmd = ["colab", "new", "-s", session]
    if gpu:
        cmd.extend(["--gpu", gpu])
    if tpu:
        cmd.extend(["--tpu", tpu])
    result: subprocess.CompletedProcess | None = None
    for attempt in range(1, allocation_attempts + 1):
        print(
            f"+ {' '.join(cmd)}  (allocation attempt {attempt}/{allocation_attempts})",
            flush=True,
        )
        result = subprocess.run(cmd, check=False, text=True)
        if result.returncode == 0:
            return
        if attempt < allocation_attempts:
            print(
                f"[launch] accelerator allocation failed (exit {result.returncode}); "
                f"retrying in {allocation_retry_delay:.0f}s",
                flush=True,
            )
            time.sleep(allocation_retry_delay)
    raise subprocess.CalledProcessError(result.returncode if result else 1, cmd)


def validation_session_absent(output, session):
    """Accept only explicit absence, optionally accompanied by the CLI upgrade banner."""
    lines = '\n'.join(line.strip() for line in (output or '').splitlines() if line.strip())
    legacy = r'(?i:(?:Error:\s*)?Session not found[.!]?)'
    named = rf"\[colab\] Session '{re.escape(session)}' not found\."
    # Colab CLI 0.7.4 auto_update.announce_upgrade; do not discard arbitrary notices/errors.
    version = r'\d+\.\d+\.\d+'
    upgrade = (
        rf'\[colab\] A new version of Colab CLI is available: {version} '
        rf'\(current: {version}\)\n'
        r"(?:\[colab\] You can run 'colab update --install' to upgrade in place\.\n)?"
        r"\[colab\] Run '(?:colab update|(?:uv tool install -U|pip install --upgrade) "
        r"google-colab-cli)' "
        r'to update\.'
        r'(?:\n\[colab\] To silence this check, set "enable_update_check": false in '
        r'~/.config/colab-cli/settings\.json)?'
    )
    return re.fullmatch(rf'(?:{upgrade}\n)?(?:{legacy}|{named})(?:\n{upgrade})?', lines) is not None


def ensure_validation_session_once(session, gpu, *, on_allocation_attempt=None, report_dir=None):
    """One new attempt for the policy GPU; never reuse or replace a session."""
    status=subprocess.run(["colab","status","-s",session],check=False,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if status.stdout:print(status.stdout,flush=True)
    if not validation_session_absent(status.stdout, session):
        raise RuntimeError("Validation-only requires an explicitly absent fresh session; status uncertain or session exists")
    if on_allocation_attempt is not None:
        on_allocation_attempt()
    command = ["colab", "new", "-s", session, "--gpu", gpu]
    # Scope overrides to this child; a single CLI call can otherwise retry POSTs.
    allocation_env = dict(os.environ, COLAB_CLI_ASSIGN_RETRIES="0",
                          COLAB_CLI_RETRY_BACKOFF="0")
    if report_dir is None:
        run_cmd(command, env=allocation_env)
        return
    report_dir = Path(report_dir)
    record = dict(session=session, gpu=gpu, allocation_attempts=1,
                  server_assignment_status='unverified')
    output = ''
    try:
        result = run_cmd(command, capture_output=True, env=allocation_env)
        output = getattr(result, 'stdout', '') or ''
        record.update(status='command_succeeded', returncode=result.returncode)
    except Exception as exc:
        output = getattr(exc, 'output', None) or str(exc)
        category = ('http_503' if re.search(r'\b503\b', output) else
                    'tls' if re.search(r'TLS|SSL|certificate', output, re.IGNORECASE) else
                    'authentication' if re.search(r'auth|unauthorized|forbidden', output,
                                                re.IGNORECASE) else
                    'service_unavailable' if re.search(r'Service\s+Unavailable', output,
                                                      re.IGNORECASE) else 'unknown')
        record.update(status='failed', category=category, error=str(exc),
                      returncode=getattr(exc, 'returncode', None))
        raise
    finally:
        try:
            with (report_dir/'allocation_output.log').open('x') as stream:
                stream.write(output)
            with (report_dir/'allocation_attempt.json').open('x') as stream:
                json.dump(record, stream, indent=2)
        except Exception as exc:
            print(f"[validation allocation] cannot preserve allocation evidence: {exc}",
                  file=sys.stderr, flush=True)



def recover_validation_artifacts(session, remote_output_root, name, local_run_dir):
    """Best-effort recovery, one attempt per location; retain partial downloads."""
    record = dict(artifact_dir=None, attempts=[])
    candidates = (f"{remote_output_root}/{name}.zip", f"/content/{name}_artifacts.zip")
    for index, remote in enumerate(candidates):
        archive = local_run_dir / ("artifacts.zip" if index == 0 else "artifacts_fallback.zip")
        destination = local_run_dir / ("artifacts" if index == 0 else "artifacts_fallback")
        try:
            run_cmd_retry(["colab", "download", "-s", session, remote, str(archive)],
                          attempts=1, delay=0)
            unpack_archive(archive, destination)
            record['artifact_dir'] = str(destination)
            record['attempts'].append(dict(path=remote, status='recovered'))
            break
        except Exception as exc:
            record['attempts'].append(dict(path=remote, status='failed', error=str(exc)))
            print(f"[validation recovery] {remote}: {exc}", file=sys.stderr, flush=True)
    if record['artifact_dir'] is None:
        partial = local_run_dir / 'partial_artifacts'
        partial.mkdir(exist_ok=False)
        filenames = ['job.log', 'diagnostic.log', 'job_manifest.json', 'plan.json',
                     'runtime_status.json', 'runtime_validation.json', 'runtime_failure.log',
                     'partial_file_integrity.json']
        filenames += [f'stage_{i}_{stage}.json' for i, stage in enumerate(
            ('files', 'processor', 'model', 'sae', 'hook'), 1)]
        if name == "growth019_baseline_l4_2b":
            filenames = ["job.log", "job_manifest.json", "execution_manifest.json",
                         "environment.json", "result.json", "artifact_inventory.json"]
            filenames += [f"load_{stage}.json" for stage in ("files", "processor", "model", "sae")]
            filenames += [f"phase_{phase}.json" for phase in "ABCD"]
            filenames += [
                f"{phase}-crt_fresh_v2_growth_{case}-{i}.json" for phase in "ABCD"
                for case in ("019", "004", "016") for i in range(3 if phase == "A" else 1)
            ]
            filenames += [f"A-crt_fresh_v2_growth_{case}-0-raw-{i}.bin"
                          for case in ("019", "004", "016") for i in range(5)]
        for filename in filenames:
            remote = f"{remote_output_root}/{name}/{filename}"
            try:
                run_cmd_retry(['colab', 'download', '-s', session, remote,
                               str(partial / filename)], attempts=1, delay=0)
                record['attempts'].append(dict(path=remote, status='recovered'))
            except Exception as exc:
                record['attempts'].append(dict(path=remote, status='failed', error=str(exc)))
    for filename in ('colab_log.md', 'colab_log.jsonl'):
        try:
            result = run_cmd(['colab', 'log', '-s', session, '-o',
                              str(local_run_dir / filename)], check=False)
            record['attempts'].append(dict(path=filename, returncode=result.returncode))
        except Exception as exc:
            record['attempts'].append(dict(path=filename, status='failed', error=str(exc)))
    write_local_manifest(local_run_dir / 'artifact_recovery.json', record)
    return record


def stop_validation_session(session, local_run_dir):
    """Attempt stop once; never mask an earlier execution/recovery exception."""
    manual = shlex.join(['colab', 'stop', '-s', session])
    record = dict(session=session, manual_stop_command=manual, stop_attempts=1)
    try:
        result = run_cmd(['colab', 'stop', '-s', session], check=False)
        record.update(returncode=result.returncode,
                      status='stop_command_succeeded' if result.returncode == 0 else 'failed')
    except Exception as exc:
        record.update(status='failed', error=str(exc))
    if record['status'] == 'failed':
        print(f"[validation cleanup FAILED] session={session}. "
              f"WSL manual stop: {manual}", file=sys.stderr, flush=True)
    else:
        print(f"[validation cleanup] stop command succeeded: session={session}", flush=True)
    try:
        write_local_manifest(local_run_dir / 'session_cleanup.json', record)
    except Exception as exc:
        print(f"[validation cleanup] cannot record cleanup status: {exc}",
              file=sys.stderr, flush=True)
    return record


def launch_validation_once(*, prepared, root, session, gpu, local_run_dir,
                           local_config, remote_config_path, remote_source_archive,
                           bootstrap, exec_timeout, remote_output_root, name):
    from experiments.runtime_smoke import claim_authorization, require_allocation_authorized
    from experiments.runners.validation_cli_environment import verify_validation_cli_environment

    require_allocation_authorized(prepared)
    policy = prepared['authorization_policy']
    if session != policy.get('session') or gpu != policy['gpu']:
        raise ValueError('Validation allocation session/GPU mismatch')
    if not math.isfinite(exec_timeout) or exec_timeout <= 0:
        raise ValueError('Validation requires a positive, finite execution timeout')
    if exec_timeout != policy.get('exec_timeout_seconds', exec_timeout):
        raise ValueError('Validation execution timeout differs from the approved policy')
    verify_validation_cli_environment(policy, root)
    claim = claim_authorization(prepared, root/'results/.authorization_claims',
                                session=session, local_run_dir=str(local_run_dir.resolve()))
    write_local_manifest(local_run_dir/'authorization_execution.json', {
        'claim': str(claim), 'authorization_id': prepared['authorization_id'],
        'authorization_sha256': prepared['authorization_sha256'],
        'source_archive_sha256': hashlib.sha256((local_run_dir/'source.zip').read_bytes()).hexdigest(),
        'automatic_session_cleanup': True,
    })
    allocation_attempted = False
    recovery = None
    cleanup = None

    def mark_allocation_attempt():
        nonlocal allocation_attempted
        allocation_attempted = True  # Even a failed/uncertain allocation must be cleaned up.

    try:
        ensure_validation_session_once(session, str(gpu),
                                       on_allocation_attempt=mark_allocation_attempt,
                                       report_dir=local_run_dir)
        run_cmd_retry(['colab', 'upload', '-s', session, str(local_config), remote_config_path],
                      attempts=1, delay=0)
        run_cmd_retry(['colab', 'upload', '-s', session, str(local_run_dir/'source.zip'),
                       remote_source_archive], attempts=1, delay=0)
        result = run_cmd(['colab', 'exec', '-s', session, '--timeout', str(exec_timeout),
                          '-f', str(bootstrap)], check=False)
        if result.returncode != 0:
            raise RuntimeError(f'remote validation failed: returncode={result.returncode}; '
                               f'inspect {local_run_dir}')
    finally:
        if allocation_attempted:
            try:
                recovery = recover_validation_artifacts(session, remote_output_root,
                                                         name, local_run_dir)
            finally:
                cleanup = stop_validation_session(session, local_run_dir)
    if cleanup is None or cleanup['status'] != 'stop_command_succeeded':
        raise RuntimeError(f'Validation session cleanup failed; inspect {local_run_dir}')
    if not recovery or not recovery['artifact_dir']:
        raise RuntimeError(f'Validation artifacts could not be recovered; inspect {local_run_dir}')
    manifest = Path(recovery['artifact_dir']) / 'job_manifest.json'
    if not manifest.is_file() or json.loads(manifest.read_text()).get('status') != 'succeeded':
        raise RuntimeError(f'Trace artifacts do not confirm success; inspect {local_run_dir}')
    return local_run_dir


def write_local_manifest(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def launch_baseline(config_path, root, session, authorization_id, *, gpu, tpu, keep_session,
                    exec_timeout, allocation_attempts, allocation_retry_delay, dry_run,
                    mode="cli", notebook_disposition=None, notebook_archive=None,
                    notebook_archive_sha=None, notebook_archive_size=None, notebook_click_at=None):
    from experiments import growth019_baseline_policy as policy
    from experiments.runners import baseline_launch, baseline_notebook

    if mode == policy.NOTEBOOK and Path(config_path).absolute() != root / policy.NOTEBOOK_CONFIG:
        raise ValueError("Notebook mode requires the dedicated R3 config")
    plan = policy.build_plan(config_path, authorization_id, root=root, mode=mode)
    if (gpu not in (None, "L4") or tpu or keep_session or
            (exec_timeout, allocation_attempts, allocation_retry_delay) != (900, 1, 0)
            or session not in (None, plan["session"])):
        raise ValueError("Baseline GPU, session, timeout and allocation limits must match approval")
    session = plan["session"]
    if notebook_disposition is not None:
        from experiments.runners import validation_cli_environment

        if mode != policy.NOTEBOOK or dry_run or not plan["allocation_authorized"]:
            raise ValueError("Notebook finalization requires its registered approval and live mode")
        with policy.execution_lock(root):
            validation_cli_environment.verify_validation_cli_environment(baseline_launch._cli_policy(plan, root), root)
            validation_cli_environment.require_baseline_update_check_disabled()
            baseline_notebook.verify_cli_inventory()
            return baseline_notebook.finish(root, plan, notebook_disposition, notebook_archive,
                                            observed_sha=notebook_archive_sha, observed_size=notebook_archive_size,
                                            click_at=notebook_click_at)
    if any(value is not None for value in (notebook_archive, notebook_archive_sha,
                                            notebook_archive_size, notebook_click_at)):
        raise ValueError("Notebook recovery arguments require finalization")
    if not dry_run:
        policy.require_approved(plan, root=root)
        baseline_notebook.require_no_reservation(root)
        policy.require_unconsumed(plan, root)
    local_run_dir = root / "results/runs" / f"{timestamp()}_{policy.RUN}_{authorization_id}"
    policy.safe_parents(local_run_dir)
    local_run_dir.mkdir(parents=True, mode=0o700, exist_ok=False)
    local_config = local_run_dir / "config.toml"
    local_config.write_bytes(policy.pinned_bytes(config_path, plan["config_sha256"]))
    archive = local_run_dir / "source.zip"
    archive_sha = policy.make_archive(root, archive, plan)
    output = "/content/mindscopex_artifacts"
    remote_config = f"/content/{authorization_id}_config.toml"
    remote_archive = f"/content/{authorization_id}_source.zip"
    payload = dict(job=policy.JOB, job_path=JOB_PATHS[policy.JOB], run_name=policy.RUN, source="archive",
                   validation_authorization=authorization_id, remote_repo_dir="/content/mindscopex_analysis",
                   remote_output_root=output, remote_config_path=remote_config,
                   remote_source_archive=remote_archive, source_archive_sha256=archive_sha,
                   archive_entries=policy.archive_hashes(root, plan),
                   **{key: plan[key] for key in policy.EXECUTION_FIELDS})
    baseline_launch.write_record(local_run_dir / "launcher_manifest.json", dict(
        runtime_plan=plan, payload=payload, dry_run=dry_run, remote_calls=0 if dry_run else None,
        authorization_claim_created=False if dry_run else None,
        git_commit=git_value(["rev-parse", "HEAD"], root),
    ))
    bootstrap = local_run_dir / "remote_bootstrap.py"
    if dry_run:
        if mode == policy.CLI:
            bootstrap.write_text(render_bootstrap(payload), encoding="utf-8")
        print(f"CPU preparation only: remote_calls=0; authorization_claim_created=false\n{local_run_dir}")
        return local_run_dir

    def transfer():
        run_cmd_retry(["colab", "upload", "-s", session, str(local_config), remote_config], attempts=1)
        run_cmd_retry(["colab", "upload", "-s", session, str(archive), remote_archive], attempts=1)

    def execute():
        run_cmd(["colab", "exec", "-s", session, "--timeout", str(exec_timeout), "-f", str(bootstrap)])

    return baseline_launch.run(
        plan=plan, root=root, run_dir=local_run_dir, payload=payload, local_config=local_config,
        bootstrap=bootstrap, transfer=transfer, execute=execute,
        recover=lambda: recover_validation_artifacts(session, output, policy.RUN, local_run_dir),
        verify_result=lambda recovery, claim, started: baseline_launch.verify_artifacts(
            local_run_dir, recovery, claim, started),
    )


def launch_one(
    config_path: Path,
    *,
    root: Path,
    session: str | None,
    keep_session: bool,
    default_gpu: str | None,
    default_tpu: str | None,
    exec_timeout: float,
    allocation_attempts: int,
    allocation_retry_delay: float,
    dry_run: bool,
    authorization_id: str | None = None,
    mode: str = "cli",
    notebook_disposition: str | None = None,
    notebook_archive: Path | None = None,
    notebook_archive_sha: str | None = None,
    notebook_archive_size: int | None = None,
    notebook_click_at: str | None = None,
) -> Path:
    config = load_toml(config_path)
    name = run_name(config)
    job = job_name(config)
    if job not in JOB_PATHS:
        valid = ", ".join(sorted(JOB_PATHS))
        raise ValueError(f"Unknown job {job!r}; choose one of: {valid}")

    if job == "growth019_baseline":
        return launch_baseline(config_path, root, session, authorization_id, gpu=default_gpu, tpu=default_tpu,
                               keep_session=keep_session, exec_timeout=exec_timeout,
                               allocation_attempts=allocation_attempts,
                               allocation_retry_delay=allocation_retry_delay, dry_run=dry_run, mode=mode,
                               notebook_disposition=notebook_disposition, notebook_archive=notebook_archive,
                               notebook_archive_sha=notebook_archive_sha, notebook_archive_size=notebook_archive_size,
                               notebook_click_at=notebook_click_at)
    if (authorization_id is not None or mode != "cli" or notebook_disposition is not None
            or notebook_archive is not None or notebook_archive_sha is not None or notebook_archive_size is not None
            or notebook_click_at is not None):
        raise ValueError("Baseline authorization and Notebook arguments apply only to Growth019 Baseline")

    colab_cfg = table(config, "colab")
    remote_cfg = table(config, "remote")
    source = str(remote_cfg.get("source", "archive"))
    remote_repo_dir = str(remote_cfg.get("repo_dir", "/content/mindscopex_analysis"))
    remote_output_root = str(remote_cfg.get("output_root", "/content/mindscopex_artifacts"))
    remote_config_path = f"/content/{name}_config.toml"
    remote_source_archive = f"/content/{name}_source.zip"
    gpu = default_gpu if default_gpu is not None else colab_cfg.get("gpu")
    tpu = default_tpu if default_tpu is not None else colab_cfg.get("tpu")

    strict_validation=False
    if job == "first_divergence_trace":
        from experiments.jobs.first_divergence_trace import prepare_plan
        if source != "archive":
            raise ValueError("First trace requires archive source with reference CSVs")
        prepared = prepare_plan(config)  # CPU-only preflight before session allocation or upload.
        strict_validation=bool(prepared.get("authorization_id"))
        if prepared.get("runtime_smoke") and not dry_run:
            from experiments.runtime_smoke import require_allocation_authorized
            require_allocation_authorized(prepared)
        elif prepared.get("cross_case") and not dry_run:
            from experiments.feature_specificity_cross_case import require_ready
            require_ready(prepared)  # Revision blockers must stop before GPU allocation.

    if strict_validation:
        policy = prepared["authorization_policy"]
        approved_gpu = policy["gpu"]
        if (allocation_attempts != 1 or gpu != approved_gpu or tpu
                or keep_session or allocation_retry_delay != 0):
            raise ValueError(
                f"Validation-only requires {approved_gpu}, exactly one allocation attempt, "
                "no keep override, and zero retry delay"
            )
        if exec_timeout != policy.get("exec_timeout_seconds", exec_timeout):
            raise ValueError("Validation execution timeout differs from the approved policy")
    if job == "first_divergence_trace" and prepared.get("authorization_policy", {}).get("session"):
        if session != prepared["authorization_policy"]["session"]:
            raise ValueError("Validation session name mismatch")

    local_run_dir = root / "results" / "runs" / f"{timestamp()}_{name}"
    local_run_dir.mkdir(parents=True, exist_ok=(job not in {"matched_branch_margin", "full_answer_likelihood", "first_divergence_trace", "growth019_baseline"}))
    local_config = local_run_dir / "config.toml"
    shutil.copyfile(config_path, local_config)

    payload = {
        "run_name": name,
        "job": job,
        "job_path": JOB_PATHS[job],
        "source": source,
        "validation_authorization": prepared["authorization_id"] if strict_validation else None,
        "authorization_sha256": prepared["authorization_sha256"] if strict_validation else None,
        "config_sha256": hashlib.sha256(local_config.read_bytes()).hexdigest(),
        "remote_repo_dir": remote_repo_dir,
        "remote_output_root": remote_output_root,
        "remote_config_path": remote_config_path,
        "remote_source_archive": remote_source_archive,
        "repo_url": remote_cfg.get(
            "repo_url",
            git_value(["config", "--get", "remote.origin.url"], root),
        ),
        "repo_ref": remote_cfg.get("repo_ref", git_value(["rev-parse", "HEAD"], root) or "main"),
    }

    write_local_manifest(
        local_run_dir / "launcher_manifest.json",
        {
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "config": str(config_path),
            "session": session,
            "gpu": gpu,
            "tpu": tpu,
            "keep_session": keep_session,
            "payload": payload,
            "runtime_plan": prepared if strict_validation else None,
            "config_sha256": hashlib.sha256(local_config.read_bytes()).hexdigest(),
            "git_commit": git_value(["rev-parse", "HEAD"], root),
            "git_status": git_value(["status", "--short"], root),
        },
    )

    bootstrap = local_run_dir / "remote_bootstrap.py"
    bootstrap.write_text(render_bootstrap(payload), encoding="utf-8")

    if source == "archive":
        make_source_archive(root, local_run_dir / "source.zip")
        if job == "first_divergence_trace":
            from experiments.jobs.first_divergence_trace import include_reference_inputs
            if "cross_case" in config or "runtime_smoke" in config:
                from experiments.feature_specificity_cross_case import PROTOCOL
                include_reference_inputs(root, local_run_dir / "source.zip", additional_paths=(PROTOCOL,))
            else:
                include_reference_inputs(root, local_run_dir / "source.zip")
    elif source != "git":
        raise ValueError(f"Unknown [remote].source={source!r}")

    if strict_validation:
        payload['source_archive_sha256'] = hashlib.sha256((local_run_dir/'source.zip').read_bytes()).hexdigest()
        bootstrap.write_text(render_bootstrap(payload), encoding="utf-8")

    if dry_run:
        if strict_validation:
            print("CPU preparation only: remote_calls=0; authorization_claim_created=false")
        print(f"Dry run prepared {local_run_dir}")
        return local_run_dir

    if strict_validation:
        return launch_validation_once(
            prepared=prepared, root=root, session=session, gpu=gpu, local_run_dir=local_run_dir,
            local_config=local_config, remote_config_path=remote_config_path,
            remote_source_archive=remote_source_archive, bootstrap=bootstrap,
            exec_timeout=exec_timeout, remote_output_root=remote_output_root, name=name)
    ensure_session(
        session, str(gpu) if gpu else None, str(tpu) if tpu else None,
        allocation_attempts=allocation_attempts, allocation_retry_delay=allocation_retry_delay)
    transfer_options=dict(attempts=1,delay=0) if strict_validation else {}
    run_cmd_retry(["colab", "upload", "-s", session, str(local_config), remote_config_path],**transfer_options)
    if source == "archive":
        run_cmd_retry(
            [
                "colab",
                "upload",
                "-s",
                session,
                str(local_run_dir / "source.zip"),
                remote_source_archive,
            ],
            **transfer_options,
        )
    exec_result = run_cmd(
        [
            "colab",
            "exec",
            "-s",
            session,
            "--timeout",
            str(exec_timeout),
            "-f",
            str(bootstrap),
        ],
        check=False,
    )

    # Retrieve artifacts and logs even when the remote job failed: the bootstrap
    # always archives run_dir (incl. job.log), so partial results and the captured
    # stdout/stderr survive for diagnosis before we surface the failure.
    remote_zip = f"{remote_output_root}/{name}.zip"
    remote_fallback_zip = f"/content/{name}_artifacts.zip"
    local_zip = local_run_dir / "artifacts.zip"
    artifact_downloaded = False
    for candidate in (remote_zip, remote_fallback_zip):
        try:
            run_cmd_retry(
                ["colab", "download", "-s", session, candidate, str(local_zip)],
                attempts=1 if strict_validation else 12,
                delay=0 if strict_validation else 10.0,
            )
            unpack_archive(local_zip, local_run_dir / "artifacts")
            artifact_downloaded = True
            break
        except subprocess.CalledProcessError as exc:
            print(
                f"[launch] artifact download failed for {name} from {candidate}: {exc}",
                flush=True,
            )
    run_cmd(
        ["colab", "log", "-s", session, "-o", str(local_run_dir / "colab_log.md")],
        check=False,
    )
    run_cmd(
        ["colab", "log", "-s", session, "-o", str(local_run_dir / "colab_log.jsonl")],
        check=False,
    )
    if exec_result.returncode != 0:
        raise RuntimeError(
            f"remote job {name!r} failed (colab exec returncode={exec_result.returncode}); "
            f"inspect {local_run_dir}"
        )
    if not artifact_downloaded:
        raise RuntimeError(
            f"remote job {name!r} finished but no artifact archive could be downloaded; "
            f"inspect {local_run_dir}"
        )
    if job == "first_divergence_trace":
        manifest = local_run_dir / "artifacts" / "job_manifest.json"
        if not manifest.is_file() or json.loads(manifest.read_text()).get("status") != "succeeded":
            raise RuntimeError(f"Trace artifacts do not confirm success; inspect {local_run_dir}")
    return local_run_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config_or_suite", type=Path)
    parser.add_argument("--session", "-s")
    parser.add_argument("--authorization", dest="authorization_id")
    parser.add_argument("--execution-mode", choices=("cli", "notebook_manual"), default="cli")
    parser.add_argument("--notebook-finalize", choices=("deleted", "cancelled"))
    parser.add_argument("--notebook-archive", type=Path)
    parser.add_argument("--notebook-archive-sha256")
    parser.add_argument("--notebook-archive-bytes", type=int)
    parser.add_argument("--notebook-click-at-utc")
    parser.add_argument("--gpu", "-g", default=None)
    parser.add_argument("--tpu", default=None)
    parser.add_argument("--keep", action="store_true", help="Leave the Colab VM running.")
    parser.add_argument(
        "--exec-timeout",
        default=3600.0,
        type=float,
        help="Seconds to wait for `colab exec` to finish.",
    )
    parser.add_argument(
        "--allocation-attempts",
        default=6,
        type=int,
        help="Attempts to allocate the requested Colab accelerator.",
    )
    parser.add_argument(
        "--allocation-retry-delay",
        default=30.0,
        type=float,
        help="Seconds between Colab accelerator allocation attempts.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Prepare files but do not call Colab.",
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help=(
            "In a suite, keep going to the next config if one fails "
            "(log it, reset the session, and continue instead of aborting)."
        ),
    )
    args = parser.parse_args()
    if args.allocation_attempts < 1:
        parser.error("--allocation-attempts must be at least 1")
    if args.allocation_retry_delay < 0:
        parser.error("--allocation-retry-delay must be non-negative")

    root = repo_root()
    configs = resolve_configs(args.config_or_suite.resolve())
    configured = [load_toml(path) for path in configs]
    baseline_scope = any(isinstance(section := item.get("run"), dict)
                         and str(section.get("job", "")).strip() == "growth019_baseline"
                         for item in configured)
    validation_scope = baseline_scope or any("runtime_smoke" in item for item in configured)
    if args.authorization_id is not None and not baseline_scope:
        parser.error("--authorization applies only to Growth019 Baseline")
    if (args.execution_mode == "notebook_manual" and not baseline_scope
            or args.execution_mode != "notebook_manual" and args.notebook_finalize is not None):
        parser.error("Notebook mode requires a Growth019 Baseline config and Notebook approval")
    if any(value is not None for value in (args.notebook_archive, args.notebook_archive_sha256, args.notebook_archive_bytes)):
        if not args.notebook_finalize or args.notebook_archive is None:
            parser.error("Notebook archive options require --notebook-finalize and --notebook-archive")
    if args.notebook_click_at_utc is not None and args.notebook_finalize != "deleted":
        parser.error("Notebook click observation requires --notebook-finalize deleted")
    if not baseline_scope and args.session is None:
        args.session = "mindscopex"
    if validation_scope and (len(configs) != 1 or args.continue_on_error):
        parser.error("Runtime validation requires a single config and no continue-on-error")
    if not args.dry_run and not validation_scope:
        check_colab_cli()

    launched: list[Path] = []
    failed: list[str] = []
    try:
        for config_path in configs:
            try:
                launched.append(
                    launch_one(
                        config_path,
                        root=root,
                        session=args.session,
                        keep_session=args.keep,
                        default_gpu=args.gpu,
                        default_tpu=args.tpu,
                        exec_timeout=args.exec_timeout,
                        allocation_attempts=args.allocation_attempts,
                        allocation_retry_delay=args.allocation_retry_delay,
                        dry_run=args.dry_run,
                        authorization_id=args.authorization_id,
                        mode=args.execution_mode,
                        notebook_disposition=args.notebook_finalize,
                        notebook_archive=args.notebook_archive,
                        notebook_archive_sha=args.notebook_archive_sha256,
                        notebook_archive_size=args.notebook_archive_bytes,
                        notebook_click_at=args.notebook_click_at_utc,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                if not args.continue_on_error:
                    raise
                try:
                    failed_job = job_name(load_toml(config_path))
                except (OSError, ValueError, TypeError):
                    failed_job = None  # Preserve legacy continue-on-error for malformed configs.
                if failed_job == "first_divergence_trace":
                    raise
                print(f"[launch] config {config_path.name} failed: {exc}", flush=True)
                print("[launch] --continue-on-error: resetting session, moving on", flush=True)
                failed.append(config_path.name)
                if not args.dry_run:
                    # Drop the (possibly dead) session so the next config gets a fresh VM.
                    run_cmd(["colab", "stop", "-s", args.session], check=False)
    finally:
        if not validation_scope and not args.keep and not args.dry_run:
            run_cmd(["colab", "stop", "-s", args.session], check=False)

    print("Prepared runs:")
    for path in launched:
        print(f"- {path}")
    if failed:
        print("Failed configs (see per-run dirs / streamed log):")
        for name in failed:
            print(f"- {name}")


if __name__ == "__main__":
    main()
