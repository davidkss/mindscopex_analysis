# Attempt5 A100 Runtime Validation-only 실행 가이드

**승인 PENDING · 실제 GPU NO-GO.** 회사 WSL에서 고정 Revision의 파일과 SHA, Production
Processor, Qwen Model, Layer 5 SAE, CUDA Synthetic Hook을 차례대로 검증하기 위한 준비다.
Synthetic Hook 결과의 범위는 합성 입력에서의 Hook 동작이며 Growth019 행동이나 실제 Qwen
Layer 5 개입의 인과 효과는 별도 실험 대상이다.

| 항목 | 고정 값 |
|---|---|
| Authorization ID | `validation-only-20261208-attempt5` |
| Run ID | `growth019_pinned_validation_only_20261208_attempt5_2b` |
| Session ID | `mindscopex-valonly-20261208-a5` |
| Draft SHA-256 | `20d2e3fa184a3cff33c930957253737d42a7c713bdeba575fe98798bbd885260` |
| 실행 주체 | 회사 PC `SKCC23N00315`의 WSL 유효 사용자 `davidkss` |
| 단일 checkout | `/home/davidkss/ai/mindscopex_analysis` |
| 모델과 Tokenizer Revision | `Qwen/Qwen3.5-2B-Base`, `b1485b2fa6dfa1287294f269f5fb618e03d52d7c` |
| SAE Revision | `Qwen/SAE-Res-Qwen3.5-2B-Base-W32K-L0_50`, `132ea3697b591df9ee46d738aa1d528e3c6082f7` |
| GPU와 CLI | A100, `google-colab-cli 0.7.5` |
| 실행 예산 | 논리적 할당 최대 1회, CLI 할당 오류 재시도·자동 재할당·자동 실행 재시도·할당 재시도 대기 0 |
| 호출 예산 | Generate 0회, 추가 Qwen Forward 0회, Synthetic Hook Forward 최대 2회 |

[고정 Draft](../../experiments/inputs/growth019_validation_only_authorization_20261208_attempt5_draft.json),
[Attempt5 Config](../../experiments/configs/growth019_validation_only_20261208_attempt5_2b.toml).

Attempt3·4 사용 이력은 `UNKNOWN`이다. 집 PC 확인은 사용자 결정으로 보류했다. 집 PC를
나중에 사용할 때는 Attempt4 Claim·Run을 확인하고 기록을 보존한 뒤 최신 승인 차단 코드로
동기화한다. Claim이나 Run의 부재만으로 과거 미사용을 확정할 수 없다. 현재 checkout은
2026-10-30, 2026-11-14, Attempt2·3·4를 퇴역 처리한다. 오래된 checkout과 Archive에는 이
차단이 소급되지 않으므로 기존 승인이나 Archive를 재사용하지 않는다.

## 명시 승인 및 활성화 절차

`ATTEMPT5_APPROVED_SHA = None`일 때 `ACTIVE_AUTHORIZATION = None`이다. Draft만 CPU
계획에 사용되며, 최종 경로에 파일이 생겨도 승인 SHA 등록 전에는 실행이 차단된다.
실행할 수 있는 승인이 없는 상태에서도 이전 승인 JSON과 Draft를 감사할 수 있다.

후속 작업에서 사용자가 실제 승인일과 Attempt5 ID를 지정하고 고정 범위, 약 5.085GB 가중치와
부속 파일 다운로드, 실패 시 Artifact 회수와 세션 정리 시도를 명시적으로 승인해야 한다. 위험
수락에는 401 인증 갱신과 307/308 Redirect의 추가 POST, 전체 POST 횟수 상한 미보장,
서버 중복·잔류 GPU 할당, 추가 CU 차감·청구 지연, 예상 비용과 비용 상한 미확정,
A100 가용성 미확정을 포함한다. 엄격한 HTTP POST 1회가 조건이면 GPU NO-GO다.

승인과 위험 수락을 기록한 다음, 저장소 루트에서 실제 승인일을 `ATTEMPT5_USER_APPROVAL_DATE`에
넣어 최종 파일을 한 번 생성한다. 기존 파일이 있으면 생성 명령은 실패한다.

```bash
python3 -B - "${ATTEMPT5_USER_APPROVAL_DATE:?실제 승인일을 지정해야 합니다}" <<'PY'
import json
import sys

from experiments.runtime_smoke import ATTEMPT5_POLICY, expected_attempt5_policy

policy = expected_attempt5_policy(sys.argv[1], risk_accepted=True)
with ATTEMPT5_POLICY.open("x", encoding="utf-8", newline="\n") as final:
    json.dump(policy, final, indent=2, ensure_ascii=False)
    final.write("\n")
PY
sha256sum experiments/inputs/growth019_validation_only_authorization_20261208_attempt5.json
```

최종 정책의 전체 필드와 파일 바이트 SHA-256을 검토한 뒤 `ATTEMPT5_APPROVED_SHA`에
등록한다. 고정 Draft에서 재구성한 전체 정책과 일치할 때 Attempt5만 실행 검사를 통과한다.
`retirement_on_activation`은 Attempt4를 `UNKNOWN`으로 기록한다. `execution_ready=false`는
실제 Runtime 검증 전 상태다. 활성화 변경은 격리 CPU 검증, Claude Code 읽기 전용 감사,
GPT 최종 검토, 사용자 승인과 Commit·Push를 거친다.
[운영 규칙](../../MINDSCOPEX_WORKFLOW_RULES.md#12-2026-11-21-ai-협업-및-독립-검토).

## 회사 WSL 실행 직전 확인

1. `hostname`, `id -un`, `pwd -P`, `git rev-parse HEAD`, `git status --short`로 지정된
   환경과 검토된 최신 Git 상태를 확인한다. 위 최종 파일의 SHA와 코드 등록값을 비교하고,
   다음 두 Claim 경로 및 부모 Ledger의 Symlink·기존 파일 여부를 확인한다.
   - `results/.authorization_claims/validation-only-20261208-attempt5.json`
   - `results/.runtime_authorization_claims/validation-only-20261208-attempt5.json`
2. 아래 명령으로 활성 승인과 실제 Launcher의 환경 Gate를 검사한다. 이 명령은 로컬 설치
   파일을 확인한다. Gate는 OS hostname, 유효 UID의 계정명, 실제 코드·전달 Root·정책
   checkout, CLI 경로·인터프리터, 패키지 버전 4개와 Fingerprint 6개를 검증한다. 잘못된
   PC나 checkout에서의 실행 실수를 줄이는 검사이며 hostname이나 코드 변경까지 방지하는
   보안 장치는 아니다. 원격 Colab Job·Runtime은 별도로 정책과 호출 예산을 검증한다.
   [패키지·Fingerprint 기준과 이번 관측값](../journal/2026-12-08.md#cli-환경과-fingerprint).
3. 사용하려는 네트워크에서 F1을 점검한다. 설정된 `REQUESTS_CA_BUNDLE`,
   `CURL_CA_BUNDLE`, `SSL_CERT_FILE`의 파일 존재와 가독성, 현재 Proxy 설정, 실제
   HTTPS 인증서 체인 검증을 확인한다. 인증정보·토큰·Cookie를 터미널 로그에 남기지 않는다.
   TLS 검증을 켠 상태에서 아래 읽기 전용 조회를 수행한다. 연결을 바꾸면 이 점검을 다시 수행한다.
   [회사 CA 운영 가이드](colab_cli_corporate_ca_tls.md).
4. 활성 세션 0개와 세 전용 세션의 명시적 부재 응답, CU 잔액·사용률, 활성 GPU 할당 유무,
   디스크·메모리 여유를 확인한다. TLS 오류, 세션 응답 불확실, 귀속이 불명확한 할당이
   있으면 중단한다. 활성 세션 0개는 조회 시점의 상태이며 과거 사용 이력은 별개다.

```bash
python3 -B - <<'PY'
from pathlib import Path
from experiments.runtime_smoke import ATTEMPT5_AUTHORIZATION, build_plan, require_allocation_authorized
from experiments.runners.validation_cli_environment import verify_validation_cli_environment

plan = build_plan("validate", ATTEMPT5_AUTHORIZATION)
require_allocation_authorized(plan)
verify_validation_cli_environment(plan["authorization_policy"], Path.cwd())
print(f"active={plan['authorization_id']} sha256={plan['authorization_sha256']} local_gate=passed")
PY
```

```bash
colab sessions
colab status -s mindscopex-valonly-20261116-a3
colab status -s mindscopex-valonly-20261121-a4
colab status -s mindscopex-valonly-20261208-a5
```

### 설치 환경 복구 검토

현재 `google-auth 2.63.3`과 `google/auth/transport/requests.py` 지문이 기존 Gate
기준과 다르다. `2.62.1`의 검증된 환경으로 복구하는 것이 우선이다. 아래 명령은 GPT 검토와
사용자 승인 후 사용자 회사 WSL에서 수행할 제안이다. 오프라인 캐시로 해결할 수 없으면
중단하고 재검토한다. 캐시의 `2.62.1`은 Preflight 11개가 통과했다고 보고됐으며, 보존된
로그에는 당시의 정확한 명령과 `google.auth.transport.requests` 실제 import 경로가 없다.
따라서 캐시 격리는 부분 확인 상태다.

```bash
attempt5_cli_python=/home/davidkss/.local/share/uv/tools/google-colab-cli/bin/python
uv pip install --offline --no-deps --python "$attempt5_cli_python" 'google-auth==2.62.1'
uv pip check --python "$attempt5_cli_python"
PYTHONDONTWRITEBYTECODE=1 "$attempt5_cli_python" -B - <<'PY'
from importlib.metadata import version
from pathlib import Path
import google.auth.transport.requests as transport

for package in ("google-colab-cli", "google-auth", "requests", "urllib3"):
    print(package, version(package))
print("google.auth.transport.requests", Path(transport.__file__).resolve())
PY
PYTHONDONTWRITEBYTECODE=1 "$attempt5_cli_python" -B scripts/verify_colab_cli_preflight.py
```

복구 후부터 실제 GPU 실행 종료까지 `uv tool install`을 통한 재설치, `uv tool upgrade`,
`colab update --install`, 기타 CLI 자동 업데이트와 의존성 임의 변경을 금지한다. 환경이
바뀌면 GPU 실행을 보류하고 CLI 경로·인터프리터, 실제 import 경로, 네 패키지 버전,
여섯 파일 Fingerprint, 오프라인 Preflight 11개와 동일 Launcher 환경 Gate를 다시 확인한다.
활성 승인 단계에서는 위 실행 직전 점검의 Gate 명령을 사용한다.

기존 Preflight의 테스트 통과와 전체 Gate 통과는 별개다. `2.63.3`을 유지하려면
소스 차이와 CPU 재전송 시험 결과, 새 버전 및 지문을 별도로 검토하고 사용자가 승인해야
한다. 현재 Gate 허용값은 기존 기준을 적용한다.
[할당 및 transport 진단](colab_cli_allocation_diagnostics.md).

## 활성화 후 실행 및 사후 확인

최종 승인·정책 활성화, 독립 감사·GPT 검토, 사용자 Commit·Push 및 위 사전 점검을 마친
사용자가 지정 회사 WSL에서 다음 명령을 한 번 실행한다.

```bash
bash experiments/run_colab.sh \
  experiments/configs/growth019_validation_only_20261208_attempt5_2b.toml \
  --session mindscopex-valonly-20261208-a5 \
  --gpu A100 \
  --allocation-attempts 1 \
  --allocation-retry-delay 0 \
  --exec-timeout 900
```

Launcher는 승인·세션·옵션·로컬 환경·CLI/transport 검사 뒤 배타적으로 Claim을
소비한다. Claim을 소비한 뒤에는 세션 조회 실패로 할당이 0회였어도 같은 승인을 재사용할
수 없다. Claim은 checkout 사이에 공유되지 않는다. 할당 명령 자식의
`COLAB_CLI_ASSIGN_RETRIES=0` 및 `COLAB_CLI_RETRY_BACKOFF=0`을 유지한다.
`--exec-timeout 900`은 원격 `exec`의 대기 제한이다. 신규 세션에서 약 5.085GB 가중치를
다운로드하고 모델·SAE를 로드하는 시간은 아직 측정하지 않아 900초가 충분하다는 실측
근거가 없다. 전체 GPU 할당 시간과 CU 비용은 별도로 확인한다. 시간 초과를 포함한 실패
뒤에는 Artifact 회수와 세션 정리를 시도하며 자동 실행 재시도나 재할당은 하지 않는다.

할당을 시도한 뒤에는 실패나 응답 불확실성이 있어도 Artifact 회수와 세션 정리를 시도한다.
Claim, `authorization_execution.json`, `allocation_attempt.json`, `artifact_recovery.json`,
`session_cleanup.json` 및 Runtime 결과를 보존한다. 동일 승인 ID와 SHA의 5단계 통과와
호출 예산 준수를 결과에서 확인한다. 세션 정리 명령 뒤에는 서버 세션·활성 할당과 CU 잔액·
사용률을 다시 조회해 실제 종료와 청구 상태를 확인한다. 실패·불확실 상태에서는 Claim을 지우거나
같은 승인으로 새 할당·실행을 시작하지 않는다.
