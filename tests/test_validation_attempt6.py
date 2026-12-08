"""Attempt6 policy, real approval guards, and L4 execution boundaries on CPU."""

from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from experiments import runtime_smoke as smoke
from experiments.jobs import first_divergence_trace as job
from experiments.runners import launch_colab as launch
from experiments.runners import validation_cli_environment as environment
from experiments.runners.config import load_toml
from test_runtime_smoke import FakeBackend

AUTH = 'validation-only-20261208-attempt6'
RUN = 'growth019_pinned_validation_only_20261208_attempt6_2b'
SESSION = 'mindscopex-valonly-20261208-a6'
CONFIG = smoke.ROOT / 'experiments/configs/growth019_validation_only_20261208_attempt6_2b.toml'
APPROVAL_DATE = '2026-12-08'


def approved_fixture():
    return smoke.expected_attempt6_policy(APPROVAL_DATE, risk_accepted=True)


@contextmanager
def pending_attempt6():
    """Use the normal registry result when no Attempt6 approval SHA is registered."""
    registry, active = smoke._configure_authorizations(
        smoke.RETIRED_AUTHORIZATIONS, smoke.ATTEMPT5_APPROVED_SHA, attempt6_sha=None,
    )
    with mock.patch.multiple(smoke, ATTEMPT6_APPROVED_SHA=None,
                             AUTHORIZATIONS=registry, ACTIVE_AUTHORIZATION=active):
        yield


@contextmanager
def mock_attempt6_activation(path, *, sha=None):
    """Run the real registry checks against a temporary final policy and pin."""
    pinned = smoke.digest(path) if sha is None else sha
    with mock.patch.multiple(smoke, ATTEMPT6_POLICY=path, ATTEMPT6_APPROVED_SHA=pinned):
        registry, active = smoke._configure_authorizations(
            smoke.RETIRED_AUTHORIZATIONS, smoke.ATTEMPT5_APPROVED_SHA, attempt6_sha=pinned,
        )
        with mock.patch.multiple(smoke, AUTHORIZATIONS=registry, ACTIVE_AUTHORIZATION=active):
            yield


class Attempt6PolicyTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory)
        self.final = self.root / 'test-final.json'
        self.options = dict(root=self.root, session=SESSION, default_gpu='L4', default_tpu=None,
                            keep_session=False, exec_timeout=900, allocation_attempts=1,
                            allocation_retry_delay=0, dry_run=False)

    def write_policy(self, policy):
        self.final.write_text(json.dumps(policy), encoding='utf-8')

    @pending_attempt6()
    def test_draft_config_and_pinned_policy_scope(self):
        config = load_toml(CONFIG)
        plan = job.prepare_plan(config)
        policy = plan['authorization_policy']
        self.assertEqual((plan['authorization_id'], plan['run_id'], policy['session']), (AUTH, RUN, SESSION))
        self.assertEqual(config['runtime_smoke'], {'through': 'validate', 'authorization': AUTH})
        self.assertEqual((config['colab']['gpu'], config['run']['job']), ('L4', 'first_divergence_trace'))
        self.assertEqual((policy['gpu'], policy['gpu_device_name']), ('L4', 'NVIDIA L4'))
        self.assertEqual((policy['sae_layer'], policy['dtype']), (5, 'bfloat16'))
        manifest = plan['study_manifest']
        self.assertEqual((policy['model_id'], policy['sae_repo_id']), (manifest['model_id'], manifest['sae_repo_id']))
        self.assertEqual(policy['revisions'], manifest['revisions'])
        self.assertEqual(policy['draft_metadata']['runtime_stages'], list(smoke.STAGES))
        self.assertEqual(plan['authorization_sha256'], smoke.ATTEMPT6_DRAFT_SHA)
        self.assertEqual(plan['authorization_sha256'], smoke.digest(smoke.ATTEMPT6_DRAFT))
        self.assertEqual(plan['authorization_status'], 'pending')
        self.assertIs(plan['allocation_authorized'], False)
        self.assertIs(plan['execution_ready'], False)
        self.assertIsNone(smoke.ACTIVE_AUTHORIZATION)
        with self.assertRaises(ValueError):
            smoke.build_plan('generate', AUTH)
        config['colab']['gpu'] = 'A100'
        with self.assertRaisesRegex(ValueError, 'GPU config'):
            job.prepare_plan(config)

    @pending_attempt6()
    def test_tampered_draft_bytes_rejected_for_planning_and_reconstruction(self):
        altered = self.root / 'altered-draft.json'
        altered.write_bytes(smoke.ATTEMPT6_DRAFT.read_bytes() + b' ')
        with mock.patch.object(smoke, 'ATTEMPT6_DRAFT', altered):
            with self.assertRaisesRegex(ValueError, 'draft SHA mismatch'):
                smoke.build_plan('validate', AUTH)
            with self.assertRaisesRegex(ValueError, 'draft SHA mismatch'):
                approved_fixture()

    @pending_attempt6()
    def test_pending_unregistered_final_blocks_every_execution_entry(self):
        self.write_policy(approved_fixture())
        with mock.patch.object(smoke, 'ATTEMPT6_POLICY', self.final), \
             mock.patch.object(environment, 'verify_validation_cli_environment') as gate, \
             mock.patch.object(launch, 'run_cmd') as remote, \
             mock.patch.object(launch, 'ensure_validation_session_once') as allocate, \
             mock.patch.object(job.subprocess, 'run') as command, \
             mock.patch.object(smoke, 'RuntimeBackend') as backend:
            plan = smoke.build_plan('validate', AUTH)
            self.assertEqual(plan['authorization_sha256'], smoke.ATTEMPT6_DRAFT_SHA)
            with self.assertRaisesRegex(ValueError, 'pending'):
                launch.launch_one(CONFIG, **self.options)
            with self.assertRaisesRegex(ValueError, 'pending'):
                job.run(CONFIG, self.root / 'job')
            with self.assertRaisesRegex(ValueError, 'pending'):
                smoke.main(['--through', 'validate', '--authorization', AUTH,
                            '--output-dir', str(self.root / 'runtime')])
            with self.assertRaisesRegex(ValueError, 'pending'):
                smoke.claim_authorization(plan, self.root / 'claims')
            for operation in (gate, remote, allocate, command, backend):
                operation.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [self.final])

    @pending_attempt6()
    def test_activation_requires_the_real_sha_and_rejects_preinserted_registry_entry(self):
        self.write_policy(approved_fixture())
        registry = dict(smoke.RETIRED_AUTHORIZATIONS)
        registry[AUTH] = (self.final, RUN, smoke.digest(self.final))
        with self.assertRaisesRegex(ValueError, 'pinned final approval'):
            smoke._configure_authorizations(registry, None)
        with self.assertRaisesRegex(ValueError, 'final policy SHA mismatch'):
            with mock_attempt6_activation(self.final, sha='0' * 64):
                self.fail('A wrong SHA opened the active slot')
        with self.assertRaises(FileNotFoundError):
            with mock_attempt6_activation(self.root / 'missing.json', sha='0' * 64):
                self.fail('A missing policy opened the active slot')
        with mock.patch.multiple(smoke, AUTHORIZATIONS=registry, ACTIVE_AUTHORIZATION=AUTH):
            with self.assertRaisesRegex(ValueError, 'SHA is not registered'):
                smoke.build_plan('validate', AUTH)

    def test_valid_final_policy_activates_only_attempt6_and_checks_bytes_on_use(self):
        self.write_policy(approved_fixture())
        with mock_attempt6_activation(self.final):
            plan = job.prepare_plan(load_toml(CONFIG))
            smoke.require_allocation_authorized(plan)
            self.assertEqual(smoke.ACTIVE_AUTHORIZATION, AUTH)
            self.assertEqual(plan['authorization_status'], 'approved')
            self.assertEqual(plan['authorization_sha256'], smoke.digest(self.final))
            self.assertIs(plan['allocation_authorized'], True)
            self.assertIs(plan['execution_ready'], False)
            self.final.write_bytes(self.final.read_bytes() + b' ')
            with self.assertRaisesRegex(ValueError, 'final policy SHA mismatch'):
                smoke.require_allocation_authorized(plan)

    def test_final_policy_integrity_even_with_a_fresh_sha(self):
        fields = [
            (('gpu',), 'A100'), (('gpu_device_name',), 'NVIDIA L4 '),
            (('run_id',), 'other'), (('session',), 'other'), (('job',), 'other'),
            (('expected_generate_calls',), False), (('extra_model_forwards',), 1),
            (('synthetic_hook_module_forwards',), 3), (('exec_timeout_seconds',), 901),
            (('draft_metadata',), {}), (('unrecognized_field',), True),
            *[(('revisions', field), '0' * 40) for field in ('model', 'tokenizer', 'sae')],
            *[(('execution_environment', field), 'changed') for field in (
                'hostname', 'username', 'checkout', 'google-colab-cli', 'google-auth'
            )],
            (('approval_metadata', 'user_approval_date'), '2026-12-07'),
            (('approval_metadata', 'user_approval_date'), '2999-01-01'),
            (('approval_metadata', 'gpu_execution_risk_accepted'), False),
            (('approval_metadata', 'gpu_execution_risk_accepted'), 1),
        ]
        for keys, value in fields:
            with self.subTest(field=keys):
                policy = approved_fixture()
                parent = policy
                for key in keys[:-1]:
                    parent = parent[key]
                parent[keys[-1]] = value
                self.write_policy(policy)
                with self.assertRaises(ValueError):
                    with mock_attempt6_activation(self.final):
                        self.fail('A changed policy opened the active slot')

    def test_duplicate_final_policy_fields_cannot_open_the_active_slot(self):
        approved_json = json.dumps(approved_fixture())
        self.final.write_text(approved_json.replace('"gpu": "L4"', '"gpu": "L4", "gpu": "L4"'),
                              encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'duplicate fields'):
            with mock_attempt6_activation(self.final):
                self.fail('An ambiguous policy opened the active slot')

    def test_all_six_retirements_hold_after_attempt6_activates(self):
        self.write_policy(approved_fixture())
        with mock_attempt6_activation(self.final):
            retired = {*smoke.RETIRED_AUTHORIZATIONS, *smoke.RETIRED_DRAFT_AUTHORIZATIONS}
            self.assertEqual(len(retired), 6)
            with mock.patch.object(environment, 'verify_validation_cli_environment') as gate, \
                 mock.patch.object(launch, 'ensure_validation_session_once') as allocate, \
                 mock.patch.object(launch, 'run_cmd') as remote, \
                 mock.patch.object(job.subprocess, 'run') as command, \
                 mock.patch.object(smoke, 'RuntimeBackend') as backend:
                for authorization in sorted(retired):
                    plan = smoke.build_plan('validate', authorization)
                    self.assertIs(plan['allocation_authorized'], False)
                    policy = plan['authorization_policy']
                    config_name = plan['run_id'].replace('growth019_pinned_', 'growth019_', 1)
                    config = CONFIG.with_name(config_name + '.toml')
                    options = dict(self.options, session=policy.get('session') or 'retired',
                                   default_gpu=policy['gpu'])
                    with self.subTest(authorization=authorization, entry='Launcher'):
                        with self.assertRaisesRegex(ValueError, 'retired'):
                            launch.launch_one(config, **options)
                    with self.subTest(authorization=authorization, entry='Job'):
                        with self.assertRaisesRegex(ValueError, 'retired'):
                            job.run(config, self.root / 'retired-job')
                    with self.subTest(authorization=authorization, entry='Runtime'):
                        with self.assertRaisesRegex(ValueError, 'retired'):
                            smoke.main(['--through', 'validate', '--authorization', authorization,
                                        '--output-dir', str(self.root / 'retired-runtime')])
                    with self.subTest(authorization=authorization, entry='Claim'):
                        with self.assertRaisesRegex(ValueError, 'retired'):
                            smoke.claim_authorization(plan, self.root / 'claims')
                for operation in (gate, allocate, remote, command, backend):
                    operation.assert_not_called()
                self.assertEqual(list(self.root.iterdir()), [self.final])
            previous_draft = self.root / 'retired-attempt5-final.json'
            previous_draft.write_text(json.dumps(
                smoke.expected_attempt5_policy(APPROVAL_DATE, risk_accepted=True)
            ), encoding='utf-8')
            with mock.patch.object(smoke, 'ATTEMPT5_POLICY', previous_draft), \
                 self.assertRaisesRegex(ValueError, 'Attempt5 draft retired'):
                smoke._configure_authorizations(smoke.RETIRED_AUTHORIZATIONS, smoke.digest(previous_draft),
                                                attempt6_sha=smoke.digest(self.final))
        self.assertFalse((self.root / 'claims').exists())

    def test_gpu_and_timeout_options_cannot_claim_or_reach_colab(self):
        self.write_policy(approved_fixture())
        with mock_attempt6_activation(self.final), \
             mock.patch.object(environment, 'verify_validation_cli_environment') as gate, \
             mock.patch.object(smoke, 'claim_authorization') as claim, \
             mock.patch.object(launch, 'ensure_validation_session_once') as allocate, \
             mock.patch.object(launch, 'run_cmd') as remote:
            for key, value in (('default_gpu', 'A100'), ('default_gpu', 'H100'), ('default_gpu', 'l4'),
                               ('exec_timeout', 901),
                               ('default_tpu', 'v5e'), ('session', 'other'), ('keep_session', True),
                               ('allocation_attempts', 2), ('allocation_retry_delay', 1)):
                with self.subTest(option=key, value=value), self.assertRaises(ValueError):
                    launch.launch_one(CONFIG, **dict(self.options, **{key: value}))
            for operation in (gate, claim, allocate, remote):
                operation.assert_not_called()
        self.assertFalse((self.root / 'results').exists())

    def test_forged_plan_cannot_reach_the_environment_gate(self):
        self.write_policy(approved_fixture())
        with mock_attempt6_activation(self.final), \
             mock.patch.object(environment, 'verify_validation_cli_environment') as gate, \
             mock.patch.object(smoke, 'claim_authorization') as claim:
            plan = smoke.build_plan('validate', AUTH)
            plan['authorization_policy']['gpu'] = 'A100'
            with self.assertRaisesRegex(ValueError, 'authorization_policy mismatch'):
                self.launch_once(plan, self.root)
            gate.assert_not_called()
            claim.assert_not_called()

    def launch_once(self, plan, root, *, exec_timeout=900):
        return launch.launch_validation_once(
            prepared=plan, root=root, session=SESSION, gpu='L4', local_run_dir=self.root,
            local_config=None, remote_config_path=None, remote_source_archive=None,
            bootstrap=None, exec_timeout=exec_timeout, remote_output_root=None, name=None,
        )

    def test_real_environment_gate_blocks_wsl_identity_and_cli_failures_before_claim(self):
        self.write_policy(approved_fixture())
        install = self.root / 'colab'
        install.write_text('#!' + environment.PYTHON + '\n', encoding='utf-8')
        with mock_attempt6_activation(self.final):
            plan = smoke.build_plan('validate', AUTH)
            required = plan['authorization_policy']['execution_environment']
            checkout = Path(required['checkout'])
            for field, error in (
                ('kernel', 'user WSL'), ('distro', 'user WSL'), ('hostname', 'hostname'),
                ('username', 'username'), ('checkout', 'checkout or launcher root'),
                ('cli_path', 'CLI path'), ('version', 'transport differs'), ('fingerprint', 'transport differs'),
            ):
                with self.subTest(field=field):
                    wsl = {} if field == 'distro' else {'WSL_DISTRO_NAME': 'test'}
                    report = {'versions': dict(environment.VERSIONS), 'files': dict(environment.FINGERPRINTS)}
                    if field == 'version':
                        report['versions']['google-auth'] = '0.0'
                    if field == 'fingerprint':
                        report['files']['colab_cli/client.py'] = '0' * 64
                    with mock.patch.object(environment, 'ROOT', checkout), \
                         mock.patch.object(environment, 'CLI', install), \
                         mock.patch.dict(environment.os.environ, wsl, clear=True), \
                         mock.patch.object(environment.platform, 'release', return_value=(
                             'linux' if field == 'kernel' else 'microsoft-WSL2')), \
                         mock.patch.object(environment.socket, 'gethostname', return_value=(
                             'other' if field == 'hostname' else required['hostname'])), \
                         mock.patch.object(environment.pwd, 'getpwuid', return_value=SimpleNamespace(
                             pw_name='other' if field == 'username' else required['username'])), \
                         mock.patch.object(environment.shutil, 'which', return_value=(
                             '/usr/bin/colab' if field == 'cli_path' else str(install))), \
                         mock.patch.object(environment.subprocess, 'run', return_value=SimpleNamespace(
                             stdout=json.dumps(report))) as probe, \
                         mock.patch.object(smoke, 'claim_authorization') as claim, \
                         mock.patch.object(launch, 'ensure_validation_session_once') as allocate, \
                         mock.patch.object(launch, 'run_cmd') as remote:
                        with self.assertRaisesRegex(ValueError, error):
                            self.launch_once(plan, self.root if field == 'checkout' else checkout)
                        for operation in (claim, allocate, remote):
                            operation.assert_not_called()
                        self.assertEqual(probe.call_count, int(field in ('version', 'fingerprint')))

    def test_activated_validation_has_five_stages_and_zero_generation(self):
        self.write_policy(approved_fixture())
        with mock_attempt6_activation(self.final):
            plan = smoke.build_plan('validate', AUTH)
            backend = FakeBackend(plan)
            state = smoke.execute_stages(plan, backend, self.root / 'run')
            self.assertEqual(backend.events, list(smoke.STAGES))
            self.assertEqual((state['actual_generate_attempts'], state['extra_model_forwards'],
                              state['synthetic_hook_module_forwards']), (0, 0, 2))
            self.assertTrue((self.root / 'run/runtime_validation.json').is_file())
            self.assertFalse((self.root / 'run/actual_first_divergence.json').exists())
            self.assertEqual(state['authorization_id'], AUTH)

    def test_runtime_executes_only_five_stages_without_local_gate(self):
        self.write_policy(approved_fixture())
        with mock_attempt6_activation(self.final):
            plan = smoke.build_plan('validate', AUTH)
            smoke.require_allocation_authorized(plan)
            backend = FakeBackend(plan)
            real_claim = smoke.claim_authorization

            def isolated_claim(plan, directory, **context):
                relative = directory.relative_to(smoke.ROOT)
                self.assertEqual(relative, Path('results/.runtime_authorization_claims'))
                return real_claim(plan, self.root / relative, **context)

            with mock.patch.object(smoke, 'claim_authorization', side_effect=isolated_claim), \
                 mock.patch.object(smoke, 'RuntimeBackend', return_value=backend), \
                 mock.patch.object(environment, 'verify_validation_cli_environment') as gate:
                smoke.main(['--through', 'validate', '--authorization', AUTH,
                            '--output-dir', str(self.root / 'validation')])
                gate.assert_not_called()
            state = json.loads((self.root / 'validation/runtime_validation.json').read_text())
            self.assertEqual(backend.events, list(smoke.STAGES))
            self.assertEqual((state['actual_generate_attempts'], state['extra_model_forwards'],
                              state['synthetic_hook_module_forwards']), (0, 0, 2))
            self.assertTrue((self.root / f'results/.runtime_authorization_claims/{AUTH}.json').is_file())
            self.assertFalse((self.root / 'results/.authorization_claims').exists())

    def test_claim_rejects_symlink_without_touching_its_target(self):
        self.write_policy(approved_fixture())
        target = self.root / 'target'
        target.mkdir()
        ledger = self.root / 'linked-ledger'
        ledger.symlink_to(target, target_is_directory=True)
        with mock_attempt6_activation(self.final):
            plan = smoke.build_plan('validate', AUTH)
            with self.assertRaisesRegex(FileExistsError, 'symlink'):
                smoke.claim_authorization(plan, ledger)
        self.assertEqual(list(target.iterdir()), [])

    def test_launcher_gate_failure_cannot_claim_or_allocate(self):
        self.write_policy(approved_fixture())
        with mock_attempt6_activation(self.final), \
             mock.patch.object(environment, 'verify_validation_cli_environment',
                               side_effect=ValueError('test environment drift')) as gate, \
             mock.patch.object(smoke, 'claim_authorization') as claim, \
             mock.patch.object(launch, 'ensure_validation_session_once') as allocate, \
             mock.patch.object(launch, 'run_cmd') as remote:
            plan = smoke.build_plan('validate', AUTH)
            with self.assertRaisesRegex(ValueError, 'test environment drift'):
                self.launch_once(plan, self.root)
            gate.assert_called_once_with(plan['authorization_policy'], self.root)
            for operation in (claim, allocate, remote):
                operation.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [self.final])

    def assert_timeout_rejected_before_side_effects(self, timeout):
        self.write_policy(approved_fixture())
        with mock_attempt6_activation(self.final), \
             mock.patch.object(environment, 'verify_validation_cli_environment',
                               wraps=environment.verify_validation_cli_environment) as gate, \
             mock.patch.object(smoke, 'claim_authorization') as claim, \
             mock.patch.object(launch, 'ensure_validation_session_once') as allocate, \
             mock.patch.object(launch, 'run_cmd') as remote, \
             mock.patch.object(launch.subprocess, 'run') as subprocess_run:
            plan = smoke.build_plan('validate', AUTH)
            with self.assertRaisesRegex(ValueError, 'positive, finite execution timeout'):
                self.launch_once(plan, self.root, exec_timeout=timeout)
            for operation in (gate, claim, allocate, remote, subprocess_run):
                operation.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [self.final])

    def test_launcher_rejects_infinite_exec_timeout(self):
        self.assert_timeout_rejected_before_side_effects(float('inf'))

    def test_launcher_rejects_nan_exec_timeout(self):
        self.assert_timeout_rejected_before_side_effects(float('nan'))

    def test_launcher_rejects_zero_exec_timeout(self):
        self.assert_timeout_rejected_before_side_effects(0)

    def test_launcher_rejects_negative_exec_timeout(self):
        self.assert_timeout_rejected_before_side_effects(-1)

    def assert_environment_rejected_before_host_lookup(self, field, message):
        self.write_policy(approved_fixture())
        with mock_attempt6_activation(self.final):
            plan = smoke.build_plan('validate', AUTH)
            smoke.require_allocation_authorized(plan)
            # Probe the Gate directly for invalid policy inputs that the registry itself rejects.
            policy = dict(plan['authorization_policy'])
            if field == 'actor':
                policy['execution_actor'] = 'codex'
            if field == 'environment':
                del policy['execution_environment']
            wsl = {} if field == 'distro' else {'WSL_DISTRO_NAME': 'test'}
            with mock.patch.dict(environment.os.environ, wsl, clear=True), \
                 mock.patch.object(environment.platform, 'release', return_value=(
                     'linux' if field == 'kernel' else 'microsoft-WSL2')), \
                 mock.patch.object(environment.socket, 'gethostname') as hostname, \
                 mock.patch.object(environment.subprocess, 'run') as probe:
                with self.assertRaisesRegex(ValueError, message):
                    environment.verify_validation_cli_environment(policy, self.root)
                hostname.assert_not_called()
                probe.assert_not_called()

    def test_gate_rejects_non_wsl_kernel(self):
        self.assert_environment_rejected_before_host_lookup('kernel', 'approved user WSL environment')

    def test_gate_rejects_missing_wsl_distro_name(self):
        self.assert_environment_rejected_before_host_lookup('distro', 'approved user WSL environment')

    def test_gate_rejects_non_user_wsl_actor(self):
        self.assert_environment_rejected_before_host_lookup('actor', 'no supported local execution environment')

    def test_gate_rejects_missing_execution_environment(self):
        self.assert_environment_rejected_before_host_lookup('environment', 'no supported local execution environment')
