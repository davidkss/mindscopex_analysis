# Attempt5 PENDING 감사 증거

감사 기준 Git HEAD는 `e85f115bab03570a47e2991d67c980158262e0e7`이다. 초기 Codex
검증과 Claude Code 독립 감사의 전체 patch SHA-256은 둘 다
`7c725b60f3089971bdedfba763c9d6d9908f41fea817f1f4dacf20ed3ed32a35`였다.
후속 작업 시작 시 재구성한 작업 트리 patch도 일치했다. 실행 소스 3개와 Draft·Config는
독립 감사의 파일별 SHA, 후속 작업 시작 및 종료 SHA가 모두 같다.
[Claude Code 감사 기록](../../reviews/2026-12-08_attempt5_claude_code.md).

초기 원본 증거는 `$HOME/ai/evidence_backup/mindscopex_attempt5_20261208/`에 보존했다.
`codex/` 15개와 `claude-code/` 12개의 원본 및 복사본 크기·SHA-256이 일치했고, 사용자
전용 디렉터리와 파일 권한을 확인했다. 두 전체 patch, 초기 스냅샷, 감사 체크아웃 정보 및
아래 후보들의 원본은 개인 백업에서 확인할 수 있다. 지정 증거 파일은 모두 발견했다.
가상환경, 캐시, 컴파일 산출물과 Run 디렉터리는 백업 및 Git 후보의 범위에서 제외했다.

## 증거 목록

| 실행 | 파일 | 확인 범위와 정제 |
|---|---|---|
| 초기 Codex | `preflight-2.63.3.log`, `preflight-cached-2.62.1.log` | 두 Preflight의 11 PASS, 패키지 메타데이터와 합성 POST 결과. 로컬 경로를 가렸다. 캐시 시험의 정확한 명령과 transport 실제 import 경로는 기록에서 확인할 수 없다. |
| 초기 Codex | `validation.log`, `full.log` | 72 PASS 및 전체 801개 중 795 PASS / 6 SKIP. unittest 결과와 테스트 이름만 발췌했다. |
| 초기 Codex | `dry-pending.log`, `dry-mock-active.log` | PENDING과 모의 활성화 계획, ZIP 검증 출력. 로컬 경로를 가렸다. |
| 초기 Codex | `cli-fingerprints.json`, `preservation.log` | 네 패키지 버전, 여섯 지문 및 최초 해시 비교. 바이트 동일. 1,162개 보존 범위는 10:46:33 KST 스냅샷 이후다. |
| 초기 Codex | `codex-recovered-guard.py.txt` | 후속 작업 시작 때 원본 경로에서 발견한 스크립트. 바이트 동일. 감사 당시 디렉터리가 비어 있었다는 전달 기록과 관측 시점이 다르다. 초기 실행의 훅 이벤트 로그는 확인되지 않았다. |
| Claude Code | `claude-validation.log`, `claude-full.log` | 독립 72 PASS 및 전체 801개 중 795 PASS / 6 SKIP. unittest 요약 줄을 발췌했다. |
| Claude Code | `claude-guard.py.txt`, `claude-guard.log` | guard 스크립트는 바이트 동일. 로그는 실행 파일 경로와 인자를 가리고 이벤트 열을 보존했다. 활성화 13줄, 일반 subprocess 35줄, 소켓·DNS·Colab 차단 이벤트 0줄이다. 실행에 사용한 `unshare -rn`은 사용자 전달 감사 기록에 근거한다. |
| Claude Code | `claude-audited-files.sha256` | 처음 감사한 14개 파일의 SHA-256. 바이트 동일. |
| 후속 Codex | `followup-targeted.log`, `followup-validation.log`, `followup-full.log` | 신규 8 PASS, Validation-only 80 PASS, 전체 809개 중 803 PASS / 6 SKIP. unittest 결과와 테스트 이름만 발췌했다. |
| 후속 Codex | `followup-run-regression.sh.txt`, `followup-guard.py.txt`, `followup-run.log` | 실제 시험 스크립트, 감사 훅, 실행 출력. 바이트 동일. `compileall` 및 PENDING 상태 확인을 포함한다. |
| 후속 Codex | `followup-selftest-guard.log`, `followup-test-guard.log` | 바이트 동일. 자가시험에서 DNS·Unix Socket·Colab 호출을 각각 사전 차단했다. 시험 로그에는 활성화 15줄, 일반 subprocess 33줄, 소켓·DNS·Colab 차단 이벤트 0줄이 있다. |
| 후속 Codex | `followup-preservation.log` | 5개 동결 파일의 SHA, Journal 바이트 접두, 1,162개 로컬 스냅샷 및 보호 대상 추적 파일의 HEAD 비교. 바이트 동일. |

후속 시험은 기존 Python 3.12.3, 원본의 Git 메타데이터와 `results/`를 복사한 격리
checkout에서 진행했다. `ATTEMPT5_EVIDENCE_DIR`에 격리 디렉터리, `ATTEMPT5_CPU_PYTHON`에
기존 백업 인터프리터를 지정하고, 실제 실행 때 사용한 감사 훅을 `guard/sitecustomize.py`에
두었다. 새 Namespace와 부모의 네트워크 Namespace가 다른지 실행 중에 확인했다.

```bash
export ATTEMPT5_PARENT_NETNS="$(readlink /proc/self/ns/net)"
unshare -rn -- bash "$ATTEMPT5_EVIDENCE_DIR/run-regression.sh"
```

## 민감정보 검사와 지문 확인

후보 작성 전 인증 토큰, API Key, Cookie, Authorization·Proxy 헤더, 자격증명 표기,
사설 URL과 IP, 내부 호스트, 이메일·사용자·작업 경로를 검사했다. 원본 로그에는 로컬
사용자·작업 경로가 포함돼 있어 경로를 가렸으며, 장문 테스트 로그는 테스트 이름·판정·요약만
선택했다. 독립 guard 기록은 이벤트 종류만 남겼다. 검사 결과 후보에서 인증정보, 회사
내부망 주소·업무 데이터 및 불필요한 사용자 식별자는 발견되지 않았다. 비공개 원본은 개인
백업을 사용한다.

`evidence-origins.tsv`는 후보마다 원본 그룹, 파일명, 원본 SHA-256, 정제 방식을 기록한다.
`byte-identical`은 원본과 바이트 일치, `redact_paths`는 로컬 경로·신원 가림,
`unittest_records`는 시험 결과 발췌, `claude_events`는 guard 이벤트 열 발췌다.
`SHA256SUMS`는 이 디렉터리의 최종 후보와 문서 지문을 기록한다.

```bash
cd research/audits/2026-12-08-attempt5-pending
sha256sum -c SHA256SUMS
```

이 증거는 승인과 무관한 CPU 검증 및 기록 보존에 사용한다. Attempt5는 PENDING이며
실제 GPU 실행은 NO-GO다. 다음 검토는 이번 보완 차분, 동결 파일 다섯 개, 연구 일지의
append-only 및 후보 증거의 지문·민감정보 점검에 한정한다.
[12월 8일 연구 일지](../../journal/2026-12-08.md).
