"""Attempt5 policy and local environment tests with isolated approvals and ledgers."""

import copy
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

AUTH = smoke.ATTEMPT5_AUTHORIZATION
CONFIG = smoke.ROOT / 'experiments/configs/growth019_validation_only_20261208_attempt5_2b.toml'
SESSION = 'mindscopex-valonly-20261208-a5'
APPROVAL_DATE = '2026-12-08'


class Attempt5PolicyTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(tmp)
        self.final = self.root / 'mock-final.json'
        registry, active = smoke._configure_authorizations(smoke.RETIRED_AUTHORIZATIONS, None)
        self.enterContext(mock.patch.multiple(smoke, AUTHORIZATIONS=registry, ACTIVE_AUTHORIZATION=active))
        self.options = dict(root=self.root, session=SESSION, keep_session=False,
                            default_gpu='A100', default_tpu=None, exec_timeout=900,
                            allocation_attempts=1, allocation_retry_delay=0, dry_run=False)

    def policy(self):
        return smoke.expected_attempt5_policy(APPROVAL_DATE, risk_accepted=True)

    def write_policy(self, policy):
        self.final.write_text(json.dumps(policy), encoding='utf-8')

    def assert_inactive(self, authorization, config, error):
        plan = smoke.build_plan('validate', authorization)
        options = dict(self.options, session=plan['authorization_policy'].get('session') or SESSION)
        self.assertIs(plan['allocation_authorized'], False)
        with mock.patch.object(environment, 'verify_validation_cli_environment') as gate, \
             mock.patch.object(launch, 'ensure_validation_session_once') as allocate, \
             mock.patch.object(job.subprocess, 'run') as command, \
             mock.patch.object(smoke, 'RuntimeBackend') as backend:
            with self.assertRaisesRegex(ValueError, error):
                launch.launch_one(config, **options)
            with self.assertRaisesRegex(ValueError, error):
                job.run(config, self.root / 'job')
            with self.assertRaisesRegex(ValueError, error):
                smoke.main(['--through', 'validate', '--authorization', authorization,
                            '--output-dir', str(self.root / 'runtime')])
            with self.assertRaisesRegex(ValueError, error):
                smoke.claim_authorization(plan, self.root / 'claims')
            gate.assert_not_called()
            allocate.assert_not_called()
            command.assert_not_called()
            backend.assert_not_called()
        self.assertFalse((self.root / 'claims').exists())
        self.assertFalse((self.root / 'results').exists())
        self.assertFalse((self.root / 'job').exists())
        self.assertFalse((self.root / 'runtime').exists())

    def test_retired_draft_ignores_unregistered_final_and_blocks_execution(self):
        self.assertNotIn(AUTH, smoke.AUTHORIZATIONS)
        self.assertIsNone(smoke.ACTIVE_AUTHORIZATION)
        self.write_policy(self.policy())
        with mock.patch.object(smoke, 'ATTEMPT5_POLICY', self.final):
            plan = job.prepare_plan(load_toml(CONFIG))
            self.assertEqual(plan['authorization_status'], 'retired')
            self.assertEqual(plan['authorization_policy']['authorization_status'], 'pending')
            self.assertIs(plan['execution_ready'], False)
            self.assertEqual(plan['authorization_sha256'], smoke.digest(smoke.ATTEMPT5_DRAFT))
            self.assertEqual(plan['measurements'], [])
            self.assertEqual(plan['authorization_policy']['revisions'],
                             plan['study_manifest']['revisions'])
            self.assertEqual(plan['authorization_policy']['draft_metadata']['runtime_stages'],
                             list(smoke.STAGES))
            self.assert_inactive(AUTH, CONFIG, 'draft retired')

    def test_retired_final_policies_are_still_blocked(self):
        for auth, (_, run_id, _) in smoke.RETIRED_AUTHORIZATIONS.items():
            with self.subTest(authorization=auth):
                config = CONFIG.with_name(run_id.replace('growth019_pinned_', 'growth019_', 1) + '.toml')
                self.assert_inactive(auth, config, 'retired')

    def test_pending_draft_tampering_and_generate_or_custom_policy_rejected(self):
        altered = self.root / 'mock-draft.json'
        altered.write_bytes(smoke.ATTEMPT5_DRAFT.read_bytes() + b' ')
        with mock.patch.object(smoke, 'ATTEMPT5_DRAFT', altered):
            with self.assertRaisesRegex(ValueError, 'draft SHA mismatch'):
                smoke.build_plan('validate', AUTH)
        with self.assertRaises(ValueError):
            smoke.build_plan('generate', AUTH)
        config = load_toml(CONFIG)
        config['runtime_smoke']['policy'] = str(altered)
        with self.assertRaisesRegex(ValueError, 'Only explicit CPU draft'):
            job.prepare_plan(config)

    def test_valid_attempt5_final_file_and_sha_cannot_register(self):
        self.write_policy(self.policy())
        final_sha = smoke.digest(self.final)
        forged_registry = dict(smoke.RETIRED_AUTHORIZATIONS)
        forged_registry[AUTH] = (self.final, smoke.ATTEMPT5_RUN_ID, final_sha)
        with mock.patch.multiple(smoke, ATTEMPT5_POLICY=self.final, ATTEMPT5_APPROVED_SHA=final_sha):
            with self.assertRaisesRegex(ValueError, 'registration is forbidden'):
                smoke._configure_authorizations(smoke.RETIRED_AUTHORIZATIONS, smoke.ATTEMPT5_APPROVED_SHA)
            with self.assertRaisesRegex(ValueError, 'registration is forbidden'):
                smoke._configure_authorizations(forged_registry, None)
        self.assertNotIn(AUTH, smoke.AUTHORIZATIONS)
        self.assertIsNone(smoke.ACTIVE_AUTHORIZATION)

    def test_approval_date_and_explicit_risk_acceptance(self):
        for value in (None, '2026-12-07', '20261208', '2026-12-99', '2999-12-08'):
            with self.subTest(date=value), self.assertRaises(ValueError):
                smoke.expected_attempt5_policy(value, risk_accepted=True)
        for value in (False, None, 1, 'accepted'):
            with self.subTest(accepted=value), self.assertRaises(ValueError):
                smoke.expected_attempt5_policy(APPROVAL_DATE, risk_accepted=value)

    def test_forced_active_slot_cannot_run_attempt5(self):
        policy = self.policy()
        self.write_policy(policy)
        final_sha = smoke.digest(self.final)
        registry = dict(smoke.RETIRED_AUTHORIZATIONS)
        registry[AUTH] = (self.final, smoke.ATTEMPT5_RUN_ID, final_sha)
        with mock.patch.multiple(smoke, AUTHORIZATIONS=registry, ACTIVE_AUTHORIZATION=AUTH,
                                 ATTEMPT5_POLICY=self.final, ATTEMPT5_APPROVED_SHA=final_sha):
            self.assert_inactive(AUTH, CONFIG, 'draft retired')
            forged_plan = dict(smoke.build_plan('validate', AUTH),
                               authorization_status='approved', authorization_sha256=final_sha,
                               authorization_policy=policy, allocation_authorized=True)
            with self.assertRaisesRegex(ValueError, 'draft retired'):
                smoke.claim_authorization(forged_plan, self.root / 'claims')
            self.assertEqual(list(self.root.iterdir()), [self.final])


class Attempt5EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads(smoke.ATTEMPT5_DRAFT.read_text())
        self.root = Path(self.policy['execution_environment']['checkout'])
        self.enterContext(mock.patch.object(environment, 'ROOT', self.root))
        self.enterContext(mock.patch.object(environment.platform, 'release', return_value='microsoft-WSL2'))
        self.enterContext(mock.patch.dict(environment.os.environ, {
            'WSL_DISTRO_NAME': 'test', 'HOSTNAME': 'SKCC23N00315', 'USER': 'davidkss',
        }, clear=True))
        self.hostname = self.enterContext(mock.patch.object(environment.socket, 'gethostname',
                                                            return_value='SKCC23N00315'))
        self.euid = self.enterContext(mock.patch.object(environment.os, 'geteuid', return_value=1234))
        self.username = self.enterContext(mock.patch.object(environment.pwd, 'getpwuid',
                                                            return_value=SimpleNamespace(pw_name='davidkss')))

    def assert_gate_rejected_before_side_effects(self, policy, message):
        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(environment.shutil, 'which') as lookup, \
             mock.patch.object(environment.subprocess, 'run') as subprocess_run, \
             mock.patch.object(smoke, 'claim_authorization') as claim, \
             mock.patch.object(launch, 'ensure_validation_session_once') as allocate, \
             mock.patch.object(launch, 'run_cmd') as remote:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, message):
                environment.verify_validation_cli_environment(policy, root)
            lookup.assert_not_called()
            subprocess_run.assert_not_called()
            claim.assert_not_called()
            allocate.assert_not_called()
            remote.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def test_gate_rejects_non_wsl_kernel(self):
        with mock.patch.object(environment.platform, 'release', return_value='6.8.0-generic'):
            self.assert_gate_rejected_before_side_effects(self.policy, 'approved user WSL environment')

    def test_gate_rejects_missing_wsl_distro_name(self):
        with mock.patch.dict(environment.os.environ, {'USER': 'davidkss'}, clear=True):
            self.assert_gate_rejected_before_side_effects(self.policy, 'approved user WSL environment')

    def test_gate_rejects_non_user_wsl_actor(self):
        policy = dict(self.policy, execution_actor='codex')
        self.assert_gate_rejected_before_side_effects(policy, 'no supported local execution environment')

    def test_gate_rejects_missing_execution_environment(self):
        policy = dict(self.policy)
        del policy['execution_environment']
        self.assert_gate_rejected_before_side_effects(policy, 'no supported local execution environment')

    def test_os_identity_and_both_checkout_paths(self):
        environment.verify_validation_execution_environment(self.policy, self.root)
        self.euid.assert_called_once_with()
        self.username.assert_called_once_with(1234)
        with mock.patch.object(environment.socket, 'gethostname', return_value='other'):
            with self.assertRaisesRegex(ValueError, 'hostname'):
                environment.verify_validation_execution_environment(self.policy, self.root)
        with mock.patch.object(environment.pwd, 'getpwuid', return_value=SimpleNamespace(pw_name='other')):
            with self.assertRaisesRegex(ValueError, 'username'):
                environment.verify_validation_execution_environment(self.policy, self.root)
        with self.assertRaisesRegex(ValueError, 'launcher root'):
            environment.verify_validation_execution_environment(self.policy, Path('/other/checkout'))
        with mock.patch.object(environment, 'ROOT', Path('/other/checkout')):
            with self.assertRaisesRegex(ValueError, 'checkout'):
                environment.verify_validation_execution_environment(self.policy, Path('/other/checkout'))

    def test_cli_path_interpreter_version_transport_and_fingerprint(self):
        identity = {'versions': environment.VERSIONS, 'files': environment.FINGERPRINTS}
        with mock.patch.object(Path, 'open', mock.mock_open(read_data='#!' + environment.PYTHON)) as read, \
             mock.patch.object(environment.shutil, 'which', return_value=str(environment.CLI)) as which, \
             mock.patch.object(environment.subprocess, 'run') as probe:
            probe.return_value = SimpleNamespace(stdout=json.dumps(identity))
            environment.verify_validation_cli_environment(self.policy, self.root)
            probe.assert_called_once()
            which.return_value = '/other/colab'
            with self.assertRaisesRegex(ValueError, 'CLI path'):
                environment.verify_validation_cli_environment(self.policy, self.root)
            which.return_value = str(environment.CLI)
            read.return_value.readline.return_value = '#!/usr/bin/python3'
            with self.assertRaisesRegex(ValueError, 'CLI interpreter'):
                environment.verify_validation_cli_environment(self.policy, self.root)
            read.return_value.readline.return_value = '#!' + environment.PYTHON
            for group, key in [('versions', 'google-colab-cli'), ('versions', 'google-auth'),
                               ('files', 'google/auth/transport/requests.py')]:
                with self.subTest(group=group, key=key):
                    changed = copy.deepcopy(identity)
                    changed[group][key] = 'altered'
                    probe.return_value = SimpleNamespace(stdout=json.dumps(changed))
                    with self.assertRaisesRegex(ValueError, 'differs from preflight'):
                        environment.verify_validation_cli_environment(self.policy, self.root)
