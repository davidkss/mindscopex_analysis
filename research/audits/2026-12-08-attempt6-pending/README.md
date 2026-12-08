# Attempt6 PENDING 감사 증거

기준 HEAD는 `c7e4944fbe9d1c853403298e3e40e8e9e7ca3189`다. 시작 작업 트리의
전체 Patch SHA-256 `2b2ca1dcdb127f26ca2082fa84a29990d87aa5e03d5e58fd8473303b4c288ffe`와
독립 감사 당시 1,604개 파일의 SHA가 모두 일치했다.
[Claude Code 독립 감사](../../reviews/2026-12-08_attempt6_claude_code.md),
[Claude 웹 검토 기록](../../reviews/2026-12-08_attempt6_claude_web.md).

개인 백업은 `$HOME/ai/evidence_backup/mindscopex_attempt6_20261208/`에 있다.
초기 증거 41개를 사용자 전용 권한으로 복사했다. Codex `evidence.sha256`의 23개,
그 목록과 보호 스냅샷·스크립트 3개, §11 원본 전체 시험 로그 1개, Claude Code 원본 14개를
포함하며 원본과 복사본의 크기·SHA-256이 모두 일치했다. 원본 Patch, 로컬 경로·인자와
상세 시험 출력은 개인 백업에 보존한다.

## 증거와 확인 범위

| 증거 그룹 | 파일 | 확인 범위 |
|---|---|---|
| §11 Codex | `section11-full.log` | 부분 구현 당시 전체 817개 중 811 PASS·6 SKIP |
| v2.2 Codex | `codex-validation.log`, `codex-full.log`, `codex-guard-*.log`, `codex-dry-*.log`, `codex-preservation.log` | 초기 102 PASS, 전체 825 PASS·6 SKIP, 자가시험과 보호 스냅샷, 두 Dry-run |
| Claude Code 독립 감사 | `claude-validation.log`, `claude-full.log`, `claude-mutation.log`, `claude-guard*.log`, `claude-guard.py.txt`, `claude-dry-*.log` | 102 PASS, 전체 825 PASS·6 SKIP, Mutation 14종, 독립 guard와 두 Dry-run |
| 설치 환경 읽기 전용 검증 | `claude-gate.log`, `claude-preflight.log`, `audit-prefix-check.tsv` | 독립 감사 시점 Attempt6 Draft Gate PASS, Preflight 11 PASS, 보고서 증거 SHA 접두부와 보존 원본의 전체 SHA 비교 |
| 후속 Codex | `followup-targeted-*.log`, `followup-validation.log`, `followup-full.log`, `followup-mutation.log`, `followup-cpu.log` | 정책 35개·하드웨어 11개 표적 통과, 107 PASS, 전체 830 PASS·6 SKIP, Mutation 17종, compileall |
| 후속 격리 검증 | `followup-guard*.log`, `followup-guard.py.txt`, `followup-dry-*.log`, `followup-preservation.log`, `frozen-files.tsv` | 소켓·DNS·CLI 차단, 두 Dry-run ZIP CRC와 11·12개 파일 바이트, 보호 파일 1,207개 및 Journal 접두 |

Claude Code가 보고한 SHA 접두부와 크기는 guard 스크립트를 포함해 14개 중 13개에서
현재 보존 원본과 일치했다. 예외인 `guard_mut.log` 현재 전체는 3,862바이트이고 SHA-256은
`1d1d4e3845fa566dd4422cbb4d75b373aa7c400361c3e6870d246a87c8d89c24`이다.
첫 1,931바이트의 SHA-256은
`534bd65462df27c0ac3331752be84766ed42285f72bc9f98ef4b42881cd9fe8a`로 보고서
접두부와 일치한다. 두 1,931바이트 구간은 바이트가 같았다. 원본 전체와 정제본에 두 구간을
유지했다. 중복이 생긴 경위는 확인되지 않았다.

## 정제와 무결성

자격 증명, 인증 토큰·헤더·Cookie, 개인 식별자, 로컬 경로, 내부망 URL·IP 및 업무 데이터
패턴을 검사했다. CPU 로그는 테스트 이름·판정과 요약을 발췌하고 PASS·FAIL·ERROR·SKIP
집계를 대조했다. Guard는 원본 이벤트마다 이벤트 종류 한 줄을 보존해 수를 유지했다.
Dry-run·환경 검증의 로컬 경로와 신원 표시를 가렸다.

`evidence-origins.tsv`는 후보 파일, 원본 그룹·이름·전체 SHA-256 및 변환을 기록한다.
`byte-identical`은 바이트 동일, `unittest_records`는 결과 발췌, `guard_events`는
이벤트 열 발췌, `redact_paths`는 경로·신원 가림이다. `SHA256SUMS`에는 최종 보존
후보 및 관리 파일의 지문이 있다.

```bash
cd research/audits/2026-12-08-attempt6-pending
sha256sum -c SHA256SUMS
```

Attempt6는 PENDING이고 실제 GPU 실행은 NO-GO다. 후속 차분 감사에는 최초 감사 이후의
N6-L1~L3 변경, 동결 파일 SHA, 두 실행의 증거 출처 및 `guard_mut.log` 대조를 사용한다.

## 최종 경량 차분 감사 확인

2026-12-08 KST 기준 HEAD는 `c7e4944fbe9d1c853403298e3e40e8e9e7ca3189`다.
GPT와 Claude 웹은 Claude Code 최종 경량 차분 감사의 판정을 수용했다.
**CPU 구현 GO, PENDING Commit·Push GO, 실제 GPU 실행 NO-GO**다.
Critical·High·Medium·Low 발견 사항은 모두 0건이다.

최종 차분 감사에서 최초 보고의 `guard_mut.log`가 당시 1,931바이트였으며, Claude Code가
동일 Mutation을 재실행하며 같은 경로에 로그를 이어 써 3,862바이트가 됐음을 확인했다.
앞뒤 1,931바이트 구간의 SHA-256은
`534bd65462df27c0ac3331752be84766ed42285f72bc9f98ef4b42881cd9fe8a`로 일치한다.
차분 감사는 다른 작업자에 의한 변경, 검증 결과 과대 집계 및 증거 무결성 훼손이 없음을
확인했다. 원본 전체를 보존했으며 이 건은 Commit을 차단하지 않는다.

재발 방지 규칙은 다음과 같다. 로그 경로는 실행마다 고유하게 지정하고, 크기와 SHA-256
측정은 마지막 쓰기가 완료된 후 수행한다.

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

최종 차분 감사의 원본 로그 5개, Mutation 스크립트 1개와 스냅샷 2개를 기존 Attempt6
개인 백업의 새 하위 디렉터리에 보존했다. 여덟 파일의 크기와 SHA-256을 대조했다.
이 증거는 개인 백업에 보존한다.

`ATTEMPT6_APPROVED_SHA=None`, `ACTIVE_AUTHORIZATION=None`, `authorization_status=pending`,
`allocation_authorized=false`, `execution_ready=false`를 유지한다.
[최종 검토 기록](../../reviews/2026-12-08_attempt6_claude_code.md).
