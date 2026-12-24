# Growth019 L4 Baseline 실행별 승인 정책 v2

기준 `27afb2241415a34283007f7e70f62f6cabb19816` · 2026-12-10 KST.
단일 할당 정책과 할당 실패 후처리를 함께 검증한다. Claude Code 전체 독립 감사와 GPT
최종 검토는 대기 중이다. 다음 실행의 Draft는 `PENDING`이며 GPU는 `NO-GO`다.
[신규 PENDING Draft](../../experiments/authorizations/growth019-baseline-20261210-l4-r2/draft.json),
[기존 실패 감사](../audits/2026-12-10-growth019-baseline-allocation-failure/README.md).

## 설계 검토 이력

설계안 v1.0의 D안은 연구 코드와 실행별 승인 정보를 분리했다. Claude 웹 최초 검토에서
Launcher 개선 통합, Draft 시간창, Git Trust Anchor, 전용 승인 디렉터리, Config에서
실행별 ID 제거와 재승인 검증을 검토했다. GPT v1.1에서 서버 관측과 로컬 Ledger 방어를
보완했다. 추가 Claude 웹 검토의 ADD-1/2/3은 승인 상태 독립 회귀, 실제 PENDING Draft,
핵심 보안 경계 우선 검증으로 v1.2 최종 지시서에 반영됐다. 검토 이력의 출처는 사용자
전달 v1.2의 채택표와 추가 검토 요약이다.

| 검토 | 결정 및 구현 |
|---|---|
| H1, I2 | D안과 Launcher 개선을 통합 구현·검증. 정책, Launcher·Bootstrap·Job의 동일 실행 지문을 대조 |
| H2 | UTC Draft 유효기간 관리. 확정 시 72시간 상한과 승인·실행 시각 검증 |
| H3 | 보완 채택. 고정 remote, 성공한 fetch, HEAD·원격·Git Blob 검증 |
| M1, M2 | 실행별 ID 디렉터리 도입, 연구 Config의 승인 ID 제거 |
| M3 | 보완 채택. 일치하는 `status`·`sessions`·`usage`가 모두 명확할 때만 실패 후 미할당 관측 판정 |
| M4 | 로컬 독립 감사 기준과 비교하는 CPU `verify_reapproval` 도구 추가 |
| L1, L2 | 지정 WSL, ID별 배타 생성 및 전체 Baseline 실행 잠금, 기존 소비 이력 대조 |
| I1 | 최대 3회·15분 간격의 A안 후보는 설계 검토 보류 |
| ADD-1, ADD-2, ADD-3 | 격리된 상태별 회귀, 신규 PENDING Draft, 핵심 경계 및 변이 우선 검증 |

## 승인 파일과 지문

연구 Job `growth019_baseline`과 Run Name `growth019_baseline_l4_2b`는 고정이다.
Launcher의 `--authorization`은 ASCII 소문자·숫자·하이픈으로 구성된 1–64자 ID만
받는다. 시작과 끝에는 소문자 또는 숫자가 온다. Execution Instance ID는 승인 ID와
같고 Session은 카탈로그 전체에서 고유하다. 사용자 `--session`을 지정하면 Draft 값과
정확히 일치해야 한다. 로컬 Run 이름은 시각·연구 Run Name·Execution Instance ID를
포함하며 기존 디렉터리와 충돌하면 중단한다.

각 `experiments/authorizations/<id>/`에는 PENDING이면 `draft.json` 하나가 있고,
승인 등록 상태이면 `approval.json`과 `approval.sha256` 두 파일이 더 있다. 고정 Schema
v2는 Draft의 연구 범위, 호출 예산, 환경 요구, 위험, 연구 지문, ID와 Session, UTC
시간창을 확인한다. Approval은 Draft 바이트 SHA-256, 연구 지문, 환경 지문, 시각,
그 범위와 예산, 지정 실행 주체, 위험 수락을 결합한다. 등록 SHA는 Approval JSON의
실제 바이트에 대한 64자리 소문자 SHA-256과 줄바꿈이다. 허용 구조와 이름, 중복 JSON
키, 비정상 수치, Symlink, 특수 파일 및 경로 탈출을 검사한다.

Research Source Inventory v2는 `experiments/`, `src/`, `scripts/`, `tests/`의 일반
파일과 루트 `pyproject.toml`·`uv.lock`을 분류한다. 이전 인벤토리에는 `tests/`가
없었다. 승인 트리에서 검증할 수 있는 세 이름과 사전에 열거한 기존 승인 기록 14개는
연구 지문 및 신규 Archive에서 제외한다. 기존 승인 기록은 Git과 기존 증거에 보존된다.
그중 Attempt6 Draft의 고정 실행 환경 지문은 로컬 WSL 게이트에 사용한다. 신규
Baseline Archive에서 이 파일 세트가 빠지면 Validation-only의 활성 슬롯이 닫힌다.

Research Source와 Reference Digest는 각각 경로에서 파일별 SHA-256으로 매핑한 정렬
JSON의 SHA-256이다. Config·Criteria·Draft·Approval·ZIP은 각각 실제 바이트를 해시한다.
선택된 승인 파일만 Source와 지정 Reference에 더해 ZIP에 넣는다. 런타임은 ZIP 전체
지문, 파일 집합·경로·CRC·유형 및 개별 파일 지문을 대조한다. 다른 승인 ID 또는
시간창으로 연구 코드와 테스트 바이트는 유지되며 실행 Draft·Approval·ZIP 지문은
바뀔 수 있다. [정책 구현](../../experiments/growth019_baseline_policy.py).

## 실행 시간과 Git 신뢰 기준

PENDING의 `not_before`와 `not_after`는 함께 `null`일 수 있다. 감사 후 사용자 승인 전에
UTC 시간창을 확정하고 Draft SHA-256을 다시 제시한다. 실행 시작은 `[not_before,
not_after)` 범위, 승인 시각 이후여야 한다. UTC 시간대가 명시돼야 하며 승인 시각은
미래일 수 없다. Launcher는 Claim 생성 바로 전과 할당 명령 시작 직전에 재확인한다.
Bootstrap과 Runtime은 유효한 시작 시각 및 Claim·Archive를 검증하므로 이미 시작한
실행이 시간창 종료에 도달해도 회수와 종료를 계속한다. 시간창은 실행 개시 조건이며,
900초는 CLI의 원격 실행 대기 제한이다. Colab의 세션 수명과 최종 비용은 별도다.

실제 실행 경로는 지정된 GitHub `origin`, 현재 `main`, 성공한 명시적 `fetch`,
`FETCH_HEAD`·갱신된 `origin/main`·`HEAD` 일치를 확인한다. Index와 작업 트리가 clean이어야
하고 연구·Reference·선택된 승인 바이트를 HEAD Git Blob과 대조한다. 사전 Colab 조회 뒤
Git 게이트를 다시 적용하고, 할당과 Upload 전에 전송 파일 지문을 대조한다. Bootstrap과
Job은 Git 없이 승인·지문·Claim을 다시 검증한다. 로컬 호스트와 저장소 접근 권한, 명시적
사용자 승인 절차가 이 기준의 전제다. Git은 사람의 위험 수락 기록을 자체 증명하지
않는다. 로컬 관리자에 의한 Ledger 삭제, 다른 PC, 과거 Checkout, 악의적 승인 Commit은
운영 통제 범위다. [Git 게이트](../../experiments/runners/baseline_git.py).

## 단일 할당과 실패 증거

1. 지정 회사 WSL·사용자·고정 CLI 환경을 점검하고 로컬 Baseline 실행 잠금을 얻는다.
2. Git 게이트와 `status -s`·`sessions`·`usage`를 확인한다. `status -s`는 동기화 후
   로컬 Session 저장소의 대상 이름을 조회한다. `sessions`의 서버 할당 목록과 `usage`의
   활성 할당·사용률이 서버 상태의 근거다. 세 조회가 모두 부재 또는 0을 보고하면 최종
   Git 게이트를 확인한다.
3. 승인 ID 또는 과거 Session Claim을 확인한 뒤 `O_EXCL`로 소비 기록을 만든다. 기록에는
   ID·Session, 연구·Draft·Approval·Archive 지문, 소비 시각과 Git SHA가 포함된다.
4. 검증된 시간창에서 `colab new`를 한 번 호출한다. CLI 자체 할당 재시도 및 자동 재할당은
   0회다. 401 갱신 및 307/308 Redirect에서 하위 HTTP 재전송이 가능하며 POST 횟수는
   서버 또는 요청별 기록의 확인 범위에 따른다.
5. 성공 시 Config와 Source를 Upload하고 원격 Bootstrap을 호출한다. Bootstrap과 Runtime
   Claim을 순서대로 배타 생성하고 소스 설치 이후 모델 로딩 전에 Archive와 연구 지문을
   재확인한다. 회수한 결과는 기존 파일 목록·크기·SHA와 전체 실행 결합으로 검증한다.

| 할당 상태 | 처리 |
|---|---|
| `SUCCESS` | CLI 종료 코드 0 및 준비 문구. Upload·Bootstrap을 실행하며 이후 오류에서도 증거 회수를 시도 |
| `FAILED_CONFIRMED` | CLI 실패 후 로컬 대상 Session 부재, 서버 세션·할당 0과 표시 사용률 `0.00/hr`를 명확히 확인. Bootstrap에 진입하지 않은 경로에서 Download 생략 사유를 기록 |
| `UNKNOWN` | 조회·파싱·일치 범위가 불확실하거나 할당 명령 상태가 모호함. 회수와 안전한 Cleanup 유지 |

각 상태 조회의 명령·시각·종료 코드·stdout·stderr·파싱 결과를 권한 제한된 Run 기록에
남긴다. Stop은 해당 Session에 한 번만 호출하며 다른 Session을 자동 종료하지 않는다.
Stop 뒤 서버 상태를 별도로 대조한다. 실패 또는 불확실하면 수동 확인 상태로 종료하고
Cleanup 오류를 원래 실행 오류에 덧붙인다. 성공과 실패 양쪽에서 소비된 Claim을 보존한다.
`FAILED_CONFIRMED`는 서버 조회 시점의 관측이다. 지연된 할당의 부재나 누적 비용을
보증하지 않으며 CLI 사용률은 표시 정밀도로 파싱한다.
[Baseline Launcher](../../experiments/runners/baseline_launch.py),
[원격 Bootstrap](../../experiments/runners/remote_bootstrap.py),
[원격 Job](../../experiments/jobs/growth019_baseline.py).

설치된 CLI 0.7.5는 기존 사용자 `~/.config/colab-cli/settings.json`의 JSON Boolean
`"enable_update_check": false`로 자동 PyPI 조회를 끈다. 운영자가 해당 필드를 확인하고
유효한 JSON 및 기존 필드를 보존해 설정한다. Launcher는 파일을 읽기 전용으로 읽고
설치된 CLI의 전체 `Settings` 모델에서 값이 유지되는지 확인한다. `last_check` 또는
`latest_version`의 형식 오류 등으로 CLI가 기본 설정으로 복귀할 경우 Launcher는
실행을 차단한다. 최신 CLI·패키지·사용자 설정 변경은 이번 작업 범위 밖이다. CLI
0.7.5, requests 2.34.2, google-auth 2.62.1, urllib3 2.8.0 및 기존 지문 검증을 유지한다.
실제 PyPI 연결은 검증 대상에서 제외했다.
[CLI 게이트](../../experiments/runners/validation_cli_environment.py).

운영자는 CLI 토큰 파일의 접근 권한을 소유자 중심으로 최소화하고 회사 운영 규칙을
적용한다. 권한 점검 중 토큰의 내용을 읽거나 출력하는 단계는 필요하지 않다.

## Windows와 WSL의 UTC 사전 점검

승인 활성화 직전과 실제 GPU 할당 직전에 지정 회사 WSL 환경에서 다음 순서로 확인한다.

1. Windows PowerShell에서 `w32tm /query /status`로 동기화 상태와 시간 동기화 원본을
   확인한다. 조회 실패, 동기화 여부 불확실, 동기화 실패 시 작업을 중단한다.
2. 같은 PowerShell의 `[DateTimeOffset]::UtcNow.ToString("o")`와 지정 WSL의
   `date -u +'%Y-%m-%dT%H:%M:%S.%NZ'`를 가능한 가까운 시점에 실행한다. 두 UTC,
   측정 시각, 동기화 상태 및 UTC 차이를 실행 준비 기록에 남긴다.
3. Windows 동기화 상태가 확인되고 두 UTC의 절댓값 차이가 **30초 이하**일 때만
   진행한다. 30초 초과, 조회 실패, 비교 결과 불확실 시 작업을 중단한다.

두 시계의 일치는 절대 UTC 정확성을 보장하지 않는다. 기존 감사 기록에서 제시된 WSL
14분 오차 추론은 Claude 웹 추가 검토에서 철회됐다. 기록 시각의 표기 오류 가능성은
있으나 실제 원인과 시계 오차는 입증되지 않았다. 위 절차는 운영 점검이며 외부 NTP
의존성, 자동 시간 Gate 또는 시스템 시각 변경을 추가하지 않는다.

Baseline Bootstrap은 시작 시 원격 UTC를 관측해 기존 실행·Job Manifest에
`bootstrap_clock_observation`을 기록한다. 승인된 할당 시작 UTC, 원격 관측 UTC와
부호 있는 `difference_seconds`(원격 UTC − 할당 시작 UTC)를 담는다. 차이에는 할당과
전송, Bootstrap 진입 지연 및 시계 차이가 함께 포함된다. 이 필드는 진단 전용이며
시간·Claim·연구 실행 판정과 호출 예산은 기존 검사를 적용한다.

## 이후 재승인 검증

순서는 **최종 독립 감사·GPT 검토 → 사용자 Commit·Push → Git과 감사 지문 대조 →
Anchor 등록 → 개인 권한 제한 백업과 SHA 기록 → 승인 활성화**다. 감사에서 확정한
기준이 `main`에 반영된 뒤 검증값을 지정 WSL의 Git 디렉터리
`mindscopex-baseline-audit.json`에 운영자가 보존한다. 파일 소유자는 실행
사용자이고 모드는 `0600`이다. 필드는 `schema`(2), `commit`, `authorization_id`,
`draft_sha256`, `source_content_sha256`, `config_sha256`, `criteria_sha256`,
`reference_sha256`이다. 도구는 승인된 remote의 로컬 추적 이력과 HEAD의 공통 조상인지,
지문들이 기준 Commit의 PENDING Draft Git Blob에 결합되는지 검증한다. 도구가 해시의
독립 감사 출처를 자동 증명할 수 없으므로 기준 파일은 독립 감사 및 사용자 통제로 관리한다.

```bash
python3 -m scripts.verify_reapproval --stage pending \
  --authorization growth019-baseline-20261210-l4-r2
```

`pending` 이후 `finalized`, `registered`, `pre-execution` 단계에 같은 도구를 사용한다.
마지막 단계는 실제 Git fetch와 HEAD 검증을 수행하며 Colab을 호출하지 않는다.
재승인에서는 연구 지문·범위·예산·환경과 기존 승인 이력을 대조한다. 변경은 해당
승인 파일, 지정 가이드 및 append-only 일지 범위만 허용한다. `research/audits/` 및
`research/reviews/`는 경량 변경 허용 목록 밖에 있으므로 감사 기록은 기준을 확정하기
전에 반영한다. Reference 변경은 문서 경로라도 승인 범위를 벗어난다. 초기 v2 구현과
이번 보완은 독립 감사 대상이다. 도구가 사용자
승인을 생성하거나 실행 준비 상태로 전환하지 않는다.
[재승인 검증 도구](../../scripts/verify_reapproval.py).

이번 PENDING ID `growth019-baseline-20261210-l4-r2`와 Session
`mindscopex-growth019-baseline-20261210-r2`는 기존 저장소 승인·Claim·Session 기록과
충돌하지 않아 채택했다. 기존 승인 `growth019-baseline-20261209-l4`는 이미 소비됐으며,
이름 변경 및 구형 승인 파일 복사로 실행할 수 없다. 사용자 실제 승인과 Commit·Push는
검토 후 별도 작업이다. A안의 다중 시도, Parent/Sub-Claim, 15분 간격, 최대 3회 및
잔류 할당 Gate는 후속 설계 후보다. NV1·NV3 `NOT VERIFIED`, NV2 `UNKNOWN`과
기존 NV-A/B/C의 증거 한계를 유지한다.

아래 실행 예시는 해당 PENDING 후보가 후속 감사·사용자 승인·활성화와 직전 상태
검증을 모두 마친 뒤 지정 회사 WSL에서 사용할 형식이다. **현재 실행 불가** 상태다.

```bash
bash experiments/run_colab.sh experiments/configs/growth019_baseline_l4_2b.toml \
  --authorization growth019-baseline-20261210-l4-r2 \
  --session mindscopex-growth019-baseline-20261210-r2 \
  --gpu L4 --allocation-attempts 1 --allocation-retry-delay 0 --exec-timeout 900
```

원격 Claim의 시간·ID·지문 검사는 전달된 증거의 자기 일관성을 검사한다. 로컬 Launcher는
회수한 Manifest를 자신이 기록한 Claim과 대조한다. Ledger 삭제, 다른 PC, 과거 Checkout은
여전히 운영상 통제 대상이다.

## CPU 검증 결과

| 검증 | 최종 결과 |
|---|---|
| P0-01 Git fetch·최신 HEAD | 로컬 Bare Remote에서 최신 동기화, 갱신 후 stale HEAD, fetch 실패, 지정 외 remote, Detached HEAD 대조 |
| P0-02 승인 Git Blob | 미추적 파일 거부, 세 승인 파일을 일관되게 바꿔도 Git Blob 대조에서 거부 |
| P0-03 승인 유효기간 | 고정 Clock으로 PENDING, 시작 전, 미래 승인, 만료, 시간대·형식·72시간 경계 확인 |
| P0-04 승인 파일 구조 | 허용 외 파일·하위 디렉터리, 불완전한 승인 세트, Symlink, 경로 탈출, 중복 키, 복제된 구형 파일 거부 |
| P0-05 연구 지문 | 연구·테스트·Config·Criteria·Reference 변조 시 차단. 서로 다른 실행 승인, Session, 시간창과 상태에서 연구 지문 동일 |
| P0-06 Claim 동시성 | 같은 ID의 배타 생성 1건, 두 번째 생성 거부, 다른 ID의 호스트 잠금 경쟁 차단 |
| P0-07 원격 결합 | 선택된 파일의 Archive, 렌더링한 Bootstrap, Runtime Claim 및 성공 Artifact 지문을 대조. 변조·Archive 경로 탈출 거부 |
| P0-08 할당 실패 후 안전 처리 | 49회 회수 후보가 있던 실패는 명확한 미할당 관측에서 Download 0회. `UNKNOWN` 회수·Stop 및 사후 검증 유지 |

전체 CPU 회귀는 동일 연구 지문의 세 격리 상태에서 수행했다. A는 승인 디렉터리 0개,
B는 PENDING 1개, C는 Mock APPROVED 1개다. 세 상태 모두 수집 906, PASS 900, SKIP 6,
FAIL·ERROR 0이다. 수집 ID·PASS·SKIP ID 및 Skip 이유가 일치했고, 각 상태에서 subtest
714개가 통과했다. 기존 Baseline 31, 신규 정책·Launcher 36, 기존 Validation-only
107개가 통과했다. 같은 pytest 설정의 기준 Commit 수집은 870개였다. 과거 감사의
867개는 해당 감사의 집계로 보존한다.

이전의 KST 날짜 고정 하한 테스트는 UTC 시간창·등록·실행의 거부 조건 검증으로 대체했다.
이전의 Launcher 오류 시 회수·Stop 테스트는 같은 부작용을 확인하는 파라미터화 시험으로
옮기고, Upload·Job·회수·Stop 오류 및 원래 오류의 보존을 검증했다. 두 기존 ID의 대응
시험과 추가 ID는 CPU 비교 기록에 남겼다. 전체 회귀 최초 시도 4건의 실패는 테스트
복사본의 Git 메타데이터 2건과 구형 Bootstrap 입력 호환성 2건이었다. Git 초기화와
구형 입력을 유지하는 분기로 해결했고, Source 지문이 바뀐 PENDING Draft를 재계산했다.

격리 복사본에서 fetch 제거, 최신 HEAD 비교 제거, 승인 Blob 비교 완화, UTC 시간창 검사
제거, 승인 파일명·구조 검사 제거, 연구 지문 결합 제거, Reference SHA 대조 제거, 구형
승인 ID 검사 제거, Claim `O_EXCL` 약화, `FAILED_CONFIRMED` 완화, `UNKNOWN` Cleanup
제거, 원격 Claim 비교 제거, 재승인 변경 범위 검사 제거 등 변이 13개를 검출했다.
`compileall`, 설치 CLI Offline Preflight 11개, 실제 PENDING Draft를 사용한 CPU
Dry-run과 실행 경로 거부도 통과했다. Dry-run Archive는 533개 항목이며 Colab 호출과
Claim 생성은 각각 0회였다. Archive에서 구형 Validation-only 활성 슬롯이 닫힌 것도
확인했다.

최종 테스트·변이·Dry-run은 Linux 사용자·네트워크 네임스페이스에서 실행했다. Python
감사 훅으로 네트워크 연결과 실제 Colab CLI 진입을 차단했고 최종 Guard 기록에서 차단
이벤트는 없었다. 최초 개발 진단 일부에는 동일한 네임스페이스 기록이 없어 해당
진단에 대한 외부 통신은 독립적으로 확인되지 않았다. 기존 NV2도 그대로 유지한다.

| PENDING 지문 | 값 |
|---|---|
| Draft SHA-256 | `742779e006745e0d1f53c9b9e8e0ed4bf1d7cb121a78a0ac65f1462eeef137dc` |
| Research Source SHA-256, 521개 | `5b2d6e118eb1b24d316404a1a6ea4085782d7fb9dfe13915c309081d93a4fb87` |
| Config SHA-256 | `fae9bdcf0e15b480fc39a149c3569c96fdcc6aae636f42a4e7f523768a60bef0` |
| Criteria SHA-256 | `90ee14befdd420be963e90acacac0087a1cb685550b7acd52a437098b11c30ef` |
| Reference SHA-256, 13개 | `28dd4fe0951b654fb46a14c60b7943a4e7b607ae2dfd9ad0cbcfe55e33102265` |
| CPU Dry-run ZIP SHA-256 | `1a127dc4d9b05fb8b1683a95812283b9dbe8120b6bfa3b5f7849d553ee11473b` |

Claude Code 독립 감사에는 실제 PENDING 지문과 충돌 조회, 연구 범위·예산 및 이전 결과,
Git과 시간창의 실패 경계, Archive와 원격 Claim, `UNKNOWN` Cleanup, 상태별 ID 목록과
변이 증거를 포함한다. 실제 회사 WSL에서 최신 승인 Commit을 불러오는 운영 검증,
Colab 서버 지연·조회와 L4 실행은 이번 CPU 검증 범위 밖이다.

## Notebook R3 수동 실행 절차 후보 · HOLD

독립 차분 감사와 새 PENDING Draft 확정, 사용자 Commit·Push, R3 Anchor 등록, 시간창과
위험 수락 확정, 사용자 신규 GPU 승인, 활성화 Commit·Push 및 직전 검증이 차례로
완료된 뒤에만 사용할 예시다. 기존 R2 승인·Claim은 소비 상태로 보존한다.

```bash
bash experiments/run_colab.sh experiments/configs/growth019_baseline_l4_2b_notebook_r3.toml \
  --authorization growth019-baseline-20261210-l4-r3 --execution-mode notebook_manual \
  --gpu L4 --allocation-attempts 1 --allocation-retry-delay 0 --exec-timeout 900
```

1. 운영자는 지정 WSL에서 승인, UTC, Git과 Archive 지문, CLI 환경 및 서버 빈 상태를 확인한다.
   Launcher가 Claim을 소비한 뒤 `ready`를 입력하는 시점에 서버 빈 상태와 유효기간을
   다시 확인한다. 같은 운영자는 허용된 Notebook에서 L4를 한 번만 연결한다.
2. WSL에서 생성한 권한 제한 Bootstrap의 텍스트만 해당 Notebook 셀에 복사한다.
   Bootstrap은 활성화 Commit을 clone해 ZIP을 재현하고 WSL 지문과 대조한다. 회사 승인
   범위의 텍스트와 결과 파일 다운로드를 사용하며 실행 메타데이터의 공개 저장을 금지한다.
3. Bootstrap의 900초는 진입부터 프로세스 그룹 종료까지의 예산이다. 기한에 도달하면
   가능한 실패·부분 증거를 보존한다. 사용자는 결과 ZIP을 다운로드한 뒤 런타임을
   직접 삭제하고 WSL의 마무리 확인에 응답한다. 런타임 수명·CU 상한은 별도이며 종료
   확인은 서버 세션과 할당·사용률 관측에 근거한다.
4. WSL에서 다운로드 원본과 새 회수 디렉터리를 보존한다. 기술 판정과 ZIP 검증,
   수동 삭제 이후 서버 빈 상태를 각각 기록한다. 서버 상태가 불명확하면 미종결 인계가
   유지되며 다른 Baseline 실행과 재승인 검증이 차단된다.

WSL이 끊겼으면 같은 Config·승인·모드·한도로 위 명령에 `--notebook-finalize deleted`와
필요한 경우 `--notebook-archive <다운로드-ZIP>`, `--notebook-archive-sha256 <관측값>`,
`--notebook-archive-bytes <관측값>`을 추가한다. 확인된 사용자 클릭 UTC는
`--notebook-click-at-utc`로 기록할 수 있다. 실제 할당을 시도하지 않고 인계를 취소했다면
`--notebook-finalize cancelled`를 사용한다. 취소·실패·만료 후에도 Claim은 소비 상태다.

같은 런타임의 중복은 Bootstrap·Runtime Ledger로 차단한다. 다른 런타임에서 복사된
텍스트의 재생 차단은 검증되지 않았다. 신뢰된 사용자 1회 조작과 WSL 미종결 인계 차단이
이 경로의 운영 통제다.

### Notebook R3 PENDING 등록 이후 운영 경계

- 실제 승인된 Notebook에서 `COLAB_RELEASE_TAG`가 있으면 관측 UTC와 관측 단계
  (Bootstrap 전 또는 설치 후 모델 로드 전)를 함께 비공개 증거로 기록한다. 현재
  진단 근거는 CPU 의존성 관측까지이며 `COLAB_RELEASE_TAG`의 정확한 값과 실제 R3
  GPU 태그는 미확인이다. 변수가 없거나 확인하기 어려우면 `UNKNOWN` 또는
  `NOT VERIFIED`로 기록한다. 이 값은 관측용이며 Criteria 및 실행 게이트를 그대로
  적용한다. 전체 환경 변수와 인증정보는 출력하지 않는다.
- Supervisor가 표시한 `/content/.mindscopex-notebook-*`에서 `bootstrap.log`와
  `process_status.json`을 가능한 경우 허용된 다운로드로 별도 회수한다. 앱이 결과
  ZIP을 정상 작성했는지와 관계없이, 이 파일들의 원본 바이트 SHA-256·회수 UTC·실행
  결합 근거를 비공개로 보존한다. 연구 ZIP, 부분 결과 및 실패 기록과 구분한다.
  `TIMEOUT`·`FAILED`는 연구 성공으로 분류하지 않으며 evidence가 없거나 종료가
  확인되지 않으면 `UNKNOWN`으로 남긴다. 900초 프로세스 제약은 유지한다.
  런타임 삭제와 별도 서버 빈 상태 확인을 거쳐야 미종결 예약을 닫을 수 있다.
  셀 중단이나 프로세스 종료 로그는 GPU 반환 또는 CU 상한의 증거로 쓰지 않는다.
- 예약 생성 후 Claim 기록 전에 WSL이 중단되면
  `results/.notebook_baseline_reservation/active.json`이 남을 수 있다.
  기존 호스트 락은 `results/.baseline_execution.lock`이고 Launcher Claim은
  `results/.authorization_claims/`에 기록된다. `finish()`는 예약과 실제로 소비된
  Claim의 결합을 요구하므로 Claim이 없으면 일반 마무리로 해소할 수 없다. 서버 상태,
  Claim 소비, in-flight·락·예약 및 증거를 읽기 전용으로 조사한다. 불명 상태에서는 새
  승인과 실행 차단을 유지한다. 예약·락의 임의 제거, 자동 정리, Claim 재사용·소비
  해제, 새 승인에 의한 우회를 금지한다. 정리가 필요하면 증거와 정확한 경로·상태·영향
  범위를 보존하고 사용자 별도 승인 후 최소 범위의 조치와 후속 검증을 수행한다.
- 실제 R3는 감사된 PENDING Commit·Push와 해당 Commit에 결합한 신규 R3 Anchor,
  공식 pending 게이트, 유효기간과 위험 수용, 명시적 사용자 Approval 및 활성화
  Commit·Push를 거친다. 실행 직전 회사 CA/TLS, Git, 승인된 CLI 5,220개 읽기 전용
  대조, 미소비 Claim, 서버 idle을 확인한다. 활성화 Commit 고정과 Archive 재현, 설치
  후 모델 로드 전 검사와 기존 모델 로드 후 검사, 수동 L4 단일 실행·다운로드·삭제 및
  서버 종료 확인을 유지한다. F1 잔여 위험은 R3 승인에 다시 명시한다.
- 실제 R3 ZIP, 설치 이후 L4 환경, 연구 결과, GPU 반환, CU 상한 및 다른 런타임의
  재생 차단은 미검증이다. 동일 사용자의 1회 조작과 영속 예약은 운영 통제다.
  R3 연구 결과는 기존 A100 Reference와 기존 판정 범주로 비교한다. Notebook 전용
  변조 대조의 영구 회귀 시험 추가는 별도 후속 작업이다.
