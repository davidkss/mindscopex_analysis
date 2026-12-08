"""CPU-only coverage of the CUDA and native BF16 gate before file downloads."""

from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import tempfile
import unittest
from unittest import mock

from experiments import runtime_smoke as smoke
from test_validation_attempt6 import approved_fixture, mock_attempt6_activation


class RuntimeHardwareValidationTests(unittest.TestCase):
    def setUp(self):
        self.cuda = mock.Mock()
        self.cuda.is_available.return_value = True
        self.cuda.get_device_name.return_value = 'NVIDIA L4'
        self.cuda.get_device_capability.return_value = (8, 9)
        self.cuda.device.return_value = nullcontext()
        self.cuda.is_bf16_supported.return_value = True
        self.hub = mock.Mock()
        self.hub.try_to_load_from_cache.return_value = None
        self.enterContext(mock.patch.dict(sys.modules, {
            'torch': SimpleNamespace(cuda=self.cuda, __version__='mock', version=SimpleNamespace(cuda='mock')),
            'transformers': SimpleNamespace(__version__='mock'),
            'huggingface_hub': self.hub,
        }))
        self.backend = smoke.RuntimeBackend.__new__(smoke.RuntimeBackend)
        self.backend.plan = {'authorization_policy': {'gpu': 'L4'}}
        self.backend.file_records = {}
        self.backend.snapshots = {}

    def assert_rejected_before_download(self, reason):
        with self.assertRaisesRegex(RuntimeError, reason):
            self.backend.files()
        self.hub.hf_hub_download.assert_not_called()
        self.hub.try_to_load_from_cache.assert_not_called()

    def test_native_l4_validates_hardware_before_downloading(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            filenames = {'model': 'config.json', 'tokenizer': 'tokenizer.json', 'sae': 'layer5.sae.pt'}
            queries = {}
            self.backend.revisions = {}
            checks = [
                mock.call.is_available(),
                mock.call.get_device_name(0),
                mock.call.get_device_capability(0),
                mock.call.device(0),
                mock.call.is_bf16_supported(including_emulation=False),
            ]

            for role, filename in filenames.items():
                self.backend.revisions[role] = f'{role}-mock-revision'
                snapshot = root / self.backend.revisions[role]
                snapshot.mkdir()
                payload = role.encode()
                (snapshot / filename).write_bytes(payload)
                queries[role] = {'repo_id': role, 'files': [
                    {'rfilename': filename, 'size': len(payload), 'lfs': {'sha256': sha256(payload).hexdigest()}},
                ]}
            self.backend.metadata = {'queries': queries}

            def fetch(*, repo_id, filename, revision):
                self.assertEqual(self.cuda.mock_calls, checks)
                self.assertEqual(revision, self.backend.revisions[repo_id])
                return str(root / revision / filename)

            self.hub.hf_hub_download.side_effect = fetch
            result = self.backend.files()
            self.assertEqual(result['policy_gpu'], 'L4')
            self.assertEqual(result['gpu'], 'NVIDIA L4')
            self.assertEqual(result['environment']['torch'], 'mock')
            self.assertEqual(result['cuda_capability'], [8, 9])
            self.assertIs(result['native_bf16'], True)
            self.assertEqual(set(result['files']), set(filenames))
            self.assertEqual(self.hub.hf_hub_download.call_count, 3)

    def test_cuda_unavailable_stops_before_device_query(self):
        self.cuda.is_available.return_value = False
        self.assert_rejected_before_download('CUDA is required')
        self.cuda.get_device_name.assert_not_called()

    def test_wrong_gpu_stops_before_capability_query(self):
        for name in ('NVIDIA L40', 'NVIDIA L40S', 'NVIDIA A100-SXM4-40GB', 'NVIDIA T4',
                     'NVIDIA H100', 'NVIDIA L4 ', 'nvidia l4', 'L4', 'unknown adapter'):
            with self.subTest(gpu=name):
                self.cuda.get_device_name.return_value = name
                self.assert_rejected_before_download('GPU mismatch')
                self.cuda.get_device_capability.assert_not_called()

    def test_unknown_gpu_policy_stops_before_capability_query(self):
        self.backend.plan['authorization_policy']['gpu'] = 'H100'
        self.cuda.get_device_name.return_value = 'NVIDIA H100'
        self.assert_rejected_before_download('Unsupported validation GPU policy')
        self.cuda.get_device_capability.assert_not_called()

    def test_capability_too_low_stops_before_bf16_query(self):
        for capability in ((7, 5), (8, 0), (8, 6), (9, 0), (8, 90)):
            with self.subTest(capability=capability):
                self.cuda.get_device_capability.return_value = capability
                self.assert_rejected_before_download(r'CUDA capability mismatch for L4: expected \(8, 9\)')
                self.cuda.device.assert_not_called()
                self.cuda.is_bf16_supported.assert_not_called()

    def test_l4_capability_rejection_stops_all_later_runtime_stages(self):
        self.cuda.get_device_capability.return_value = (8, 6)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            final = root / 'test-final.json'
            final.write_text(json.dumps(approved_fixture()), encoding='utf-8')
            with mock_attempt6_activation(final):
                plan = smoke.build_plan('validate', smoke.ATTEMPT6_AUTHORIZATION)
                backend = smoke.RuntimeBackend(plan)
                later_stages = {name: mock.Mock() for name in smoke.STAGES[1:]}
                with mock.patch.multiple(backend, **later_stages), \
                     self.assertRaisesRegex(RuntimeError, 'CUDA capability mismatch for L4'):
                    smoke.execute_stages(plan, backend, root / 'run')
                state = json.loads((root / 'run/runtime_status.json').read_text())
                self.assertEqual((state['status'], state['failed_stage']), ('failed', 'files'))
                self.assertEqual(state['stages'], [])
                for stage in later_stages.values():
                    stage.assert_not_called()
        self.cuda.is_bf16_supported.assert_not_called()
        self.hub.hf_hub_download.assert_not_called()
        self.hub.try_to_load_from_cache.assert_not_called()

    def test_native_bf16_unsupported_stops_before_download(self):
        self.cuda.is_bf16_supported.return_value = False
        self.assert_rejected_before_download('Native BF16 support is required')

    def test_emulation_only_stops_before_download(self):
        self.cuda.is_bf16_supported.side_effect = lambda including_emulation=True: including_emulation
        self.assert_rejected_before_download('Native BF16 support is required')
        self.cuda.is_bf16_supported.assert_called_once_with(including_emulation=False)

    def test_missing_bf16_api_stops_before_download(self):
        del self.cuda.is_bf16_supported
        self.assert_rejected_before_download('Native BF16 support could not be verified')

    def test_bf16_api_without_native_only_option_stops_before_download(self):
        self.cuda.is_bf16_supported = lambda: True
        self.assert_rejected_before_download('Native BF16 support could not be verified')

    def test_metrics_record_memory_for_the_verified_device(self):
        self.backend.torch = SimpleNamespace(cuda=self.cuda)
        self.cuda.mem_get_info.return_value = (800, 1000)
        self.cuda.memory_allocated.return_value = 120
        self.cuda.memory_reserved.return_value = 150
        self.cuda.max_memory_allocated.return_value = 170
        self.cuda.max_memory_reserved.return_value = 190
        metrics = self.backend.metrics()
        self.assertEqual((metrics['gpu'], metrics['device_free_bytes'], metrics['device_total_bytes']),
                         ('NVIDIA L4', 800, 1000))
        self.assertEqual((metrics['peak_allocated_bytes'], metrics['peak_reserved_bytes']), (170, 190))
        self.cuda.mem_get_info.assert_called_once_with(0)
        self.cuda.max_memory_allocated.assert_called_once_with(0)
