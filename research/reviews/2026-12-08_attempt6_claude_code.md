# 2026-12-08 Attempt6 Claude Code 독립 감사 및 후속 보완

## 독립 감사 결과

기준 HEAD는 `c7e4944fbe9d1c853403298e3e40e8e9e7ca3189`이며, 최초 감사 대상은
수정 7개·미추적 5개의 v2.2 작업 트리다. Claude Code의 읽기 전용 감사 결과와 지시서의
전달 사항을 대조했다. 당시 판정은 **CPU 구현 GO, PENDING Commit GO, GPU NO-GO**다.
Critical·High·Medium은 0건이며 Low 3건이었다. GPT는 PENDING Commit 전 세 항목을
모두 보완하기로 결정했다.

| 독립 감사 항목 | 당시 결과 |
|---|---|
| 스냅샷 | 감사 전후 작업 트리 1,604개 경로의 SHA-256 일치 |
| Validation-only | 102 PASS |
| 전체 CPU | 831개 중 825 PASS, 0 FAIL, 0 ERROR, 6 SKIP |
| Mutation | 독립 검증에서 변이 14종 검출 |
| 퇴역 차단 | 격리 모의 활성화에서 기존 승인 6개의 Launcher·Job·Runtime·Claim 24개 경로 차단을 별도 확인 |
| CLI | 설치 환경에서 Attempt6 Draft Gate PASS, Preflight 11 PASS, Fingerprint 6/6 일치 |
| 연구 범위 | Margin·Score·Candidate·First Divergence 및 연구 측정 로직 변경 없음 |

사용자 요청에 따라 독립 감사의 수치와 판정은 해당 시점의 기록으로 보존한다.
[독립 Validation-only 로그](../audits/2026-12-08-attempt6-pending/claude-validation.log),
[독립 Mutation 로그](../audits/2026-12-08-attempt6-pending/claude-mutation.log).

## Codex 후속 보완

| 발견 | 당시 근거 | 구현 및 재검증 |
|---|---|---|
| N6-L1 | 장치명은 완전 일치했지만 Capability는 8.0 이상을 허용했다. | L4에 `(8, 9)` 완전 일치를 적용했다. 8.0·8.6·9.0 등에서 BF16·다운로드·후속 단계 호출이 없었다. 종전 최소값으로 되돌리는 Mutation이 검출됐다. |
| N6-L2 | Timeout·Symlink·옵션·Runtime main 일부가 퇴역 Attempt4 활성 슬롯을 직접 대입한 Fixture를 사용했다. | 해당 시험을 실제 Attempt6 등록 함수와 격리 최종 정책·SHA를 사용하는 Fixture로 이전했다. A5의 기존 WSL·actor/env 거부와 퇴역 시험을 유지했다. Timeout 조건 제거로 4개가 실패했고, WSL 및 actor/env 제거로 각 조건의 Attempt5·6 시험이 실패 또는 오류를 보고했다. |
| N6-L3 | 기존 정규 회귀에서 모의 활성화 후 퇴역 승인 검증은 Claim에 집중됐다. | 6개 승인 각각의 Launcher·Job·Runtime·Claim 24개 조합을 정규 회귀로 확인했다. Gate, 원격 호출, 할당, Backend, subprocess는 각각 0회였고 격리 시험에도 퇴역 Claim 디렉터리는 생성되지 않았다. |

후속 검증은 Validation-only 107 PASS, 전체 836개 중 830 PASS·6 SKIP이었다.
종전 Mutation 14종에 L4 최소값 복원, 퇴역 Job Gate 제거, Attempt6 Symlink 검사 제거를
추가해 **17/17**을 검출했다. 대조군 64개는 통과했다. PENDING 및 격리 모의 활성화 Dry-run,
ZIP CRC·파일 바이트, 기존 보호 파일 1,207개 및 Journal 접두를 검증했다.
[후속 검증 로그](../audits/2026-12-08-attempt6-pending/followup-validation.log),
[후속 Mutation](../audits/2026-12-08-attempt6-pending/followup-mutation.log),
[동결 파일 SHA-256](../audits/2026-12-08-attempt6-pending/frozen-files.tsv).

개인 백업에서 Claude 증거 14개를 보고서의 SHA 접두부·크기와 대조했다. 13개가 일치했다.
`guard_mut.log`는 보고서의 1,931바이트와 실제 원본의 3,862바이트가 달랐다. 원본의
처음 1,931바이트가 보고서 SHA 접두부 `534bd654`와 일치했고, 나머지 1,931바이트는 첫
구간과 바이트가 같았다. 전체 원본을 그대로 보존했으며 중복이 생긴 경위는 미확인이다.
[증거 SHA 접두부 대조](../audits/2026-12-08-attempt6-pending/audit-prefix-check.tsv).

실제 GPU 실행은 NO-GO이며 Attempt6는 PENDING이다. 다음 검토 범위는 N6-L1~L3의
후속 차분과 증거 대조다.
[감사 증거 목록](../audits/2026-12-08-attempt6-pending/README.md).

## 최종 경량 차분 감사 결과와 수용

2026-12-08 KST 기준 HEAD는 `c7e4944fbe9d1c853403298e3e40e8e9e7ca3189`다.
GPT와 Claude 웹은 Claude Code 최종 경량 차분 감사의 판정을 수용했다.
**CPU 구현 GO, PENDING Commit·Push GO, 실제 GPU 실행 NO-GO**다.
Critical·High·Medium·Low 발견 사항은 모두 0건이다.

| 검증 항목 | 결과 | 출처 |
|---|---|---|
| `compileall` | PASS | Claude Code |
| 표적 테스트 | 64 PASS | Claude Code |
| Validation-only | 107 PASS | Claude Code |
| Mutation | 16/17 검출 | Claude Code |
| 전체 CPU 회귀 | 830 PASS, 6 SKIP | Codex |
| 전체 CPU FAIL·ERROR | 0 | Codex |
| Mutation | 17/17 검출 | Codex |

Claude Code에서 검출되지 않은 변이는 기존 최소 Capability 검사 제거였다. L4의
Capability 8.9 완전 일치 검사가 현재 승인 정책에서 같은 제약을 보장하므로 최종
차분 감사는 이를 Info로 분류했다. Codex와 Claude Code의 Mutation 집계는 각각의
실행 결과다.

최종 차분 감사에서 최초 보고의 `guard_mut.log`가 당시 1,931바이트였으며, Claude Code가
동일 Mutation을 재실행하며 같은 경로에 로그를 이어 써 3,862바이트가 됐음을 확인했다.
앞뒤 1,931바이트 구간의 SHA-256은
`534bd65462df27c0ac3331752be84766ed42285f72bc9f98ef4b42881cd9fe8a`로 일치한다.
차분 감사는 다른 작업자에 의한 변경, 검증 결과 과대 집계 및 증거 무결성 훼손이 없음을
확인했다. 원본 전체를 보존했으며 이 건은 Commit을 차단하지 않는다.

재발 방지 규칙은 다음과 같다. 로그 경로는 실행마다 고유하게 지정하고, 크기와 SHA-256
측정은 마지막 쓰기가 완료된 후 수행한다.

최종 차분 감사의 원본 로그 5개, Mutation 스크립트 1개와 스냅샷 2개를 기존 Attempt6
개인 백업의 새 하위 디렉터리에 보존했다. 여덟 파일의 크기와 SHA-256을 대조했다.
이 증거는 개인 백업에 보존한다.

`ATTEMPT6_APPROVED_SHA=None`, `ACTIVE_AUTHORIZATION=None`, `authorization_status=pending`,
`allocation_authorized=false`, `execution_ready=false`를 유지한다.
[보존 및 무결성 기록](../audits/2026-12-08-attempt6-pending/README.md).
