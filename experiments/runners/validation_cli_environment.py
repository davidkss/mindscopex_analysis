"""Read-only, offline environment gate for the local Validation-only launcher."""
import json
import os
import platform
import pwd
import shutil
import socket
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = Path('/home/davidkss/.local/bin/colab')
PYTHON = '/home/davidkss/.local/share/uv/tools/google-colab-cli/bin/python'
FINGERPRINTS = {
    'colab_cli/client.py': '7081d2c9decbc9a4cafb4ab89202c7e7a644f72bd74a7e846bffce5344839a06',
    'colab_cli/auth.py': '0bef52f554d75a277b91eef897ccaf0c54d5e2e6535c2b00257a6daba242e009',
    'google/auth/transport/requests.py':
        'eae46f3e87edce8ff85fb533316dcce7c4ac9cc36e27650a55cbf83b9c91bc86',
    'requests/adapters.py': '647eabd4453de232aa40b55ff033d6f19778910b7e7069c51fdf63076fc77493',
    'requests/sessions.py': '96fbb30bbbf06a59a5268d13b57885149756aa3f31695b5c15e41dd7bb2f67a6',
    'urllib3/util/retry.py': '0fdc26b67d1ecc42b0cab3972f20bb07284d783f4dc318394fe8b99098c42925',
}
VERSIONS = {'google-colab-cli': '0.7.5', 'requests': '2.34.2',
            'google-auth': '2.62.1', 'urllib3': '2.8.0'}


def verify_validation_execution_environment(policy, root):
    """Check the actual WSL identity and repository against the approved policy."""
    if 'microsoft' not in platform.release().lower() or not os.environ.get('WSL_DISTRO_NAME'):
        raise ValueError('Validation allocation requires the approved user WSL environment')
    environment = policy.get('execution_environment')
    if policy.get('execution_actor') != 'user_wsl' or not isinstance(environment, dict):
        raise ValueError('Validation policy has no supported local execution environment')
    if socket.gethostname() != environment.get('hostname'):
        raise ValueError('Validation hostname differs from the approved policy')
    if pwd.getpwuid(os.geteuid()).pw_name != environment.get('username'):
        raise ValueError('Validation effective username differs from the approved policy')
    if str(ROOT) != environment.get('checkout') or Path(root).resolve() != ROOT:
        raise ValueError('Validation checkout or launcher root differs from the approved policy')
    if environment.get('google-colab-cli') != VERSIONS['google-colab-cli']:
        raise ValueError('Validation policy does not specify the supported CLI version')


def verify_validation_cli_environment(policy, root):
    """Check the host before probing installed CLI files, with no CLI or network calls."""
    verify_validation_execution_environment(policy, root)
    if shutil.which('colab') != str(CLI):
        raise ValueError('Validation CLI path differs from preflight')
    with CLI.open() as entrypoint:
        if entrypoint.readline().rstrip('\n') != '#!' + PYTHON:
            raise ValueError('Validation CLI interpreter differs from preflight')
    if os.environ.get('PYTHONPATH') or os.environ.get('PYTHONHOME'):
        raise ValueError('Validation refuses Python import overrides')
    for key in ('REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE'):
        value = os.environ.get(key)
        if value and not Path(value).is_file():
            raise ValueError('Validation CA bundle is unavailable')
    # Match normal entrypoint site resolution, but import only standard-library metadata.
    names = repr(list(VERSIONS))
    paths = repr(list(FINGERPRINTS))
    probe = '''import hashlib, importlib.metadata as m, json
from pathlib import Path
root = Path(m.distribution('google-colab-cli').locate_file(''))
versions = {name:m.version(name) for name in NAMES}
files = {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in PATHS}
print(json.dumps({'versions':versions, 'files':files}))
'''.replace('NAMES', names).replace('PATHS', paths)
    result = subprocess.run([PYTHON, '-B', '-c', probe], cwd=CLI.parent, check=True,
                            capture_output=True, text=True)
    if json.loads(result.stdout) != {'versions': VERSIONS, 'files': FINGERPRINTS}:
        raise ValueError('Validation installed CLI/transport differs from preflight')


# Use the pinned CLI interpreter and its actual model. SettingsStore.load would
# take a lock and convert a validation failure into Settings() with updates on.
_BASELINE_SETTINGS_PROBE = '''
import json
import os
from pathlib import Path
import sys

def read_only(event, args):
    if event == "open":
        flags = args[2]
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            raise PermissionError("CLI settings probe is read-only")
    if event.startswith(("os.", "socket.", "subprocess.")) and event not in (
        "os.listdir", "os.scandir",
    ):
        raise PermissionError("CLI settings probe cannot perform external operations")

sys.addaudithook(read_only)
version = f"python{sys.version_info.major}.{sys.version_info.minor}"
sys.path.append(str(Path(sys.executable).parent.parent / "lib" / version / "site-packages"))
from colab_cli.state import Settings

try:
    value = Settings.model_validate(json.load(sys.stdin))
except Exception:
    raise SystemExit(1) from None
raise SystemExit(0 if value.enable_update_check is False else 1)
'''


def require_baseline_update_check_disabled(settings_path=None):
    """Require an explicit false that survives the installed CLI's model validation."""
    path = Path.home() / ".config/colab-cli/settings.json" if settings_path is None else settings_path
    from experiments.growth019_baseline_policy import file_bytes, strict_json

    data = file_bytes(path)
    settings = strict_json(data)
    if settings.get("enable_update_check") is not False:
        raise ValueError("Set enable_update_check to false in Colab CLI settings before Baseline execution")
    try:
        result = subprocess.run([PYTHON, "-I", "-S", "-B", "-c", _BASELINE_SETTINGS_PROBE],
                                input=data, capture_output=True, timeout=15, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError("Colab CLI settings validation unavailable") from error
    if result.returncode != 0:
        raise ValueError("Colab CLI settings rejected by installed schema")
