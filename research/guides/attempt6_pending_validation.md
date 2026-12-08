# Attempt6 L4 Validation-only 실행 가이드

**정책 APPROVED · 실제 GPU 실행 대기.** 로컬 레지스트리에서는 Attempt6만 활성화됐다.
`ACTIVE_AUTHORIZATION=validation-only-20261208-attempt6`,
`authorization_status=approved`, `allocation_authorized=true`, `execution_ready=false`다.
과거 승인 5개와 Attempt5를
퇴역했다. 추적된 Git 이력의 Attempt5는 미활성 Draft였다. 모의 최종 정책과 SHA를
제공해도 현재 경로에서 재활성화할 수 없다. Attempt3·4의 사용 이력은 `UNKNOWN`이며
집 PC 확인은 사용자 결정대로 보류했다. 오래된 checkout과 Archive에는 이 퇴역이 소급되지
않으므로, 승인 검토를 마친 최신 회사 WSL checkout을 사용한다.

| 항목 | 값 |
|---|---|
| Authorization ID | `validation-only-20261208-attempt6` |
| Run ID | `growth019_pinned_validation_only_20261208_attempt6_2b` |
| Session ID | `mindscopex-valonly-20261208-a6` |
| Job·범위 | `first_divergence_trace`, `validate` |
| GPU 정책·장치명·Capability | `L4`, `NVIDIA L4`, CUDA Capability 8.9 `(8, 9)` |
| Model·Tokenizer Revision | Qwen/Qwen3.5-2B-Base, `b1485b2fa6dfa1287294f269f5fb618e03d52d7c` |
| SAE Revision | Qwen/SAE-Res-Qwen3.5-2B-Base-W32K-L0_50, `132ea3697b591df9ee46d738aa1d528e3c6082f7` |
| dtype·호출 예산 | Layer 5 SAE, BF16, Generate 0회, 추가 Qwen Forward 0회, Synthetic Hook Forward 최대 2회 |

[Draft](../../experiments/inputs/growth019_validation_only_authorization_20261208_attempt6_draft.json),
[Config](../../experiments/configs/growth019_validation_only_20261208_attempt6_2b.toml).

검증 범위는 Files 및 SHA → Production Processor → Qwen Model → SAE → CUDA Synthetic
Hook이다. L4는 후속 2B 실험의 우선 후보이며 후속 실험은 별도 설계·승인을 거친다.
Growth019 생성, Cross-Case, 27B, 신규 인과 개입은 범위 밖이다. 이번 검증을 통과해도
A100과의 수치적 동등성이나 기존 연구 결과의 재현 여부는 별도로 남는다.

사용자가 전달한 WSL CLI 0.7.5 도움말에서 지원 GPU는 T4, L4, G4, H100, A100이다.
L4의 Machine Shape는 하나이며 CLI가 `--high-mem`을 무시한다.

## 사용자 승인과 정책 활성화

사용자는 2026-12-08 KST에 Attempt6의 NVIDIA L4 Validation-only 단일 실행 범위와
비용·POST 재전송·중복 및 잔류 할당 위험을 명시적으로 수락했다. 승인된 범위에는 고정
Revision과 호출 예산, 약 5.085GB 가중치와 부속 파일 다운로드, 실패 후 Artifact 회수·정리가
포함된다. 논리적 할당 및 `colab new` 프로세스는 최대 1회다.
할당 자식에는 `COLAB_CLI_ASSIGN_RETRIES=0`, `COLAB_CLI_RETRY_BACKOFF=0`이
적용된다. 자동 재할당, 자동 실행 재시도 및 GPU 자동 대체는 금지한다.

401 인증 갱신과 307/308 Redirect는 POST를 다시 보낼 수 있다. 전체 HTTP POST 횟수,
서버 GPU 할당 수, CU·총비용에 보장된 상한은 없으며 중복·잔류 할당과 청구 지연이
가능하다. L4 가용성, CU 소비율, 할당 및 다운로드 시간은 미확정이다. `--exec-timeout 900`은
원격 exec 대기 제한이고 충분성은 실측되지 않았다.

`expected_attempt6_policy("2026-12-08", risk_accepted=True)`로 [최종 승인 JSON](../../experiments/inputs/growth019_validation_only_authorization_20261208_attempt6.json)을
배타 생성했다. `ATTEMPT6_APPROVED_SHA` 값은
`9adc894d19b1aae9590527010c1b36d23d84c3ac94e183e02f6339bb9612e265`다.
코드는 고정 Draft에서 재구성한 정책 전체와 등록 SHA를 다시 검증한다. 실행 전에는 아래
운영 절차를 완료한다. 현재 코드에는 Git Commit·Push 여부를 자동 확인하는 Gate가 없다.

1. Codex 승인 활성화 및 CPU 검증
2. Claude Code 독립 활성화 차분 감사
3. GPT 최종 검토
4. 사용자 활성화 Commit·Push
5. 회사 WSL 실행 직전 환경·TLS·세션·CU 점검

## 실행 직전과 종료 후 확인

실제 실행 직전에는 검토된 최신 Commit과 깨끗한 작업 트리를 확인하고 최종 승인 JSON의
SHA-256을 등록값과 대조한다. 회사 PC `SKCC23N00315`의 WSL 유효 사용자 `davidkss`로
`/home/davidkss/ai/mindscopex_analysis`에서만 실행한다. 다음 두 Claim과 Symlink Ledger가
없는지 확인한다.

- `results/.authorization_claims/validation-only-20261208-attempt6.json`
- `results/.runtime_authorization_claims/validation-only-20261208-attempt6.json`

Claim은 GPU 할당 시도 전에 소비된다. Claim이 소비된 이후에는 할당 실패, 할당 결과 불확실
또는 Runtime 실패가 발생하더라도 `validation-only-20261208-attempt6` 승인과 Claim을
재사용하지 않는다. 재실행에는 새 Attempt와 별도 사용자 승인이 필요하다. 기존 Claim을
삭제하거나 수정하여 실행 기회를 복구하는 행위를 금지한다.

사용자는 `google-auth 2.62.1` 복구 뒤 패키지 호환성, 버전 4개와 Fingerprint 6개 일치,
오프라인 Preflight 11 PASS 및 Attempt5 Draft 기반 실제 환경 Gate PASS를 보고했다.
Attempt6 실행 직전 동일 회사 WSL에서 다시 확인한다. 기준은 `google-colab-cli 0.7.5`,
`requests 2.34.2`, `google-auth 2.62.1`, `urllib3 2.8.0`이다.

```bash
attempt6_cli_python=/home/davidkss/.local/share/uv/tools/google-colab-cli/bin/python
PYTHONDONTWRITEBYTECODE=1 "$attempt6_cli_python" -B scripts/verify_colab_cli_preflight.py
python3 -B - <<'PY'
from pathlib import Path

from experiments.runtime_smoke import ATTEMPT6_AUTHORIZATION, build_plan, require_allocation_authorized
from experiments.runners.validation_cli_environment import verify_validation_cli_environment

plan = build_plan("validate", ATTEMPT6_AUTHORIZATION)
require_allocation_authorized(plan)
verify_validation_cli_environment(plan["authorization_policy"], Path.cwd())
print(plan["authorization_id"], plan["authorization_sha256"], "local_gate=passed")
PY
```

Launcher는 승인 → 세션·GPU·옵션 → 회사 WSL 신원 → CLI 버전·Fingerprint → Claim →
할당 순서로 확인한다. 원격 Job과 Runtime은 승인만 별도로 검증한다. CLI 재설치, 업데이트,
의존성 임의 변경과 TLS 검증 해제를 금지한다. 실제 사용 연결에서 F1 TLS 점검을 통과한 뒤,
아래 조회로 세션과 사용량을 확인한다. 종료 또는 실패 후에도 다시 조회한다.
[회사 CA 및 TLS 점검](colab_cli_corporate_ca_tls.md),
[F1 네트워크 점검](attempt4_pending_validation.md#네트워크tls-점검).

```bash
colab sessions
colab usage
colab status -s mindscopex-valonly-20261116-a3
colab status -s mindscopex-valonly-20261121-a4
colab status -s mindscopex-valonly-20261208-a5
colab status -s mindscopex-valonly-20261208-a6
```

| 확인 항목 | 기대값 |
|---|---|
| `colab sessions`의 서버 활성 세션 | 0개 |
| `colab usage`의 Active assignments | 0 |
| `colab usage`의 Usage rate | 0.00/hr |

세션 목록이 비어 있어도 사용량에 활성 할당이 표시되면 신규 실행을 보류한다. 종료 후에는
같은 세 조건으로 세션과 할당이 모두 해제됐는지 확인하고 CU 잔액도 기록한다. 조회가
실패하거나 결과가 불확실하면 상태 확인이 끝날 때까지 새 할당을 시작하지 않는다.
Attempt3·4·5·6의 전용 세션도 모두 부재를 확인한다. 수동 진단 당시의 해제 확인은
그 시점의 관측이다.

## 고아 할당 수동 대응

1. 세션과 사용량을 확인하고 할당 ID, GPU, 귀속 계정, 관련 Run과 조회 시각을 대조한다.
   다른 Run이나 계정의 할당과 구분할 수 없으면 해제하지 않는다.
2. 사용자에게 대상 할당 ID와 해제 이유를 확인받고, 승인된 한 건만 수동으로 해제한다.
   표준 종료 절차가 실패한 경우에도 해제 전 대상이 여전히 존재하는지 확인한다.
3. 해제 후 `colab sessions`와 `colab usage`를 다시 확인한다. 활성 세션·할당이 모두
   0이고 Usage rate가 0.00/hr인지 확인한 뒤 결과를 기록한다. 상태가 불확실하면 추가
   해제나 GPU 실행을 보류한다.

2026-12-08의 T4 고아 할당 해제는 별도의 수동 진단 사례다. 당시 사용된 내부 해제 경로는
Launcher의 자동 재할당·재시도·정리에 적용하지 않는다.
[수동 진단 이력](../journal/2026-12-08.md#attempt6-사전-점검과-t4-고아-할당-수동-진단).

## 파일 확보 전 장치 점검

Runtime은 CUDA 가용성, 승인 정책 GPU와 장치명 일치, CUDA Capability, 네이티브 BF16
지원을 순서대로 확인한다. PyTorch의 `is_bf16_supported(including_emulation=False)`를
사용한다. 장치명은 `NVIDIA L4`, CUDA Capability는 `(8, 9)`와 완전히 일치해야 한다.
일치하지 않거나 네이티브 BF16을 확인할 수 없으면 다운로드와 후속 단계 전에 중단한다.
모델과 SAE의 BF16 dtype 검사도 적용한다. 실제 Runtime은 정책 GPU·장치명, Capability,
네이티브 BF16, GPU
총량·가용·Peak VRAM과 Python·PyTorch·CUDA·Transformers 버전을 기록한다. 이 실측
값은 후속 L4 실험의 환경 고정에 활용한다.

## 승인 활성화 후 단일 실행

독립 차분 감사·GPT 최종 검토·사용자 활성화 Commit·Push·회사 WSL 직전 점검을
모두 완료한 경우에만 아래 명령을 한 번 사용한다.
수동 `colab new`는 공식 Attempt6 실행 방식에서 제외한다.

```bash
bash experiments/run_colab.sh \
  experiments/configs/growth019_validation_only_20261208_attempt6_2b.toml \
  --session mindscopex-valonly-20261208-a6 \
  --gpu L4 \
  --allocation-attempts 1 \
  --allocation-retry-delay 0 \
  --exec-timeout 900
```

실행 또는 할당이 실패하면 Artifact 회수와 세션 정리를 시도한다. Claim,
`authorization_execution.json`, `allocation_attempt.json`, `artifact_recovery.json`,
`session_cleanup.json`, Runtime 5단계 결과를 보존한다. 서버 세션·할당·사용률과 CU
잔액 변화를 확인하며, 실패 후 자동 재실행·재할당이나 같은 Claim의 재사용은 금지한다.
