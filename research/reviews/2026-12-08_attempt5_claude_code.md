# 2026-12-08 Attempt5 Claude Code 독립 감사

감사 기준은 Git HEAD `e85f115bab03570a47e2991d67c980158262e0e7`와 그 위의 미커밋
Attempt5 변경분이다. 사용자 전달 자료에 따르면 Claude Code는 실행 소스·정책·테스트와
증거를 읽기 전용으로 점검했다. 판정은 **CPU 구현 GO, PENDING Commit 조건부 GO,
실제 GPU NO-GO**였으며 Critical 0, High 0, Medium 1, Low 5건이었다. GPT는 후속
보완을 채택했고 Claude 웹은 보완 지시서 v1.1에 **GO**를 부여했다. 이 판정의 출처는
사용자가 전달한 감사 내용과 최종 지시서다.

Codex는 양쪽 원본 patch와 보완 시작 작업 트리의 patch가 같은 SHA-256임을 대조했다.
독립 감사의 14개 대상 해시가 모두 보완 시작 시점과 일치했다. 독립 시험 로그에서
Validation-only 72 PASS(2.835초), 전체 801개 중 795 PASS / 0 FAIL / 0 ERROR / 6
SKIP(19.630초)을 확인했다. 기존 Codex 결과와 개수·판정이 일치한다. 신규 테스트 11개를
포함한 기존 Attempt5 시험이 독립 재실행 범위에 포함됐다. 보완에서는 추가한 8개 시험을
별도 실행하고 Validation-only와 전체 CPU 회귀를 다시 실행했다.
[감사 대상 SHA-256](../audits/2026-12-08-attempt5-pending/claude-audited-files.sha256),
[감사 증거 목록](../audits/2026-12-08-attempt5-pending/README.md).

| 항목 | 심각도 | 근거와 영향 | GPT 판단과 실제 보완 |
|---|---|---|---|
| A5-M1 | Medium | CLI 설치 파일과 캐시 시각은 09:46:52~53 KST다. 이전 일지의 패키지 및 Artifact 보존 주장을 초기 시점까지 넓혀 읽을 수 있었다. | 채택. 터미널 기록과 파일 시각, 대화 시간의 출처를 구분했다. 동일 설치 사건·정확한 실행 주체는 미확인으로 두고, 1,162개 해시 비교를 10:46:33 KST 이후로 한정했다. |
| A5-L1 | Low | 최초 감사에서 `ls` 출력이 `head -30`으로 잘려 Claude Code가 Codex `guard/`를 빈 디렉터리로 잘못 판단했다. `sitecustomize.py`는 최초 감사 전인 2026-12-08 10:52:06 KST에 생성됐다. | 채택 후 N-L1에서 정정. 차분 감사에서 최초 감사 이후 해당 파일 변경이나 증거 변조가 발견되지 않았다. 초기 Codex 시험에서 이 guard를 실제 사용했는지는 미확인이다. 각 시험의 guard와 로그를 해당 실행의 증거로 보존했다. |
| A5-L2 | Low | 비WSL, WSL 배포판 표시 누락, 실행 주체·환경 정책 누락, 비유한·비양수 Timeout의 명시 시험이 없었다. | 채택. 8개 시험에 실제 검증 함수를 사용했다. CLI 탐색·원격 호출·Claim·할당에 진입하지 않는 것을 확인했고 기존 Assertion을 유지했다. |
| A5-L3 | Low | CLI 재설치와 자동 업데이트는 복구한 의존성을 바꿀 수 있다. | 채택. 복구부터 GPU 실행 종료까지 재설치·업그레이드·자동 업데이트·의존성 변경 금지와 변경 시 재검증 절차를 가이드에 추가했다. |
| A5-L4 | Low | 새 세션의 가중치 다운로드와 모델·SAE 로딩 시간을 실측하지 않아 900초의 충분성은 미확인이다. | 채택. `--exec-timeout 900`을 유지하고 시간 초과 시 회수·정리와 재시도·재할당 금지를 명시했다. |
| A5-L5 | Low | 캐시 `2.62.1`의 Preflight 11 PASS 기록은 남았으나 정확한 명령과 transport import 경로를 확인할 수 없다. | 채택. 캐시 격리를 부분 확인으로 기록하고, 향후 복구 환경의 실제 버전·import 경로·지문·Preflight·Launcher Gate를 검증하도록 했다. |

Claude Code 보고에는 독립 시험에서 감사 훅 활성화 13개 프로세스와 소켓·DNS 연결 시도 및
실제 Colab 실행 0건이 기록돼 있다. 독립 guard 로그에서 활성화 13줄, 일반 subprocess
35줄, 소켓·DNS 및 Colab 차단 기록 0줄을 대조했다. `unshare -rn` 실행 조건은 사용자
전달 감사 기록에 근거한다. 이번 Codex 재검증은 별도 네트워크 Namespace와 감사 훅을
사용했다. 새 로그는 과거 Codex 실행을 소급해 입증하지 않는다.
[독립 guard 실행 기록](../audits/2026-12-08-attempt5-pending/claude-guard.log),
[이번 재검증 guard 기록](../audits/2026-12-08-attempt5-pending/followup-test-guard.log).

기존 실행 소스 세 파일과 Draft·Config의 해시는 독립 감사 시점과 일치한다.
`ATTEMPT5_APPROVED_SHA=None`, `ACTIVE_AUTHORIZATION=None`, PENDING 및
`allocation_authorized=false`, `execution_ready=false`를 확인했다. CLI 불일치와
Attempt3·4 사용 이력 `UNKNOWN`, 실제 A100 Runtime 5단계 미검증 상태가 남아 있다.
Commit 전 재감사는 보완 변경분, 동결 파일 해시, 일지 append-only, 증거 무결성과
민감정보 검사 결과를 대상으로 한다.
[운영 가이드](../guides/attempt5_pending_validation.md),
[연구 일지](../journal/2026-12-08.md).

## 최종 차분 감사 및 PENDING Commit 판정

2026-12-08 Claude Code 경량 차분 감사 **GO**, 사용자 전달 GPT 최종 판단 **PENDING
Commit GO**, 실제 GPU **NO-GO**다. 차분 감사의 Critical·High·Medium은 각각 0건이며,
새 Low 2건은 N-L1 관찰 오류 정정과 N-L2 후속 증거 백업이었다. A5-M1의 근거 범위 문제는
해소됐고 A5-L1~L5 보완은 완료됐다. N-L1은 위 A5-L1 항목에 정정했으며 N-L2는 아래 개인
백업으로 처리했다.

| 검증 | 결과 |
|---|---|
| Claude Code 독립 재실행 | 신규 거부 경로 8 PASS, Validation-only 80 PASS |
| Codex 전체 CPU 회귀 | 809개 중 803 PASS, 0 FAIL, 0 ERROR, 6 SKIP |
| Claude Code Mutation | 격리 복사본에서 Timeout 검사를 제거하자 4개 실패, WSL 검사를 제거하자 2개 실패, actor·환경 검사를 제거하자 2개 실패 또는 오류. 원본 조건의 대조군은 8 PASS. |

이번 차분 감사의 독립 재실행 범위는 신규 시험과 Validation-only다. 전체 809개 수치는
기존 Codex 결과다. 차분 감사에서 동결 파일 5개 및 최초 감사 원본 증거 14개의 SHA-256
일치와 민감정보 검사 통과를 보고했다. Codex는 최초 원본 14개의 현재 바이트를 기존 백업과
재대조하고, 기존 개인 백업 27개 및 Git 보존 후보 목록의 25개 SHA-256을 다시 검증했다.
[동결 파일 해시](../audits/2026-12-08-attempt5-pending/followup-preservation.log),
[Git 보존 후보 SHA-256](../audits/2026-12-08-attempt5-pending/SHA256SUMS).

후속 원본 34개(Codex 22개, Claude Code 12개)와 기존 감사 대화에서 발췌한 최종 보고서·
출처 기록 2개를 기존 개인 백업 아래 `pending-final-0zj9icca/`에 보존했다. 파일 36개의
크기와 SHA-256을 대조했고 디렉터리 `0700`, 파일 `0600`을 확인했다. 큰 Mutation
복사본은 변경 파일 세 개만 선별했다. 백업의 `SHA256SUMS`에 독립 재실행·guard 로그,
Mutation 변경 파일과 보고서 발췌의 지문이 있다.

PENDING Commit 차단 사항은 없다. Attempt5 승인 상태는 PENDING이며 Attempt3·4 사용
이력은 `UNKNOWN`이다. CLI 버전·Fingerprint 불일치와 실제 Runtime 5단계 미검증 상태를
유지한다.
