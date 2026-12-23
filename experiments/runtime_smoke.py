"""Opt-in staged pinned runtime validation. CPU preparation never opens a GPU session."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import math
import sys
import traceback
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from experiments import feature_specificity_cross_case as study
from experiments.trace_fresh_v2_first_divergence import digest,write_new

MANIFEST=ROOT/'experiments/inputs/growth019_runtime_smoke.json'
STAGES=('files','processor','model','sae','hook')
AUTHORIZATION=ROOT/'experiments/inputs/growth019_validation_only_authorization.json'
GPU_DEVICE_NAMES = {
    'A100': frozenset({'NVIDIA A100-SXM4-40GB'}),
    'L4': frozenset({'NVIDIA L4'}),
}
GPU_EXACT_CAPABILITIES = {'L4': (8, 9)}
ATTEMPT2_AUTHORIZATION = 'validation-only-20261114-attempt2'
ATTEMPT3_AUTHORIZATION = 'validation-only-20261116-attempt3'
ATTEMPT4_AUTHORIZATION = 'validation-only-20261121-attempt4'
ATTEMPT4_RUN_ID = 'growth019_pinned_validation_only_20261121_attempt4_2b'
ATTEMPT4_POLICY = ROOT/'experiments/inputs/growth019_validation_only_authorization_20261121_attempt4.json'
# Pin the reviewed final file only after a separate explicit user approval.
ATTEMPT4_APPROVED_SHA = '4c7d93da969b6ab110c5b0286b78b8a460e96c645486f38460e8ae1c8500afd1'
ATTEMPT5_AUTHORIZATION = 'validation-only-20261208-attempt5'
ATTEMPT5_RUN_ID = 'growth019_pinned_validation_only_20261208_attempt5_2b'
ATTEMPT5_DRAFT = ROOT/'experiments/inputs/growth019_validation_only_authorization_20261208_attempt5_draft.json'
ATTEMPT5_DRAFT_SHA = '20d2e3fa184a3cff33c930957253737d42a7c713bdeba575fe98798bbd885260'
ATTEMPT5_POLICY = ROOT/'experiments/inputs/growth019_validation_only_authorization_20261208_attempt5.json'
ATTEMPT5_APPROVED_SHA = None
ATTEMPT6_AUTHORIZATION = 'validation-only-20261208-attempt6'
ATTEMPT6_RUN_ID = 'growth019_pinned_validation_only_20261208_attempt6_2b'
ATTEMPT6_DRAFT = ROOT/'experiments/inputs/growth019_validation_only_authorization_20261208_attempt6_draft.json'
ATTEMPT6_DRAFT_SHA = '2c8c553779a0a10fcd11f60a83a4bcb67556f254c2c0079fff3d69acff403e26'
ATTEMPT6_POLICY = ROOT/'experiments/inputs/growth019_validation_only_authorization_20261208_attempt6.json'
ATTEMPT6_APPROVED_SHA = '9adc894d19b1aae9590527010c1b36d23d84c3ac94e183e02f6339bb9612e265'
PENDING_DRAFT = ATTEMPT6_AUTHORIZATION
RETIRED_DRAFT_AUTHORIZATIONS = frozenset({ATTEMPT5_AUTHORIZATION})


def _configure_authorizations(registry, attempt5_sha, *, attempt6_sha=None):
    if ATTEMPT5_AUTHORIZATION in registry or attempt5_sha is not None:
        raise ValueError('Attempt5 draft retired without activation; registration is forbidden')
    if ATTEMPT6_AUTHORIZATION in registry:
        raise ValueError('Attempt6 must be registered using its pinned final approval')
    registered = dict(registry)
    if attempt6_sha is None:
        return registered, None
    _read_attempt6_approval(ATTEMPT6_POLICY, attempt6_sha)
    registered[ATTEMPT6_AUTHORIZATION] = (ATTEMPT6_POLICY, ATTEMPT6_RUN_ID, attempt6_sha)
    return registered, ATTEMPT6_AUTHORIZATION


# Historical entries remain readable for audit. Only the current slot can execute.
RETIRED_AUTHORIZATIONS = {
    ATTEMPT4_AUTHORIZATION: (ATTEMPT4_POLICY, ATTEMPT4_RUN_ID, ATTEMPT4_APPROVED_SHA),
    ATTEMPT3_AUTHORIZATION: (
        ROOT/'experiments/inputs/growth019_validation_only_authorization_20261116_attempt3.json',
        'growth019_pinned_validation_only_20261116_attempt3_2b',
        '90b5ad68f4871b69d1e1625e7acc7af9dd19bba8126e055b601ab6f08c86e26e',
    ),
    ATTEMPT2_AUTHORIZATION: (
        ROOT/'experiments/inputs/growth019_validation_only_authorization_20261114_attempt2.json',
        'growth019_pinned_validation_only_20261114_attempt2_2b',
        'd0d42c5456226eb86c29dcea8b188b1c77f2a3cbb9bc37330e6837b06e3e39d1',
    ),
    'validation-only-20261030': (AUTHORIZATION, 'growth019_pinned_validation_only_2b', None),
    'validation-only-20261114': (
        ROOT/'experiments/inputs/growth019_validation_only_authorization_20261114.json',
        'growth019_pinned_validation_only_20261114_2b',
        '0ba964637004f00c0b8ffffda274a7d8bbc4f9b05c328e753abb35fbe73bfe76',
    ),
}
DRAFT_AUTHORIZATION = 'validation-only-20261114-attempt2'
DRAFT_POLICY = ROOT/'experiments/inputs/growth019_validation_only_authorization_20261114_attempt2_draft.json'
DRAFT_RUN_ID = 'growth019_pinned_validation_only_20261114_attempt2_2b'


def draft_plan(plan):
    """CPU planning only; this policy is deliberately outside AUTHORIZATIONS."""
    expected = dict(
        schema=1, authorization_id=DRAFT_AUTHORIZATION, run_id=DRAFT_RUN_ID,
        authorization_status='pending', through='validate', gpu='A100',
        allocation_authorized=False, execution_ready=False, execution_actor='user_wsl',
        expected_generate_calls=0, extra_model_forwards=0, synthetic_hook_module_forwards=2,
        max_allocation_attempts=1, automatic_execution_retries=0, automatic_session_cleanup=True,
        revisions=plan['study_manifest']['revisions'], session='mindscopex-valonly-20261114-a2',
        proposed_scope='Draft only: Phase 5-D-3B validation-only; explicit new GPU approval required',
    )
    policy = json.loads(DRAFT_POLICY.read_text())
    # Canonical JSON comparison also rejects booleans substituted for integer budgets.
    if json.dumps(policy, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError('Pending validation draft policy scope mismatch')
    plan.update(authorization_id=DRAFT_AUTHORIZATION, authorization_status='pending',
                authorization_policy=policy, authorization_sha256=digest(DRAFT_POLICY),
                allocation_authorized=False, execution_ready=False, run_id=DRAFT_RUN_ID,
                expected_generate_calls=0, measurements=[], n_unique_measurements=0,
                n_unique_generation_conditions=0, execution_blockers=['Pending explicit new GPU approval'])
    plan['source_files']['validation_authorization_draft'] = dict(
        path=str(DRAFT_POLICY), sha256=digest(DRAFT_POLICY))
    return plan




ATTEMPT3_DRAFT = ROOT/'experiments/inputs/growth019_validation_only_authorization_20261116_attempt3_draft.json'
ATTEMPT3_DRAFT_SHA = 'f82f4a3f518a04ef0a1cfb5ce2e6c2550c8f8620e31df7db1b449f9e124a610a'
ATTEMPT3_SCOPE = '2026-11-16 user approved Option B: user WSL only, one logical A100 allocation, no automatic reallocation or CLI error retries; accepts authentication/redirect POST replay, unbounded HTTP POST count and possible duplicate server allocations/Compute Unit cost; validation five stages only, Generate 0, extra model forward 0, synthetic hook at most 2; approximately 5.085GB weights and auxiliary downloads, artifact recovery and cleanup.'


def expected_attempt3_policy():
    """Reconstruct the exact approved scope from the preserved, pinned CPU draft."""
    if digest(ATTEMPT3_DRAFT) != ATTEMPT3_DRAFT_SHA:
        raise ValueError('Attempt3 source draft SHA mismatch')
    policy = json.loads(ATTEMPT3_DRAFT.read_text())
    policy.pop('proposed_scope')
    metadata = policy.pop('draft_metadata')
    metadata.update(cpu_preparation_only=False,
                    risk_acceptance_status='accepted_explicit_user_approval',
                    gpu_execution_risk_accepted=True, gpu_execution_status='validation_only_authorized',
                    user_approval_date='2026-11-16', source_draft_sha256=ATTEMPT3_DRAFT_SHA)
    policy.update(authorization_status='approved', allocation_authorized=True,
                  approval_metadata=metadata, approved_scope=ATTEMPT3_SCOPE)
    return policy


ATTEMPT4_DRAFT = ROOT/'experiments/inputs/growth019_validation_only_authorization_20261121_attempt4_draft.json'
ATTEMPT4_DRAFT_SHA = 'd67d23c5712daf4c5831bee1343ff33a58957b1ad12a5fe70832473b2b744929'
ATTEMPT4_SCOPE = (
    'User approved Attempt4 for user WSL only: one logical A100 allocation, no automatic reallocation '
    'or CLI error retries; accepts authentication/redirect POST replay, no HTTP POST or Compute Unit '
    'cost limit guarantee, and possible duplicate server allocations; five validation stages only, '
    'Generate 0, extra model forward 0, synthetic hook at most 2; approximately 5.085GB weights and '
    'auxiliary downloads, artifact recovery and cleanup.'
)


def _read_attempt4_draft():
    raw = ATTEMPT4_DRAFT.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ATTEMPT4_DRAFT_SHA:
        raise ValueError('Attempt4 source draft SHA mismatch')
    return json.loads(raw)


def expected_attempt4_policy(approval_date):
    """Describe the required final policy; this function does not register or approve it."""
    if not isinstance(approval_date, str):
        raise ValueError('Attempt4 requires a recorded explicit approval date')
    parsed_date = date.fromisoformat(approval_date)
    if parsed_date.isoformat() != approval_date or parsed_date < date(2026, 11, 21):
        raise ValueError('Attempt4 explicit approval date is invalid')
    policy = _read_attempt4_draft()
    policy.pop('proposed_scope')
    metadata = policy.pop('draft_metadata')
    metadata.update(cpu_preparation_only=False,
                    risk_acceptance_status='accepted_explicit_user_approval',
                    gpu_execution_risk_accepted=True, gpu_execution_status='validation_only_authorized',
                    user_approval_date=approval_date, source_draft_sha256=ATTEMPT4_DRAFT_SHA)
    policy.update(authorization_status='approved', allocation_authorized=True,
                  approval_metadata=metadata, approved_scope=ATTEMPT4_SCOPE)
    return policy


ATTEMPT5_SCOPE = (
    'User approved Attempt5 in the designated company WSL checkout: one logical A100 allocation, '
    'no automatic reallocation, CLI assignment error retries or execution retries; accepts 401 '
    'authentication and 307/308 redirect POST replay, unbounded HTTP POST count, possible duplicate '
    'or lingering allocations, additional Compute Unit charges and delayed billing without a cost cap; '
    'five validation stages only, Generate 0, extra model forward 0, synthetic hook at most 2; '
    'approximately 5.085GB weights and auxiliary downloads, artifact recovery and cleanup. '
    'A100 availability and expected cost are unconfirmed.'
)


ATTEMPT6_SCOPE = (
    'User approved Attempt6 in the designated company WSL checkout for the NVIDIA L4 only. '
    'One logical allocation and at most one colab new process. No GPU fallback, automatic '
    'reallocation, CLI assignment retries, or execution retries. The user accepts 401 credential '
    'refresh and 307/308 redirect POST replay, unguaranteed HTTP POST and server allocation counts, '
    'possible duplicate or lingering allocations, extra CU charges and delayed billing with no '
    'guaranteed cost cap. L4 availability, CU rate, allocation and download duration, and adequacy '
    'of the 900-second exec wait are unconfirmed. Scope is the five fixed-revision BF16 validation '
    'stages, zero Generate or extra model forwards, at most two synthetic hook forwards, '
    'approximately 5.085GB of weights plus possible auxiliary files, artifact recovery and cleanup.'
)


def _read_pinned_draft(path, expected_sha, attempt):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError(f'{attempt} source draft SHA mismatch')
    return json.loads(raw)


def _reconstruct_approval(approval_date, risk_accepted, path, draft_sha, scope, attempt):
    if risk_accepted is not True or not isinstance(approval_date, str):
        raise ValueError(f'{attempt} requires a recorded approval date and explicit risk acceptance')
    parsed_date = date.fromisoformat(approval_date)
    latest_date = datetime.now(timezone(timedelta(hours=9))).date()
    if parsed_date.isoformat() != approval_date or not date(2026, 12, 8) <= parsed_date <= latest_date:
        raise ValueError(f'{attempt} explicit approval date is invalid')
    policy = _read_pinned_draft(path, draft_sha, attempt)
    policy.pop('proposed_scope')
    metadata = policy.pop('draft_metadata')
    metadata.update(cpu_preparation_only=False,
                    risk_acceptance_status='accepted_explicit_user_approval',
                    gpu_execution_risk_accepted=True, gpu_execution_status='validation_only_authorized',
                    user_approval_date=approval_date, source_draft_sha256=draft_sha)
    policy.update(authorization_status='approved', allocation_authorized=True,
                  approval_metadata=metadata, approved_scope=scope)
    return policy


def expected_attempt5_policy(approval_date, *, risk_accepted):
    """Reconstruct the historical Attempt5 approval format for audit comparisons."""
    return _reconstruct_approval(approval_date, risk_accepted, ATTEMPT5_DRAFT, ATTEMPT5_DRAFT_SHA,
                                 ATTEMPT5_SCOPE, 'Attempt5')


def expected_attempt6_policy(approval_date, *, risk_accepted):
    """Reconstruct the final policy for a separately recorded explicit user approval."""
    return _reconstruct_approval(approval_date, risk_accepted, ATTEMPT6_DRAFT, ATTEMPT6_DRAFT_SHA,
                                 ATTEMPT6_SCOPE, 'Attempt6')


def _read_attempt6_approval(path, expected_sha):
    if (path != ATTEMPT6_POLICY or not isinstance(expected_sha, str) or len(expected_sha) != 64
            or any(c not in '0123456789abcdef' for c in expected_sha)):
        raise ValueError('Attempt6 requires the pinned final policy path and SHA-256')
    raw = path.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != expected_sha:
        raise ValueError('Attempt6 final policy SHA mismatch')
    def unique_keys(items):
        fields = dict(items)
        if len(fields) != len(items):
            raise ValueError('Attempt6 final policy contains duplicate fields')
        return fields

    policy = json.loads(raw, object_pairs_hook=unique_keys)
    if not isinstance(policy, dict):
        raise ValueError('Attempt6 final policy must be a JSON object')
    metadata = policy.get('approval_metadata')
    if not isinstance(metadata, dict):
        raise ValueError('Attempt6 approval metadata is missing')
    expected = expected_attempt6_policy(metadata.get('user_approval_date'),
                                        risk_accepted=metadata.get('gpu_execution_risk_accepted'))
    if json.dumps(policy, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError('Attempt6 approved scope mismatch')
    return policy, actual_sha


# Reconstruct and verify the entire final policy before opening the single active slot.
# The Baseline-only archive omits both Attempt6 policy files. No Validation-only
# execution slot is opened in that archive. A partial pair still fails validation.
_attempt6_packaged = any(path.exists() or path.is_symlink() for path in (ATTEMPT6_POLICY, ATTEMPT6_DRAFT))
AUTHORIZATIONS, ACTIVE_AUTHORIZATION = _configure_authorizations(
    RETIRED_AUTHORIZATIONS, ATTEMPT5_APPROVED_SHA,
    attempt6_sha=ATTEMPT6_APPROVED_SHA if _attempt6_packaged else None,
)


def build_plan(through='generate',authorization=None, *, draft=False):
    manifest=json.loads(MANIFEST.read_text())
    if (through not in ('validate','generate') or manifest['run_id']!='growth019_pinned_runtime_smoke_2b'
            or [r['condition_id'] for r in manifest['conditions']]!=['baseline','f30908-c8p5','f12207-c8'] or manifest['schema']!=1 or manifest['result_schema']!=4
            or manifest['case_id']!='crt_fresh_v2_growth_019' or manifest['layer']!=5 or manifest['token_position']!='all'
            or manifest['execution_ready'] is not False or type(manifest['allocation_authorized']) is not bool
            or [(m['feature_id'],m['coefficient']) for m in manifest['conditions']]!=[(None,0),(30908,8.5),(12207,8)]
            or manifest['expected_observations']!=3 or manifest['expected_generate_calls']!=6
            or manifest['extra_model_forwards']!=0 or manifest['synthetic_hook_module_forwards']!=2
            or manifest['automatic_generation_retries']!=0
            or manifest['revision_source']!='experiments/inputs/feature_specificity_cross_case.json'):
        raise ValueError('Runtime smoke scope differs from the approved preparation')
    plan=copy.deepcopy(study.build_plan('block-1'))
    measurements=[]
    for condition in manifest['conditions']:
        row=next(m for m in plan['measurements'] if m['case_id']==manifest['case_id'] and m['condition_id']==condition['condition_id'])
        row['measurement_id']=manifest['run_id']+':'+condition['condition_id'];measurements.append(row)
    plan.update(schema=4,runtime_smoke=True,smoke_manifest=manifest,smoke_manifest_sha256=digest(MANIFEST),
                run_id=manifest['run_id'],block_id='runtime-smoke',through=through,case_ids=[manifest['case_id']],
                measurements=measurements,n_unique_measurements=3,n_unique_generation_conditions=3,
                expected_generate_calls=6 if through=='generate' else 0,full_smoke_generate_calls=6,
                extra_model_forwards=0,synthetic_hook_module_forwards=2,automatic_generation_retries=0,
                execution_ready=False,allocation_authorized=manifest['allocation_authorized'],
                execution_blockers=['Separate GPU allocation approval required; fresh runtime stages must pass before generation'])
    plan['source_files']['smoke_manifest']=dict(path=str(MANIFEST),sha256=digest(MANIFEST))
    if draft:
        if authorization != DRAFT_AUTHORIZATION or through != 'validate':
            raise ValueError('Draft is restricted to validation-only CPU planning')
        return draft_plan(plan)
    if (authorization in RETIRED_DRAFT_AUTHORIZATIONS
            or (authorization == PENDING_DRAFT and authorization != ACTIVE_AUTHORIZATION)):
        retired = authorization in RETIRED_DRAFT_AUTHORIZATIONS
        if through != 'validate':
            raise ValueError('Validation draft is restricted to validation plan inspection')
        path, expected_sha, attempt = ((ATTEMPT5_DRAFT, ATTEMPT5_DRAFT_SHA, 'Attempt5') if retired
                                       else (ATTEMPT6_DRAFT, ATTEMPT6_DRAFT_SHA, 'Attempt6'))
        policy = _read_pinned_draft(path, expected_sha, attempt)
        if policy['revisions'] != plan['study_manifest']['revisions']:
            raise ValueError(f'{attempt} draft revisions differ from pinned validation revisions')
        blocker = ('Attempt5 draft retired without activation' if retired
                   else 'Pending explicit new GPU approval and risk acceptance')
        plan.update(authorization_id=authorization, authorization_status='retired' if retired else 'pending',
                    authorization_policy=policy, authorization_sha256=expected_sha,
                    allocation_authorized=False, run_id=policy['run_id'], expected_generate_calls=0,
                    measurements=[], n_unique_measurements=0, n_unique_generation_conditions=0,
                    execution_blockers=[blocker])
        plan['source_files']['validation_authorization_draft'] = dict(
            path=str(path), sha256=expected_sha)
        return plan
    if authorization is not None:
        if authorization not in AUTHORIZATIONS or through!='validate':
            raise ValueError('Authorization is restricted to validation-only; generation remains forbidden')
        policy_path, run_id, expected_sha = AUTHORIZATIONS[authorization]
        if authorization == ATTEMPT6_AUTHORIZATION:
            if expected_sha != ATTEMPT6_APPROVED_SHA:
                raise ValueError('Attempt6 final policy SHA is not registered')
            policy, policy_sha = _read_attempt6_approval(policy_path, expected_sha)
            study_manifest = plan['study_manifest']
            if (policy['revisions'] != study_manifest['revisions']
                    or policy['model_id'] != study_manifest['model_id']
                    or policy['sae_repo_id'] != study_manifest['sae_repo_id']
                    or policy['sae_layer'] != study_manifest['layer']):
                raise ValueError('Attempt6 approved model, SAE or revision differs from pinned validation scope')
        else:
            raw_policy = policy_path.read_bytes()
            policy_sha = hashlib.sha256(raw_policy).hexdigest()
            if expected_sha is not None and policy_sha != expected_sha:
                raise ValueError('Validation-only policy SHA mismatch')
            policy = json.loads(raw_policy)
        if authorization == ATTEMPT3_AUTHORIZATION and (
                json.dumps(policy, sort_keys=True) != json.dumps(expected_attempt3_policy(), sort_keys=True)):
            raise ValueError('Attempt3 approved scope mismatch')
        if authorization == ATTEMPT4_AUTHORIZATION:
            metadata = policy.get('approval_metadata')
            if expected_sha is None or not isinstance(metadata, dict):
                raise ValueError('Attempt4 requires a pinned final approval and risk acceptance')
            expected_policy = expected_attempt4_policy(metadata.get('user_approval_date'))
            if (json.dumps(policy, sort_keys=True) != json.dumps(expected_policy, sort_keys=True)
                    or policy['revisions'] != plan['study_manifest']['revisions']):
                raise ValueError('Attempt4 approved scope mismatch')
        if (policy.get('schema')!=1 or policy.get('authorization_id')!=authorization
                or policy.get('through')!='validate'
                or policy.get('gpu') not in GPU_DEVICE_NAMES
                or policy.get('gpu') != ('L4' if authorization == ATTEMPT6_AUTHORIZATION else 'A100')
                or policy.get('allocation_authorized') is not True or policy.get('max_allocation_attempts')!=1
                or policy.get('expected_generate_calls')!=0 or policy.get('extra_model_forwards')!=0
                or policy.get('synthetic_hook_module_forwards')!=2 or policy.get('automatic_execution_retries')!=0
                or policy.get('execution_ready') is not False
                or policy.get('run_id')!=run_id):
            raise ValueError('Validation-only authorization scope mismatch')
        if authorization in ('validation-only-20261114', ATTEMPT2_AUTHORIZATION) and (
                policy.get('revisions') != plan['study_manifest']['revisions']
                or policy.get('execution_actor') != 'user_wsl'
                or policy.get('automatic_session_cleanup') is not True):
            raise ValueError('Validation-only revision or execution policy mismatch')
        if authorization == ATTEMPT2_AUTHORIZATION and (
                policy.get('authorization_status') != 'approved'
                or policy.get('session') != 'mindscopex-valonly-20261114-a2'):
            raise ValueError('Final approval status/session mismatch')
        active = authorization == ACTIVE_AUTHORIZATION
        plan.update(authorization_status=policy.get('authorization_status', 'historical'),
                    authorization_id=authorization,authorization_policy=policy,authorization_sha256=policy_sha,
                    allocation_authorized=active,run_id=policy['run_id'],expected_generate_calls=0,
                    measurements=[],n_unique_measurements=0,n_unique_generation_conditions=0,
                    execution_blockers=['Generation prohibited; runtime validation only' if active
                                        else 'Historical approval retired'])
        plan['source_files']['validation_authorization']=dict(path=str(policy_path),sha256=policy_sha)
    return plan


def require_allocation_authorized(plan):
    if ATTEMPT5_AUTHORIZATION in (plan.get('authorization_id'), ACTIVE_AUTHORIZATION):
        raise ValueError('Attempt5 allocation is not authorized; draft retired without activation')
    if plan.get('authorization_id') == PENDING_DRAFT and ACTIVE_AUTHORIZATION != PENDING_DRAFT:
        raise ValueError('Attempt6 allocation is not authorized; explicit GPU approval is pending')
    if (ACTIVE_AUTHORIZATION is None or plan.get('authorization_status') != 'approved'
            or plan.get('authorization_id') != ACTIVE_AUTHORIZATION):
        raise ValueError('Runtime smoke allocation is not authorized; historical approval retired')
    expected = build_plan('validate', ACTIVE_AUTHORIZATION)
    for key in ('authorization_id', 'authorization_status', 'authorization_policy', 'authorization_sha256',
                'through', 'run_id', 'expected_generate_calls', 'allocation_authorized',
                'extra_model_forwards', 'synthetic_hook_module_forwards',
                'automatic_generation_retries', 'execution_ready', 'measurements',
                'n_unique_measurements', 'n_unique_generation_conditions', 'source_files',
                'study_manifest', 'smoke_manifest_sha256'):
        if plan.get(key) != expected[key]:
            raise ValueError(f'Runtime smoke allocation is not authorized: {key} mismatch')


def claim_authorization(plan, directory, **context):
    """Consume before external side effects. Never release a failed attempt's claim."""
    require_allocation_authorized(plan)
    return _write_authorization_claim(plan, directory, **context)


def _write_authorization_claim(plan, directory, **context):
    directory = Path(directory)
    if any(p.is_symlink() for p in (directory, *directory.parents)):
        raise FileExistsError('Refusing symlink authorization ledger')
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (plan['authorization_id'] + '.json')
    with path.open('x') as stream:
        json.dump(dict(authorization_id=plan['authorization_id'],
                       authorization_sha256=plan['authorization_sha256'],
                       run_id=plan['run_id'], consumed_at_utc=datetime.now(timezone.utc).isoformat(),
                       **context), stream, indent=2)
    return path


def verify_file(path,metadata):
    """Stream large payloads; API Git blob IDs for LFS pointers are not payload hashes."""
    path=Path(path);size=path.stat().st_size
    if size!=metadata['size']:raise ValueError(f'File size mismatch: {metadata["rfilename"]}')
    lfs=metadata.get('lfs')
    hasher=hashlib.sha256() if lfs else hashlib.sha1(b'blob '+str(size).encode()+b'\0')
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):hasher.update(chunk)
    expected=lfs['sha256'] if lfs else metadata['blobId']
    if hasher.hexdigest()!=expected:raise ValueError(f'File integrity mismatch: {metadata["rfilename"]}')
    return dict(path=str(path),filename=metadata['rfilename'],bytes=size,
                hash_kind='lfs_payload_sha256' if lfs else 'git_blob_sha1',hash=expected)


def validate_summary(summary,plan):
    if (summary.get('status')!='validated' or summary.get('smoke_manifest_sha256')!=plan['smoke_manifest_sha256']
            or summary.get('revisions')!=plan['study_manifest']['revisions']
            or [r.get('stage') for r in summary.get('stages',[])]!=list(STAGES)
            or any(r.get('status')!='passed' for r in summary.get('stages',[]))):
        raise ValueError('Runtime smoke validation stage evidence incomplete')
    if plan.get('authorization_id') and any(
            summary.get(k) != plan[k] for k in ('authorization_id', 'authorization_sha256')):
        raise ValueError('Runtime validation authorization evidence mismatch')
    if plan['through']=='validate' and (summary.get('actual_generate_attempts')!=0 or summary.get('extra_model_forwards')!=0 or summary.get('synthetic_hook_module_forwards')!=2):
        raise ValueError('Validation-only invocation budget mismatch')


def validate_result(result,plan):
    validate_summary(result.get('runtime_validation',{}),plan)
    study.validate_result(result,plan)
    if result.get('actual_generate_attempts')!=6:raise ValueError('Smoke generate call count differs')


def validate_sae_shape(record,hidden_size):
    if (record['layer']!=5 or record['d_model']!=hidden_size or record['d_sae']!=32768
            or record['encoder_shape']!=[32768,hidden_size]
            or record['decoder_shape'] not in ([hidden_size,32768],[32768,hidden_size])
            or record['encoder_bias_shape']!=[32768] or record['decoder_bias_shape']!=[hidden_size]
            or any(feature>=record['d_sae'] for feature in (30908,12207))):
        raise ValueError('SAE layer/shape/feature index mismatch')


def execute_stages(plan,backend,run_dir):
    """Fresh in-process stages only; no resume JSON or supplied verified flags are accepted."""
    run_dir=Path(run_dir)
    if run_dir.is_symlink():raise FileExistsError('Refusing symlink runtime directory')
    run_dir.mkdir(parents=True,exist_ok=True)
    allowed={'config.toml','plan.json','job.log','diagnostic.log','job_manifest.json','.trace_job_claim'}
    if any(p.name not in allowed or p.is_symlink() for p in run_dir.iterdir()):
        raise FileExistsError('Refusing existing runtime artifacts')
    parent=run_dir/'job_manifest.json'
    if parent.exists():
        metadata=json.loads(parent.read_text())
        if metadata.get('status')!='running' or metadata.get('smoke_manifest_sha256')!=plan['smoke_manifest_sha256']:
            raise FileExistsError('Runtime parent claim does not match this fresh smoke job')
    with (run_dir/'.runtime_smoke_claim').open('x'):pass
    state=dict(schema=1,status='running',smoke_manifest_sha256=plan['smoke_manifest_sha256'],
               started_at_utc=datetime.now(timezone.utc).isoformat(),
               revisions=plan['study_manifest']['revisions'],stages=[],actual_generate_attempts=0,
               synthetic_hook_module_forwards=0,extra_model_forwards=0,execution_ready=False,
               source_hashes={name:digest(ROOT/name) for name in ('experiments/runtime_smoke.py','src/mindscopex_analysis/models.py','src/mindscopex_analysis/qwen_scope.py','src/mindscopex_analysis/research.py')})
    if plan.get('authorization_id'):
        state.update(authorization_id=plan['authorization_id'],
                     authorization_sha256=plan['authorization_sha256'])
    current_stage='files'
    try:
        for i,name in enumerate(STAGES):
            current_stage=name
            stage_started=time.perf_counter()
            stage_start_utc=datetime.now(timezone.utc).isoformat()
            evidence=getattr(backend,name)()
            # Status is produced by concrete checks in the backend, never from CLI/config.
            record=dict(stage=name,status='passed',evidence=evidence,started_at_utc=stage_start_utc,elapsed_seconds=time.perf_counter()-stage_started,
                        gpu_memory=backend.metrics() if hasattr(backend,'metrics') else dict(status='mock'),finished_at_utc=datetime.now(timezone.utc).isoformat())
            write_new(run_dir/f'stage_{i+1}_{name}.json',record)
            state['stages'].append(record)
            if name=='hook':
                state['synthetic_hook_module_forwards']=getattr(
                    backend, 'synthetic_hook_module_forward_attempts', 2)
        state['actual_generate_attempts']=getattr(backend,'actual_generate_attempts',0)
        state['blocked_generate_attempts']=getattr(backend,'blocked_generate_attempts',0)
        state['blocked_model_forward_attempts']=getattr(backend,'blocked_model_forward_attempts',0)
        if plan['through']=='validate' and any(state[k] for k in ('actual_generate_attempts','blocked_generate_attempts','blocked_model_forward_attempts')):
            raise RuntimeError('Validation-only forbidden call detected')
        state['status']='validated'
        validate_summary(state,plan)
        write_new(run_dir/'runtime_validation.json',state)
        if plan['through']=='generate':
            current_stage='generate'
            result=backend.generate(run_dir)  # Shared existing capture loop; never reloads the context.
            result['runtime_validation']=copy.deepcopy(state)
            result['actual_generate_attempts']=backend.actual_generate_attempts
            write_new(run_dir/'actual_first_divergence.json',result)
            validate_result(result,plan)
        state['status']='succeeded'
        return state
    except Exception as exc:
        state.update(status='failed',failed_stage=current_stage,failed_stage_elapsed_seconds=time.perf_counter()-stage_started,error=f'{type(exc).__name__}: {exc}')
        write_new(run_dir/'partial_file_integrity.json',getattr(backend,'file_records',{}))
        with (run_dir/'runtime_failure.log').open('x') as stream:stream.write(traceback.format_exc())
        raise
    finally:
        state['finished_at_utc']=datetime.now(timezone.utc).isoformat()
        state['gpu_memory']=backend.metrics() if hasattr(backend,'metrics') else dict(status='mock')
        state['blocked_generate_attempts']=getattr(backend,'blocked_generate_attempts',0)
        state['blocked_model_forward_attempts']=getattr(backend,'blocked_model_forward_attempts',0)
        state['actual_generate_attempts']=getattr(backend,'actual_generate_attempts',0)
        state['synthetic_hook_module_forwards']=getattr(backend,'synthetic_hook_module_forward_attempts',state['synthetic_hook_module_forwards'])
        write_new(run_dir/'runtime_status.json',state)


class RuntimeBackend:
    """Real pinned loading implementation; instantiated only after explicit allocation approval."""
    def __init__(self,plan):
        self._require_plan(plan)
        self.plan=copy.deepcopy(plan);self.revisions=plan['study_manifest']['revisions']
        self.metadata=json.loads((ROOT/plan['study_manifest']['revision_evidence_path']).read_text())
        self.plan['started_at']=datetime.now(timezone.utc).isoformat()
        self.actual_generate_attempts=0;self.synthetic_hook_module_forward_attempts=0;self.snapshots={};self.file_records={}
        self.blocked_generate_attempts=0;self.blocked_model_forward_attempts=0

    def _require_plan(self, plan):
        require_allocation_authorized(plan)

    def metrics(self):
        if not hasattr(self,'torch'):return dict(status='CUDA not initialized')
        try:
            cuda=self.torch.cuda
            cuda.synchronize(0)
            free,total=cuda.mem_get_info(0)
            return dict(status='recorded',gpu=cuda.get_device_name(0),allocated_bytes=int(cuda.memory_allocated(0)),
                        reserved_bytes=int(cuda.memory_reserved(0)),peak_allocated_bytes=int(cuda.max_memory_allocated(0)),
                        peak_reserved_bytes=int(cuda.max_memory_reserved(0)),device_free_bytes=int(free),device_total_bytes=int(total))
        except Exception as exc:return dict(status='unverified',error=str(exc))

    def files(self):
        import torch

        cuda = torch.cuda
        if not cuda.is_available():
            raise RuntimeError('CUDA is required for validation-only')
        device_name = cuda.get_device_name(0)
        expected_gpu = self.plan['authorization_policy']['gpu']
        if expected_gpu not in GPU_DEVICE_NAMES:
            raise RuntimeError(f'Unsupported validation GPU policy: {expected_gpu}')
        if device_name not in GPU_DEVICE_NAMES[expected_gpu]:
            raise RuntimeError(f'Validation GPU mismatch: expected {expected_gpu}, got {device_name}')
        capability = cuda.get_device_capability(0)
        expected_capability = GPU_EXACT_CAPABILITIES.get(expected_gpu)
        if expected_capability is not None and capability != expected_capability:
            raise RuntimeError(
                f'CUDA capability mismatch for {expected_gpu}: expected {expected_capability}, got {capability}'
            )
        if capability < (8, 0):
            raise RuntimeError(f'CUDA capability {capability} cannot provide native BF16')
        with cuda.device(0):
            try:
                native_bf16 = cuda.is_bf16_supported(including_emulation=False)
            except (AttributeError, TypeError, NotImplementedError) as exc:
                raise RuntimeError('Native BF16 support could not be verified by PyTorch') from exc
        if native_bf16 is not True:
            raise RuntimeError('Native BF16 support is required for validation-only')

        import transformers
        from huggingface_hub import hf_hub_download,try_to_load_from_cache
        self.torch=torch;self.transformers=transformers
        verified={}
        for role in ('model','tokenizer','sae'):
            evidence=self.metadata['queries'][role];records=[]
            self.file_records[role]=records
            files=evidence['files'] if role!='sae' else [f for f in evidence['files'] if f['rfilename'] in ('config.json','layer5.sae.pt')]
            for metadata in files:
                key=(evidence['repo_id'],self.revisions[role],metadata['rfilename'])
                if key not in verified:
                    cached=try_to_load_from_cache(repo_id=evidence['repo_id'],filename=metadata['rfilename'],revision=self.revisions[role])
                    cache_hit=isinstance(cached,str) and Path(cached).is_file()
                    fetch_started=time.perf_counter()
                    path=Path(hf_hub_download(repo_id=evidence['repo_id'],revision=self.revisions[role],filename=metadata['rfilename']))
                    if path.parent.name!=self.revisions[role]:raise ValueError('Downloaded path is not the requested immutable snapshot')
                    verified[key]=verify_file(path,metadata)
                    verified[key].update(cache_hit_before=cache_hit,fetch_and_verify_seconds=time.perf_counter()-fetch_started,
                                         payload_bytes_if_uncached=0 if cache_hit else metadata['size'])
                records.append(verified[key])
                path=Path(verified[key]['path'])
            self.snapshots[role]=path.parent
            self.file_records[role]=records
        return dict(revisions=self.revisions,files=self.file_records,unique_files_verified=len(verified),
                    policy_gpu=expected_gpu,gpu=device_name,cuda_capability=list(capability),native_bf16=native_bf16,
                    environment=dict(python=sys.version,torch=torch.__version__,transformers=transformers.__version__,cuda=torch.version.cuda))

    def processor(self):
        from transformers import AutoConfig
        from mindscopex_analysis.models import load_qwen_text_generation_model
        from mindscopex_analysis.lure_datasets import load_lure_dataset
        from mindscopex_analysis.prompts import instruct_lure_case
        from scripts.validate_cross_case_tokenizer_runtime import compare_inputs
        self.config=AutoConfig.from_pretrained(str(self.snapshots['model']),revision=self.revisions['model'],local_files_only=True)
        if self.config.model_type!='qwen3_5':raise ValueError('Unexpected production model type')
        # Model and Tokenizer currently share one snapshot; never silently mix revisions.
        if self.snapshots['model']!=self.snapshots['tokenizer']:raise ValueError('Separate processor snapshot routing requires explicit implementation')
        _,self.processor_object=load_qwen_text_generation_model(str(self.snapshots['model']),
            revision=self.revisions['model'],tokenizer_revision=self.revisions['tokenizer'],
            processor_only=True,prepared_config=self.config,local_files_only=True)
        tok=getattr(self.processor_object,'tokenizer',self.processor_object)
        cases={c.case_id:instruct_lure_case(c) for c in load_lure_dataset('crt_fresh_v2')}
        inputs=copy.deepcopy(self.plan['case_inputs'])
        for cid,item in inputs.items():item['candidate_texts']={k:getattr(cases[cid],k+'_answer') for k in ('correct','lure')}
        comparison=compare_inputs(tok,inputs,cases)
        if comparison['status']!='verified':raise ValueError('Production processor tokenizer mismatch')
        for cid,item in inputs.items():
            ids=tok(cases[cid].prompt,return_tensors='pt')['input_ids'][0].tolist()
            if ids!=item['prompt_token_ids']:raise ValueError('Production tensor token IDs differ')
        return dict(processor_class=type(self.processor_object).__name__,tokenizer_class=type(tok).__name__,
                    requested_revision=self.revisions['tokenizer'],snapshot=str(self.snapshots['tokenizer']),input_comparison=comparison)

    def block_model_execution(self):
        if getattr(self,'plan',{}).get('through')=='validate':
            def forbid_generate(*args,**kwargs):
                self.blocked_generate_attempts+=1
                raise RuntimeError('Qwen generate forbidden during validation-only')
            def forbid_forward(*args,**kwargs):
                self.blocked_model_forward_attempts+=1
                raise RuntimeError('Qwen forward forbidden during validation-only')
            self.model_object.generate=forbid_generate
            self.model_object.forward=forbid_forward

    def model(self):
        from mindscopex_analysis.models import load_qwen_text_generation_model,get_qwen35_analysis_profile
        if not self.torch.cuda.is_bf16_supported():raise ValueError('BF16 required for this smoke scope')
        self.model_object,processor=load_qwen_text_generation_model(str(self.snapshots['model']),
            revision=self.revisions['model'],tokenizer_revision=self.revisions['tokenizer'],
            prepared_config=self.config,prepared_processor=self.processor_object,local_files_only=True,use_safetensors=True,dtype='bfloat16',device_map='auto')
        if processor is not self.processor_object:raise ValueError('Processor changed during model loading')
        self.block_model_execution()
        recorded=getattr(self.model_object.config,'_commit_hash',None)
        if recorded is not None and recorded!=self.revisions['model']:raise ValueError('Loaded model commit mismatch')
        if type(self.model_object).__name__ not in self.metadata['queries']['model']['config_metadata']['architectures']:
            raise ValueError('Unexpected model architecture class')
        if self.model_object.training or any(getattr(self.model_object.generation_config,k,1) not in (None,1) for k in ('num_beams','num_return_sequences')):
            raise ValueError('Eval/single-sequence greedy model required')
        parameter=next(self.model_object.parameters())
        if parameter.dtype!=self.torch.bfloat16 or parameter.device.type!='cuda':raise ValueError('Loaded model dtype/device mismatch')
        self.profile=get_qwen35_analysis_profile('2b')
        from experiments.diagnose_rate027_baseline import environment
        self.loaded_environment=environment(self.model_object,self.processor_object,getattr(self.processor_object,'tokenizer',self.processor_object),self.torch,self.transformers,'bfloat16')
        return dict(environment=self.loaded_environment,model_class=type(self.model_object).__name__,requested_revision=self.revisions['model'],
                    config_commit_metadata=recorded,snapshot=str(self.snapshots['model']),
                    integrity_binding='Verified snapshot files passed to production loader; no inference from cache hint',
                    dtype=str(next(self.model_object.parameters()).dtype),device=str(next(self.model_object.parameters()).device))

    def sae(self):
        from mindscopex_analysis.qwen_scope import load_qwen_scope_sae
        from mindscopex_analysis.research import find_decoder_block
        self.sae_object=load_qwen_scope_sae(self.plan['study_manifest']['sae_repo_id'],5,revision=self.revisions['sae'],local_files_only=True,device='cuda',dtype=self.torch.bfloat16)
        # Verify the file again after the existing loader returns, binding its immutable cache source.
        meta=next(f for f in self.metadata['queries']['sae']['files'] if f['rfilename']=='layer5.sae.pt')
        proof=verify_file(self.snapshots['sae']/'layer5.sae.pt',meta)
        sae=self.sae_object
        if sae.repo_id!=self.plan['study_manifest']['sae_repo_id']:raise ValueError('Loaded SAE repository mismatch')
        hidden=getattr(self.model_object.config,'text_config',self.model_object.config).hidden_size
        shape=dict(layer=sae.layer,d_model=sae.d_model,d_sae=sae.d_sae,encoder_shape=list(sae.W_enc.shape),
                   decoder_shape=list(sae.W_dec.shape),encoder_bias_shape=list(sae.b_enc.shape),decoder_bias_shape=list(sae.b_dec.shape))
        validate_sae_shape(shape,hidden)
        for tensor in (sae.W_enc,sae.W_dec,sae.b_enc,sae.b_dec):
            if tensor.dtype!=self.torch.bfloat16 or not self.torch.isfinite(tensor).all().item():raise ValueError('SAE dtype/nonfinite tensor')
        self.block=find_decoder_block(self.model_object,5,block_path_template=self.profile.block_path_template)
        return dict(requested_revision=self.revisions['sae'],checkpoint=proof,layer=5,d_model=hidden,d_sae=sae.d_sae,
                    encoder_shape=list(sae.W_enc.shape),decoder_shape=list(sae.W_dec.shape),dtype=str(sae.W_dec.dtype))

    def hook(self):
        from mindscopex_analysis.qwen_scope import make_feature_steering_hook,sae_decoder_direction
        records=[]
        for feature,coefficient in ((30908,8.5),(12207,8)):
            diagnostics=[];module=self.torch.nn.Identity();hidden=self.torch.ones((1,2,self.sae_object.d_model),device='cuda',dtype=self.torch.bfloat16)
            handle=module.register_forward_hook(make_feature_steering_hook(self.sae_object,[feature],coefficient=coefficient,token_position='all',diagnostics=diagnostics))
            try:
                if self.synthetic_hook_module_forward_attempts >= self.plan['synthetic_hook_module_forwards']:
                    raise RuntimeError('Synthetic hook forward budget exhausted')
                self.synthetic_hook_module_forward_attempts+=1
                with self.torch.inference_mode():output=module(hidden)
                direction=sae_decoder_direction(self.sae_object,[feature],[float(coefficient)]).to(device=hidden.device,dtype=hidden.dtype)
                if (not self.torch.isfinite(output).all().item() or not diagnostics
                        or not self.torch.equal(output,hidden+direction)
                        or not self.torch.equal(hidden,self.torch.ones_like(hidden))):raise ValueError('Hook Tensor diagnostic failed')
                r=diagnostics[0]
                if any(r[k] for k in ('nonfinite_residual_count','nonfinite_post_count','nonfinite_delta_count')) or any(r[k] is None or not math.isfinite(r[k]) for k in ('actual_delta_mean','requested_vector_norm','cast_vector_norm')):
                    raise ValueError('Nonfinite hook activation')
                records.append(dict(feature_id=feature,coefficient=coefficient,diagnostics=diagnostics))
            finally:handle.remove()
            if module._forward_hooks:raise ValueError('Hook removal failed')
        return dict(synthetic_module_forwards=2,extra_model_forwards=0,records=records,
                    limitation='Identity dispatch tests real Tensor hook arithmetic; actual Layer5 dispatch is checked during generation')

    def generate(self,run_dir):
        if self.plan['through']=='validate':raise RuntimeError('Generation forbidden by validation-only scope')
        from experiments import trace_fresh_v2_first_divergence as trace
        backend=self
        class CountCalls:
            def __getattr__(self,name):return getattr(backend.model_object,name)
            def generate(self,**kwargs):
                backend.actual_generate_attempts+=1
                if backend.actual_generate_attempts>6:raise RuntimeError('Smoke generate budget exceeded')
                return backend.model_object.generate(**kwargs)
        from experiments.growth019_minimal_pilot import validate_capture_tokens,validate_capture
        def raw_ready(item,record):
            write_new(Path(run_dir)/f"capture_{item['condition_id']}.json",record)
            validate_capture_tokens(record,item)
            study.validate_activation_norms(record.get('activation_norms',{}),item)
        def comparison_ready(item,record):
            write_new(Path(run_dir)/f"measurement_{item['condition_id']}.json",record)
            check=record.get('equivalence_check',{})
            if check.get('status')!='compared' or any(check.get(k) is not True for k in ('generated_token_ids_equal','answers_equal','equivalent')):
                raise ValueError('Smoke equivalence mismatch; stop before the next condition')
            validate_capture(record,item)
        result=trace.run_loaded_model(self.plan,CountCalls(),self.processor_object,self.sae_object,self.block,
            torch=self.torch,transformers=self.transformers,dtype='bfloat16',profile=self.profile,sae_device='cuda',
            after_raw_capture=raw_ready,after_capture=comparison_ready)
        result['environment']=self.loaded_environment
        result['generation_source_evidence']=trace.generation_source_evidence(self.model_object)
        result['source_hashes'].update({name:digest(ROOT/name) for name in ('experiments/runtime_smoke.py','experiments/inputs/growth019_runtime_smoke.json')})
        return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--through',choices=('validate','generate'),default='generate')
    parser.add_argument('--authorization', choices=tuple(dict.fromkeys(
        (*AUTHORIZATIONS, *RETIRED_DRAFT_AUTHORIZATIONS, PENDING_DRAFT)
    )))
    parser.add_argument('--output-dir',type=Path,required=True)
    args=parser.parse_args(argv);plan=build_plan(args.through,args.authorization)
    require_allocation_authorized(plan)
    claim_authorization(plan, ROOT/'results/.runtime_authorization_claims',
                        output_dir=str(args.output_dir.resolve()))
    execute_stages(plan,RuntimeBackend(plan),args.output_dir)


if __name__=='__main__':main()
