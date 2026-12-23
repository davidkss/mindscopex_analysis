# Growth019 승인 정책 v2 독립 감사와 후속 보완

2026-12-10 KST · 기준 Git `27afb2241415a34283007f7e70f62f6cabb19816`.
실제 참조한 실행 지시서는 `2026-12-10_authz-v2-followup_codex_v1.2-FINAL.md`
**v1.2 FINAL**이다. 전체 본문을 읽기 전에 SHA-256
`3e726844a12ffe9598dae9d58ab989878257456a44f4deadbaef8afda6dd7613`을 대조했다.
기존 구현 참조본은 사용자 첨부 `Pasted text.txt`의 「Codex 최종 구현 지시서 v1.2 FINAL」
이며 SHA-256은 `b5c88cdfd8b153ac0edaf6ce431d3a454cbbcc4cce6eb32ea0779d382e5c45fa`다.

## Claude Code의 보완 전 감사

독립 감사 기준은 같은 Git HEAD의 기존 변경 17개였다. Critical·High·Medium 각 0,
Low 3, Info 8이었다. 보완 전 독립 감사 PASS, P0 8/8, 독립 변이 24/24, 기존 Codex
변이 13/13, A/B/C 각각 900 PASS·6 SKIP 및 A1/A2/A3 PASS를 기록했다. 이 기록의
출처는 감사 원본의 `part-a-summary.md`, `part-d-findings.md`, `part-e-verdict.md`,
`logs/mutation-summary.txt`와 해당 드라이버다. 이 판정의 대상은 보완 전 작업 트리다.

사용자와 GPT의 지시서에 따라 L-1 설정 해석과 L-2 저장소 변이 검출을 보완하고, L-3의
시각 의존성은 운영 점검과 원격 관측 기록으로 다뤘다. WSL이 14분 어긋났다는 추론은
Claude 웹 추가 검토에서 철회됐다. 기록 시각 표기 오류 가능성이 있으며 실제 원인과
시계 오차는 미확인이다.

## Low 후속 검증

**L-1.** CLI 0.7.5의 `SettingsStore.load`는 JSON 파싱 또는 모델 검증 오류가 나면
`Settings()`로 돌아간다. 그 기본값에서 자동 업데이트 확인은 활성이다. Launcher는
일반 파일의 JSON을 검사하고 실제 Boolean `false`를 요구한 뒤, CLI 전용 인터프리터의
설치된 `Settings` 전체 모델로 검증한다. 현재 Schema가 무시하는 미등록 필드는 같은
방식으로 처리한다. 중복 키, 손상 JSON, 누락, Boolean 아닌 값, 잘못된 `last_check`·
`latest_version` 등 실제 CLI 기본값 복귀 조건을 거부했다. CLI가 문자열 `"false"`를
변환해도 Launcher는 거부한다.

모델 프로브는 `-I -S -B`로 시작한다. 쓰기·소켓·프로세스 동작을 차단하고, 사용자
CLI 저장소의 잠금 호출 없이 전달된 JSON만 검증한다. 실제 SettingsStore 대조는
임시 설정 파일 11종과 네트워크 격리 환경을 사용했다. CLI 도구 트리의 5,220개 항목
중 일반 파일 4,685개의 SHA-256을 포함한 전후 인벤토리가 일치했다. 신규·삭제·변경은
각 0개다. 기존 버전과 전송 Fingerprint는 유지했다.

| L-2 변이 | 정상 소스에서 확인한 거부 | 변이 소스의 실제 실패 |
|---|---|---|
| M07 · 72시간 상한 완화 | Approval이 없는 동일 Draft로 정확히 72시간은 통과, 1마이크로초 초과는 `Invalid Baseline approval window` | `DID NOT RAISE ValueError` |
| M12 · 다른 ID의 Session 중복 검사 제거 | 다른 Session을 사용한 기존 Claim은 통과, 같은 Session의 다른 ID는 `Baseline Session was previously consumed` | `DID NOT RAISE FileExistsError` |
| M19 · 원격 Archive 경로 검사 제거 | 해시·허용 목록·일반 파일 속성이 일치하는 상위 경로·`.git`·역슬래시 항목을 `Unsafe Baseline archive entry`에서 차단 | 세 항목 모두 `ReachedPrepare`에 도달해 `ValueError` 기대 단언이 실패. 정상 경로는 같은 경계의 추출 스텁에 도달 |
| M24 · Claim보다 앞선 할당 시작 검사 제거 | 개별 UTC가 모두 승인 시간창 안에 있어도 `Baseline allocation predates its Launcher Claim` | `DID NOT RAISE ValueError` |

네 변이는 저장소 테스트에서 실제 검출됐다. 격리한 Fixture가 각 시험의 정상 지문을
계산했으므로 이전 Digest 불일치에 의한 검출과 구분된다. 기존 Codex 변이 13개도
재검증했다. 승인 범위 변형 시험에는 Layer 6 및 비영점 Hook 계수의 직접 거부 단언을
복원했다.

**L-3.** 활성화 직전과 할당 직전에 `w32tm /query /status` 및 가까운 시점의 Windows·WSL
UTC를 비교한다. 동기화가 확인되고 절댓값 차이가 30초 이하인 경우만 진행한다. 실제
시계 변경 없이 Bootstrap 시작의 원격 UTC와 승인된 할당 시작 UTC를 기존 실행·Job
Manifest의 선택적 `bootstrap_clock_observation`에 기록했다. `difference_seconds`는
원격 UTC에서 승인된 시작을 뺀 값이며 전송·Bootstrap 지연과 시계 차이를 함께 반영한다.
CPU Mock으로 양수 `+3.5`, 음수 `−2` 및 유효하지 않은 관측값의 `unavailable` 처리,
기존 Claim 내용, Artifact 검증, Validation-only 명령 호환을 확인했다. 별도 시간 Gate,
원격 통신, 모델 Forward, 추가 GPU 실행은 0회다.
[시각 점검 절차](../../guides/growth019_baseline_authorization_v2.md#windows와-wsl의-utc-사전-점검).

## Info 후속 처리

| 항목 | 기록 및 조치 |
|---|---|
| I-1 | JSON Boolean `enable_update_check: false` 설정·검증과 토큰 접근 권한 최소화 절차를 안내했다. 사용자 설정 및 토큰 내용·권한을 변경하지 않았다. |
| I-2 | `status -s`는 동기화 이후 로컬 Session 기준이다. `sessions`와 `usage`가 서버 관측 근거이며 `FAILED_CONFIRMED` 기존 조건을 유지했다. |
| I-3 | 로컬 Anchor의 운영 신뢰 전제와 최종 감사 → 사용자 Commit·Push → Git·지문 대조 → Anchor 등록 → 개인 백업·SHA → 활성화 순서를 기록했다. `audits/`·`reviews/`는 경량 변경 허용 목록 밖이다. |
| I-4·I-5 | 원격 Claim은 전달 증거의 자기 일관성을 다루며, 로컬 회수 검증에서 실제 Launcher Claim과 대조한다. 다른 PC·Ledger 삭제·이전 Checkout은 운영 통제에 의존한다. |
| I-6 | 원래 `network_isolation.txt`는 0바이트였다. 기존 `test.sh`·Guard 기록이 보완 전 격리 근거다. 이번 검증은 별도 네트워크 네임스페이스 ID·인터페이스·라우팅 및 Guard 기록을 보존했다. |
| I-7 | 실제 PENDING ID·Session과 `--authorization`, L4·할당 1·재시도 0·Timeout 900 명령 예시를 가이드에 넣었다. 현 PENDING에서 실행 불가다. |
| I-8 | 기존 실패 백업 체크섬 18/18 및 그 안의 감사 사본 13개와 원본 바이트 일치를 확인했다. 활성화 시점 `SHA256SUMS.candidates` 6/6은 기준 `9ad4573c2523de666416e3ce3714e58ca366f785`의 Git Blob과 대조했다. 감사 지적의 기존 보조 스크립트는 해당 체크섬 목록의 대상 밖이다. |

## 최종 CPU 검증과 지문

| 검증 | 결과 |
|---|---|
| P0 8개 | PASS. Git fetch·HEAD, 승인 Blob, 유효기간, 승인 구조, Source, Claim, 원격 결합, 실패 판정·Cleanup |
| 기존 변이 및 신규 자동 검출 | 기존 13/13, L-2 네 변이 4/4 검출. 보완 전 독립 24/24는 별도 감사 결과 |
| A/B/C | 각 926개, 920 PASS·6 SKIP·0 FAIL·0 ERROR, 721 subtests PASS. 세 상태의 수집·PASS·SKIP ID·사유·Source SHA 일치 |
| 기준 906개 대조 | 동일한 기존 ID·결과·Skip 사유, 삭제 0. 신규 ID 20개는 CLI 설정 10개, 네 경계의 단언 6개, Bootstrap 진단·호환 4개 |
| 회귀 | 기존 Baseline 31 PASS, 기존 Validation-only 107 PASS, CLI Offline Preflight 11 PASS 및 `compileall` PASS |
| A1/A2 | 구형 승인 우회 거부, 부분 구형 승인 세트와 Validation-only 호환, 문서·Mock 승인 활성화 지문 불변, Reference 변조 차단. 독립 드라이버를 격리 복사본에서 재실행 |
| CPU Dry-run | 실제 PENDING 533개와 격리 Mock APPROVED 535개 Archive 검증. Colab 호출과 실제 Claim 생성 각각 0회 |

| 지문 | 보완 전 | 보완 후 |
|---|---|---|
| Draft SHA-256 | `742779e006745e0d1f53c9b9e8e0ed4bf1d7cb121a78a0ac65f1462eeef137dc` | `58f801b9ef98d5ac63ce148c53a09d632ef67d99772aac43f9d9a2899bfcb8b0` |
| Source SHA-256, 521개 | `5b2d6e118eb1b24d316404a1a6ea4085782d7fb9dfe13915c309081d93a4fb87` | `378fb3c05ee9d13386a3067bce2ee2f3e63fe1721032aab0c8e1a17a93197f3e` |
| Config | `fae9bdcf0e15b480fc39a149c3569c96fdcc6aae636f42a4e7f523768a60bef0` | 일치 |
| Criteria | `90ee14befdd420be963e90acacac0087a1cb685550b7acd52a437098b11c30ef` | 일치 |
| Reference | `28dd4fe0951b654fb46a14c60b7943a4e7b607ae2dfd9ad0cbcfe55e33102265` | 일치 |

신규 실행은 기존 PENDING ID와 Session을 유지한다. 두 시간 필드는 `null`,
`allocation_authorized=false`, `execution_ready=false`이며 실제 Approval과 Claim은
부재다. Workflow Rules 1~12절의 앞부분은 원본 바이트로 확인했고 13.1~13.9는 검증한
지시서의 문구를 그대로 추가했다. 13절 추가 전후 Source Digest 및 CPU Archive 바이트가
일치했다. PENDING CPU Archive SHA-256은
`8834005c198ec3c17c8289eb727c02d928c4f583fd4c65d061995ff8abdfd4d6`이다.
[PENDING Draft](../../../experiments/authorizations/growth019-baseline-20261210-l4-r2/draft.json),
[운영 규칙](../../../MINDSCOPEX_WORKFLOW_RULES.md#13-2026-12-10-md-파일-기반-실험-지시서-운영-규칙).

## 보존 및 다음 감사

독립 감사 `SHA256SUMS.audit` SHA-256은
`01082f302ccb99d16bb5b718e8c2eca7c22b6b9d559081a980ea0652c3895b2f`다. 등록 415개와
목록을 합한 416개를 기존 v2 개인 백업의 `claude-code-final-20261210-130545/`에 별도
보존했다. 등록 증거만 선별했고 모드 `0700/0600`, 경로·파일 유형, 원본과 사본 바이트,
415개 체크섬을 검증했다. 후속 CPU 증거는 `mindscopex_growth019_authorization_v2_followup_20261210_ltCVGQtd/`
에 보존한다. 작업 시작 기준 기존 결과·Claim 832개와 개인 백업 947개를 별도 대조했다.

NV1·NV3 `NOT VERIFIED`, NV2 `UNKNOWN`, NV-A/B/C의 기존 한계를 유지한다. 다른 PC와
과거 Checkout, 실제 WSL Git Gate와 잠금, 서버 출력과 지연 할당, 원격 Editable Install,
L4 Runtime, 시계 동기화와 Anchor 출처·등록, 이전 개발 외부 통신은 CPU 검증에서
확정할 수 없었다. Claude Code 후속 감사 범위는 L-1의 실제 CLI 해석, L-2 네 변이의
실패 단언, L-3 기록·회수 호환, 재계산한 Draft와 무결성 비교다. Claude Code 후속 감사,
GPT 최종 검토 및 사용자 Commit·Push `PENDING`, 신규 GPU 승인 `NOT GRANTED`, GPU
`NO-GO`다.
