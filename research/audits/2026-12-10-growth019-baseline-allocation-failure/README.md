# Growth019 L4 Baseline 할당 실패 증거 감사

2026-12-10 KST · 기준 `9ad4573c2523de666416e3ce3714e58ca366f785`.
작업 시작 시 로컬 `HEAD`, `origin/main`과 GitHub `main`은 기준 SHA와 일치했고 작업
트리는 clean이었다. 2026-12-09 일지·운영 가이드·실험 계획·독립 활성화 감사와 실제
Launcher·정책·Runtime·Bootstrap·CLI 환경 게이트를 대조했다.
[연구 일지](../../journal/2026-12-10.md),
[운영 규칙](../../../MINDSCOPEX_WORKFLOW_RULES.md).

## 할당 및 후처리

`allocation_attempt.json`은 논리 할당 1회, 종료 코드 1, `failed`,
`service_unavailable`, `server_assignment_status=unverified`를 기록한다. 비식별화한
`allocation_output.log`의 실패 지점은 다음과 같다.

```text
ColabRequestError: Failed to issue request POST
https://colab.research.google.com/tun/m/assign
Service Unavailable
```

CLI `Client.assign`은 먼저 `/tun/m/assign` GET으로 현재 할당 또는 POST에 필요한
정보를 얻는다. 이번 traceback은 `_post_assignment`의 실패를 보여 준다.
`_issue_request`의 예외 문자열은 응답 reason을 출력한다. 원본에는 숫자 HTTP 상태
코드나 요청별 타임스탬프가 없어 503과 실제 POST 총횟수는 `UNKNOWN`이다. 확인 가능한
POST는 최소 1회다. `ensure_validation_session_once`는 `COLAB_CLI_ASSIGN_RETRIES=0`과
`COLAB_CLI_RETRY_BACKOFF=0`으로 단일 `new`를 호출하며 Launcher 재할당은 0회다.
고정된 CLI 0.7.5의 transport에서 401 인증 갱신은 동일 메서드로 호출을 반복할 수
있고, Requests의 307·308 Redirect는 POST를 유지할 수 있다. 두 경우의 실제 발생이나
추가 전송은 원본으로 확인되지 않는다. 장애 범위, L4 자원·Quota 상태, 버전 및
네트워크·TLS의 영향은 `UNKNOWN`이다.

`launch_validation_once`는 CLI 환경 검증 후 Claim을 쓰고 `status`를 조회한다.
`new` 호출 전에 할당 시도 플래그를 설정한다. `new`가 예외를 일으켜 Config·Source
Upload와 Bootstrap `exec`를 건너뛰었지만 플래그가 이미 설정됐으므로 `finally`에서
회수와 Stop이 이어졌다. 회수 기록은 `artifact_dir=null`이고 `partial_artifacts/`는
비어 있다. 두 `log` 호출의 종료 코드 0에도 해당 파일은 없다. 설치된 CLI `log`는
저장된 History가 없으면 파일 생성 없이 정상 반환할 수 있다. `download`와 `stop`은
대상 로컬 세션 조회 결과에 따라 서버에 요청하지 않고 끝날 수 있다. 개별 Download의
stdout은 회수 JSON에 없으므로 그 실패의 직접 원인과 내부 HTTP 요청은 확정할 수 없다.
[단일 할당·회수·Stop 코드](../../../experiments/runners/launch_colab.py#L231).

| CLI 작업 | 횟수 | 근거와 한계 |
|---|---:|---|
| `new` L4 | 1 | 할당 JSON·CLI traceback. 실제 HTTP POST는 최소 1회, 전체 `UNKNOWN` |
| `download` | 49 | ZIP 후보 2개와 개별 파일 47개. 회수 JSON의 49개 명령이 각각 종료 코드 1 |
| `log` | 2 | 두 로그 내보내기 기록이 각각 종료 코드 0. 산출물 없음 |
| `stop` | 로그 1, 코드 경로 추가 1 | 내부 Stop은 Cleanup JSON의 종료 코드 0. Baseline Config에는 `runtime_smoke` 테이블이 없어 `main`의 일반 `finally`에서도 Stop을 호출한다. 외부 Stop의 터미널 출력·종료 코드 미확보 |
| `status` | Launcher 코드 경로 1 | 대상 세션의 명시적 부재 응답을 통과해야 `new`에 도달한다. 개별 stdout 미보존. 사용자 전후 확인은 별도이며 CLI 호출 총수·내부 HTTP 조회 수 `UNKNOWN` |

Claude 웹의 Download 약 40회 추정은 실측 49회로 구체화했다. Stop 2회는 코드 흐름과
부합하며 이 중 1회는 Run JSON에서 직접 확인했다. 사용자 사후 관측은 대상 Session
부재 및 잔류 할당 0이다. 실행 전후 활성 세션 0, Usage rate 0.00/hr, CU 1783.33으로
관측 차이는 0.00 CU다. 서버 조회 시각과 최종 청구액은 미확인이다.
[서버 관측과 시간표](../../journal/2026-12-10.md).

## Claim 및 원본 증거

Run `results/runs/20261210-094208_growth019_baseline_l4_2b/`에 9개 파일과 빈
`partial_artifacts/`가 있다. 당시 Manifest의 `created_at_utc`는
`2026-12-10T00:42:08.271844+00:00`이다. Launcher Claim 파일명은 정책의 Approval ID와
일치하며 `results/.authorization_claims/`에서 확인했다. 소비 시각
`2026-12-10T00:42:08.792732+00:00`과 승인·Run·세션 결합을 확인했다. Baseline Job은
Bootstrap Claim을 확인한 뒤 `results/.runtime_authorization_claims/`에 Runtime Claim을
쓴다. 로컬에서 해당 Ledger 디렉터리와 대상 파일이 없음을 확인했다. 원격 Bootstrap
Ledger는 `/content/mindscopex_authorizations/`이며 코드로 경로를 확인했다. 이번
Launcher는 그 단계에 도달하지 않았으며 원격 Ledger의 파일 상태는 미조회다.
[Launcher Claim](../../../experiments/runners/launch_colab.py#L355),
[Bootstrap Claim](../../../experiments/runners/remote_bootstrap.py#L103),
[Baseline Runtime Claim](../../../experiments/jobs/growth019_baseline.py#L39).

| Run 원본 또는 Launcher Claim | 바이트 | SHA-256 |
|---|---:|---|
| `allocation_attempt.json` | 359 | `e965a795894a2e971a63f9b199b79e2f2518078d015dfe0d909369ec18477f91` |
| `allocation_output.log` | 7271 | `b5dc83b654d5ba986ba3b119104cf57a7592bc37f4beabcebfa3b7421746afba` |
| `artifact_recovery.json` | 24517 | `23ac1aad2c19f69da6d4f6355d3239d70e36c3a8e87603cd0ff2f9b464111bde` |
| `authorization_execution.json` | 402 | `24fb5aecbeb89cbf098ee63f63d24fa4c47090fc160db4c90a3c279713000d0c` |
| `config.toml` | 242 | `26a115ac904bc656e174d8606264e9e28ed1934c9a9ac1216c1d3401332d5d91` |
| `launcher_manifest.json` | 54620 | `cd07f3abc29ce938ad2c03db1b67f37bbccebc0357ecb9aad7d84cb68269e2ba` |
| `remote_bootstrap.py` | 8892 | `7a9a7e2e50f8261d1e72678eddf2e8e359ad99b314d92d03820960b32dbdeb1e` |
| `session_cleanup.json` | 217 | `d894c9e8ddf23f4ba7b5c1d42c413a1f0e27f82ab9d61acfeb4fe9756795ec73` |
| `source.zip` | 2020694 | `de5d6f2277501718e626c8a9e54109a44bf57eef808d0d68005e7a54b8e038fb` |
| `growth019-baseline-20261209-l4.json` | 418 | `126726d56571e25a754fb4ec953343f7bac86eb1542dda6fe1202ea0b74e26f5` |

| 승인 관련 원본 | 바이트 | SHA-256 |
|---|---:|---|
| `growth019_baseline_l4_2b.toml` | 242 | `26a115ac904bc656e174d8606264e9e28ed1934c9a9ac1216c1d3401332d5d91` |
| `growth019_baseline_authorization.json` | 4258 | `c85eb3f42489d7a2d4d2f42dbc34a0a8997233f4b51e791dfab5fec48c8921af` |
| `growth019_baseline_authorization.sha256` | 65 | `e2d4eeb23ece66313b1f4cb9b181b461e01cea6d5bb8408c299dced1939c7f15` |
| `growth019_baseline_authorization_draft.json` | 4189 | `a8153ff19641b37320b11cccbb729034a6cc5a4fee709887b20203047690657f` |
| `growth019_baseline_criteria.json` | 29149 | `90ee14befdd420be963e90acacac0087a1cb685550b7acd52a437098b11c30ef` |

Source ZIP은 2,020,694바이트로 사전 대조값 및 `authorization_execution.json`의 SHA와
일치했다. CRC 정상, 중복·예상 외 항목 0개, 기준 Git 파일에 Archive 제외 규칙과
명시적 Reference를 적용한 733개 항목이 로컬 바이트와 일치했다. Source 461개의 정렬된
콘텐츠 SHA-256은 `5e43db94fb6ad2b0e7a056d0e0473f7586bec69e88199ab3ebb93b2f12987c3b`다.
Reference 13개, Criteria·Config·Draft·Authorization·등록 SHA를 ZIP과 대조했다.
Manifest의 Config·Criteria·Source·Authorization 결합과 추가 지문이 반영된 Bootstrap
Payload 및 재렌더링 바이트도 확인했다.
[Archive 정책](../../../experiments/growth019_baseline_policy.py#L139).

## 개인 백업과 변경 검증

저장소 밖 `$HOME/ai/evidence_backup/mindscopex_growth019_baseline_failure_20261210/`에
Run 9개, Claim 1개, 정책 관련 원본 5개, 사용자 전달 첨부 및 출처 메모 2개, 빈
`partial_artifacts/`를 보존했다. `inventory.tsv`는 파일별 상대 경로·크기·SHA-256을
기록한다. `SHA256SUMS`의 18개 항목에는 인벤토리가 포함되며 목록 SHA-256은
`fb8a53fe75ab91a4ebb864c2d25f78fbcc3712ff9aca7a1a9d20188c73f7be28`이다. 17개 대상의
원본 대 백업 바이트, SHA-256, 파일 `0600`과 디렉터리 `0700`, Symlink 및 특수 파일
부재, `sha256sum --strict --check`를 확인했다. 사용자 전달 자료는 별도 영역에 보관했고
첨부의 승인 인용·서버 관측과 현재 메시지의 `HH:MM`을 보존했다. 채팅 원본·전체 WSL
터미널 로그·사전/사후 서버 조회 원본 및 시각은 미확보다.

작업 시작과 종료의 로컬 HEAD·origin/main, Git index 바이트, 추적 파일 1,382개,
`results/`의 기존 결과·Claim 832개, 기존 개인 백업 822개를 대조했다. 인벤토리 비교에서
차이는 0건이다. 기존 Journal, Run 및 Claim을 원본 바이트로 확인했다. 기존 증거와
보존 자료를 포함한 디렉터리·파일 인벤토리에서 이번 신규 백업은 별도로 확인했다.
작업 트리 변경은 이 README와 2026-12-10 일지의 새 파일 두 개이며 staging은 0건이다.

공개 문서 두 개는 식별자와 Query Parameter를 제거한 오류 문구 및 대상 파일 지문을
사용했다. 비정제 로그, Notebook Hash, 사내 Hostname·네트워크·인증서, 계정·인증정보,
개인 절대 경로의 노출 여부를 검사했다. 원본 자료의 공유 범위는 권한을 제한한 개인
백업이다. 이번 검증은 문서·무결성·설치 파일 메타데이터 확인으로 수행했다.

## 후속 개선 검토

할당 실패 뒤 세션 부재와 잔류 할당 0이 확인된 경우 Download를 생략하는 조건을
검토한다. 응답 유실 또는 서버 상태가 불확실하면 잔류 할당 방지를 위한 안전한
Stop과 Sessions 재확인을 유지한다. 내부/외부 Cleanup 중복을 줄이는 방법과 할당
오류·회수 오류를 별도로 보고하는 방법을 검토한다.

단일 할당 정책은 실패 시에도 Launcher Claim을 소비한다. 현재 Approval ID와 Run ID는
`growth019_baseline_policy.py` 상수와 Config에 고정된다. Draft와 등록 승인에는 두 ID와
Session ID가 들어가며 Launcher가 실제 인자와 승인 정책을 비교한다. Draft SHA와
Config SHA가 결합되고 Source Inventory에는 Draft·Config가 포함된다. 최종 승인
JSON과 등록 파일은 Source Digest 자기참조를 피하도록 해당 인벤토리에서 빠진다.
표적 테스트는 고정 리터럴 일부를 정책 상수 및 Draft/Config Fixture로 간접 참조하고,
승인 필드 변형·Claim 원자성·Bootstrap과 Cleanup을 검증한다. 따라서 ID만 교체해도
Source Digest, 승인 결합, 관련 시험 및 감사 범위가 달라질 수 있다.
[정책 상수·결합](../../../experiments/growth019_baseline_policy.py#L12),
[Draft](../../../experiments/inputs/growth019_baseline_authorization_draft.json),
[Config](../../../experiments/configs/growth019_baseline_l4_2b.toml),
[정책 표적 테스트](../../../tests/test_growth019_baseline.py#L494).

향후 Parent Authorization이 최대 N회 할당을 사전 승인하고, 각 시도가 고유한
Sub-Claim·Session·Run으로 기록되는 구성을 비교한다. 소비된 Sub-Claim을 재사용하지
않고, 각 다음 시도 전에 잔류 할당·Active Session·Usage Rate를 확인하며 `UNKNOWN`이면
차단하는 Gate가 후보에 포함된다. 승인 만료·사용자 중단·누적 시도·실행 시간·비용 위험,
다른 PC와 오래된 Checkout의 중복 실행을 검토한다. 첫 성공적 할당 이후 추가 할당을
차단하고, Runtime 실패 후의 재실행과 Provider 변경은 별도 승인 범위로 검토한다.

| 비교 항목 | 현재 단일 승인 | 다중 시도 승인 후보 |
|---|---|---|
| 할당 실패 후 승인 | 매번 신규 준비·검증·승인 | 사전 승인된 범위 내의 다음 Sub-Claim 검토 |
| 소비 단위 | 단일 Claim | Parent와 시도별 Sub-Claim |
| 잔류 할당 확인 | 실행 전후 | 각 시도 전후, `UNKNOWN`이면 차단 |
| 중복 위험 | 서로 다른 Checkout 등에서 발생 가능 | 고유한 시도 식별자와 중복 차단 추가 필요 |
| 구현·감사 | 기존 검증 완료, 재승인마다 감사 비용 | 초기 정책 검증·감사 복잡도 증가 가능 |
| 운영 시간 | 승인 반복 소요 | 사전 승인 범위에서 감소 가능 |
| 비용 위험 | 단일 논리 할당 기준 | 누적 시도 위험과 비용 관리 추가 |

N, 자동 재시도 허용, Backoff, 만료 시간, 비용 조건과 구체적인 변경 파일 수는 향후
GPT와 Claude 웹 설계 검토 항목이다.

## Claude Code 읽기 전용 경량 독립 검증

- [ ] 기준 SHA, 시작·종료 Git 상태, staging 0건과 허용 문서 두 개만 추가됐는지 대조.
- [ ] 실패 Run 9개와 빈 `partial_artifacts/`, Launcher Claim 원본 418바이트,
  원본·개인 백업 바이트/크기/SHA·모드 및 `SHA256SUMS` 확인.
- [ ] Runtime Ledger의 경로와 로컬 부재, 원격 Bootstrap Ledger에 대한 근거 범위,
  Source 461·Reference 13 및 Criteria·Config·Authorization 결합 대조.
- [ ] 이전 Journal과 기존 결과·Claim·백업 보존, NV3 인용·`HH:MM`·대화 선후 관계와
  Run·Claim 타임스탬프의 출처 확인.
- [ ] 논리 할당 1회, HTTP POST 총수 `UNKNOWN`, Download 49회, Stop과 Session 조회
  근거의 범위, 회수·종료 결과를 코드 및 로그와 대조.
- [ ] 두 문서의 민감정보 검사와 이번 작업의 추가 Colab·GPU 호출 0회 확인.

Claude Code 독립 경량 검증, GPT 최종 검토 및 사용자 Commit·Push는 `PENDING`이다.
신규 GPU 승인 정책 `NOT CREATED`, 신규 GPU 승인 `NOT GRANTED`, GPU 재실행 `NO-GO`.

## 최종 독립 감사와 GPT 판정

Claude Code 읽기 전용 경량 독립 감사는 2026-12-10 10:35:03–10:37:32 KST에 기준
`9ad4573c2523de666416e3ce3714e58ca366f785`에서 수행됐다. 사용자 전달 최종 판단은
Claude Code **PASS**, GPT **Commit·Push GO**, GPU 재실행 **NO-GO**다.
Critical 0, High 0, Medium 0, Low 0, Info 4, NOT VERIFIED 3으로 집계됐다.

### 독립 감사 결과와 증거 보존

| 확인 대상 | 결과 |
|---|---|
| 실패 Run과 직접 확보 원본 | Run 9개 확인. 로컬 원본 15개와 백업 바이트 일치. 사용자 전달 자료 2개 별도 보존 |
| 기존 실패 증거 백업 | 보존 자료 17개. `inventory.tsv` 포함 체크섬 대상 18개, `SHA256SUMS` 포함 파일 19개. 체크섬 18/18 PASS |
| 승인·Source·Reference | Source ZIP 733/733 Git Blob 일치. Source 461개와 Digest, Reference 13/13 및 Criteria·Config·Authorization 결합 일치 |
| 결과·Claim | 기존 822개 불변. 신규 Run 9개와 소비된 Launcher Claim 1개 포함 총 832개 |
| 이전 개인 백업과 저장소 감사 증거 | 개인 백업 822개 별도 확인. 개인 백업 체크섬 17개 세트, 저장소 내 감사 증거 체크섬 5개 세트 PASS |
| 작업 트리와 공개 문서 | 감사 전후 1,384개 불변. 민감정보 검사 PASS, 금지 작업 0회 |

결과·Claim의 기존 822개와 기존 개인 백업의 822개는 경로와 검증 기준이 서로 다른
집합이다. 위 실패 증거 백업의 19개 파일에는 이번 감사 사본을 포함하지 않는다.

Claude Code 감사 원본 13개를 기존 개인 백업 아래 `claude-code-final-20261210-103503/`에
별도 보존했다. `SHA256SUMS.audit`의 SHA-256은
`ce0d471aea31cc9711f6996db6d5f91edf0d8135578d55668c16e673eb816819`다. 원본과 복사본의
체크섬 열두 항목 및 13개 파일의 바이트 일치, 디렉터리 `0700`·파일 `0600`, Symlink·특수
파일 부재를 확인했다. 기존 실패 증거의 체크섬 목록은 기존 18개 항목을 유지한다.

다음은 감사 당시 코드·결과와 대조한 문서 지문이다. Codex는 최종 문서의 앞부분이 이
바이트 범위와 정확히 일치함을 확인했다. 전체 문서의 최종 SHA-256은 추가분을 포함한다.

| 감사 당시 문서 | 바이트 | 감사 당시 SHA-256 |
|---|---:|---|
| `research/journal/2026-12-10.md` | 8264 | `d8a12cc630724eeef9e1cc6d733f8d14a91919009fd21eddbd4d842dae6014e9` |
| 이 감사 README | 13844 | `3fff6f500df1c0977ef85884907d5964528fe1852b0d3cde79f09429c5dd45e5` |

### GPT가 검토한 미확인 항목과 발견 사항

| 항목 | 최종 판단과 근거 |
|---|---|
| NV-A · 두 번째 Stop | GPT가 확인한 사용자 전달 터미널 기록에는 두 번째 Stop과 `Session not found` 응답이 있었다. Claude Code의 로컬 원본에는 해당 출력이 없어 독립 감사 `NOT VERIFIED`를 유지한다. 실제 종료 코드 `UNKNOWN` |
| NV-B · 최초 백업 전 무결성 | 백업 이후 원본과 사본의 바이트 일치를 검증했다. Run과 Claim의 생성 직후부터 최초 Codex 백업까지 독립 스냅샷이 없어 해당 구간의 불변성은 `NOT VERIFIED` |
| NV-C · NV3 승인 시각 | 정확한 시각 `UNKNOWN`. GPT와 사용자 전달 대화 순서에서 보충 승인 뒤 실행 안내와 실제 실행이 이루어졌다. 독립 감사가 대화 원본에 접근하지 못해 `NOT VERIFIED` 유지 |
| Info 1 · CLI 업데이트 확인 | 채택. PyPI 백그라운드 업데이트 확인을 향후 CLI 환경과 외부 통신 정책 검토에 포함한다. 이번 실행의 추가 HTTP 호출 여부는 `UNKNOWN` |
| Info 2 · Launcher Manifest의 ZIP SHA | 현행 유지. ZIP SHA 필드는 `authorization_execution.json`과 Bootstrap Payload에서 확인했다 |
| Info 3 · 사전 `status`의 stdout | 채택. 향후 Launcher의 증거 보존 검토에 사전 세션 조회 출력 보존을 포함한다 |
| Info 4 · 각 822개 인벤토리 | 확인 완료. 기존 결과·Claim과 기존 개인 백업은 독립된 집합으로 각각 검증했다 |

세 미확인 항목과 네 Info 항목은 모두 Commit·Push 비차단이다. 후속 설계 검토에는
미할당·세션 부재 시 Download 49회 방지, 안전한 Cleanup 및 중복 Stop 최소화, 사전
`status` 조회 결과 보존, CLI 업데이트 확인 통제, 최대 N회 사전 승인, 시도별 Sub-Claim,
다음 할당 전 잔류 할당 Gate, 다른 PC·오래된 Checkout의 중복 방지, 최초 성공 후 추가
할당 차단을 포함한다.

GPU Allocation `FAILED`, Phase A/B/C/D `NOT EXECUTED`, 신규 연구 결과 없음,
Launcher Claim `CONSUMED`다. 기존 JSON의 `approved`는 소비된 승인의 등록 상태이며
재사용은 금지된다. NV1·NV3 `NOT VERIFIED`, NV2 `UNKNOWN`, 신규 GPU 승인 정책
`NOT CREATED`, 신규 GPU 승인 `NOT GRANTED`, GPU 재실행 `NO-GO`를 유지한다. Codex는
두 문서의 무결성과 변경 범위를 확인했으며 실제 Commit·Push는 사용자 수행 대기다.
