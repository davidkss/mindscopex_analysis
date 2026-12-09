# 2026-12-09 Growth019 Baseline Claude Code 독립 CPU 감사 및 후속 보완

기준 HEAD는 `fe7341041c6f3bc790c19fa6fd949c7a49a44fd6`다. 최초 감사 작업 트리의
후보 22개는 추적 수정 5개·미추적 17개였고 staging은 0개였다. 감사
`tree_start.sha`의 1,711개 파일이 보완 시작 시 모두 일치했다. 목록 SHA-256은
`24e3c9fd604f6fab8384fed09ee786add3314df6009eb52ed3606004e4c02464`다.
[초기 CPU 구현 증거](../audits/2026-12-09-growth019-baseline-cpu/README.md).

## 독립 감사와 출처

사용자 전달 후속 지시서 v1.0의 최초 판정은 **CPU 구현 GO, PENDING Commit 보완 후
재판정, 실제 GPU NO-GO**다. 지적 집계는 Critical 0, High 1, Medium 1, Low 4, Info 9,
NOT VERIFIED 2건이다. 독립 종합 보고서 파일은 확인되지 않았다. 지적별 심각도와 판정의
출처는 전달된 지시서이며, 별도 로컬 감사 폴더에서 원시 로그·스크립트·Patch·스냅샷
목록을 확인했다. 개별 보고서 지문 접두부 목록은 미제공이다. 지시서의 기준 JSON 지문,
최초 tracked Patch와 SHA 스냅샷을 직접 대조했다.

Claude Code의 독립 CPU는 856 PASS·6 SKIP, 필수 변이 18/18 검출이었다. 기존 Hook
동등성은 960/960이다. 독립 감사에서 X1·X5·X10·X11은 살아남았다. Signed-zero 시험에서
실제 생산 리덕션의 0계수 Delta는 BF16·FP32 모두 +0이었다. 각 dtype에서 음의 0
16/16이 +0으로 바뀌었고 Residual 값 차이 0, 실제 덧셈 1회를 확인했다.
이전 Codex와 Claude Code의 시험 결과는 별도 기록이다.

Growth004·016의 TF First 근거는 같은 Prompt·공통 Prefix·후보·분기 위치와 후보별
분기 Log Probability의 차이다. Cache 및 별도 Forward의 수치 경로가 달라 비교는 해당
분기 Margin으로 한정한다. A100 Revision 증거는 Model R1, Tokenizer R0, SAE R0다.
[실험 설계](../plans/2026-12-09_growth019_baseline.md).

## 후속 보완

| 지적 | 처리와 검증 |
|---|---|
| G-H1 High | 기준 JSON, Draft, 독립·기존·후속 Dry-run Manifest와 ZIP의 지문을 대조했다. 미커밋 일지의 62자리 오타만 64자리 실측값으로 정정했다. HEAD의 11,104바이트 접두부를 확인했다. |
| G-M1 Medium | 별도 비Identity Layer 5 시험에서 모듈 입출력의 값·해시 차이, B의 출력 Capture, C에서 같은 모듈 객체와 출력 객체의 편집을 확인했다. X1은 B의 기대 출력 해시 불일치로 실패했다. |
| G-L1 Low | 생산 가드에서 정상 Processor 순서와 역순·정규화 누락 거부를 확인했다. 승인된 Forward 5회 뒤 Generate 진입 전 추가 Forward를 주입해 연산 전 차단과 기술 실패를 확인했다. X10은 두 비정상 순서가 통과하여 검출됐고 X11은 실제 CPU Fixture Forward가 6회가 되어 검출됐다. |
| G-L2 Low | 승인일을 `2026-12-09 ≤ 승인일 ≤ 현재 KST 날짜`로 제한했다. UTC 날짜 경계, 허용 시작일·당일, 과거·미래 및 비정규 날짜 거부를 실제 정책 구성·격리 등록 두 경로에서 검증했다. |
| G-L3 Low | Growth004·016 허용폭이 L4 실측 Logit의 BF16 구간에 의존한다는 점을 설계·가이드에 기록했다. 고정 Fallback 식을 보존했다. |
| G-L4 Low | 최초 비격리 시험의 Guard 증거 부재 및 외부 접근 여부 UNKNOWN을 일지에 추가했다. 후속 격리 로그의 관측 범위를 구분했다. |

X5는 SHA 형식 검사 제거 후에도 실제 파일 SHA 대조가 잘못된 핀을 거부했다. 변조된 기준
JSON의 SHA를 모의 승인에 새로 넣어도 Draft가 고정한 기준 SHA와 불일치해 등록이
차단됐다. X5 결과는 중복 방어 확인으로 기록한다. Signed-zero, Revision 및 활성화
Commit/Push에 대한 운영 확인 기준은 기존과 같다.
[변이 결과](../audits/2026-12-09-growth019-baseline-followup/mutation-results.tsv).

## 미확인 항목과 차분 감사

Claude 웹 §18의 실제 소형 Qwen3.5 CPU 검증은 건너뛰었다. 작업 가상환경에는
Transformers가 설치돼 있지 않고 기존 CPU 환경의 Transformers 4.57.6에는
`transformers.models.qwen3_5`가 없다. 패키지 변경, 외부 가중치 조회 또는 동결 실행 파일
수정은 0회다. 실제 HF Processor 적용 순서·EOS 5-step·Raw/Processed 정렬·Forward
5회를 Qwen3.5에서 확인하는 NOT VERIFIED 1은 유지된다. NOT VERIFIED 2의 개별
원문은 전달본과 증거에서 식별할 수 없었으며 해소로 분류하지 않았다. 실제 GPU 단계,
커널 경로와 재현 결과는 후속 승인 실행의 검증 범위다.

후속 감사의 코드 범위는 KST 승인일 검사와 신규 시험 5개, 문서 범위는 기준 SHA 정정,
Fallback 한계, 초기 실행 증거 범위 및 정제본이다. 동결 10개 파일의 SHA가 독립 감사와
일치했다. 개인 백업 `$HOME/ai/evidence_backup/mindscopex_growth019_baseline_followup_20261209/`의
`claude-code-originals/`에 최초 감사 증거를, `codex-followup/`에 보완 차분·전체 Patch와
시험 로그·최종 후보 목록을 보존한다. 이전 CPU 감사 체크섬은 그대로다.
[CPU·Dry-run 및 보존](../audits/2026-12-09-growth019-baseline-followup/checks.tsv),
[동결 파일](../audits/2026-12-09-growth019-baseline-followup/frozen-files.tsv),
[정제본 출처](../audits/2026-12-09-growth019-baseline-followup/evidence-origins.tsv).

**CPU 구현 GO, PENDING Commit 후보 준비, Claude Code 경량 차분 감사 대기, 실제 GPU NO-GO.**


## Claude Code 최종 경량 차분 감사 v1.1 및 GPT 최종 판정

2026-12-09 KST, 기준 HEAD `fe7341041c6f3bc790c19fa6fd949c7a49a44fd6`.
Claude Code의 최종 차분 감사와 GPT 최종 검토가 완료됐다. **CPU 구현 GO, PENDING
Commit·Push GO, 신규 Baseline 승인 PENDING, 실제 GPU 실행 NO-GO**다. Commit·Push는
사용자가 수행한다.

| 기존 지적 | 최종 판정 |
|---|---|
| G-H1 | 해소. 기준 SHA-256 정정과 기준 HEAD 일지 접두 검증 |
| G-M1 | 해소. 비Identity Layer 5 출력 Capture 및 X1 검출 |
| G-L1 | 해소. Processor·추가 Forward 생산 가드 시험 및 X10·X11 검출 |
| G-L2 | 해소. KST 승인일 범위 검증 |
| G-L3 | 해소. 관측 Logit 기반 Fallback 허용폭의 한계 명시 |
| G-L4 | 해소. 최초 비격리 실행의 외부 접근 여부를 UNKNOWN으로 기록 |

신규 Critical·High·Medium·Low는 각각 0건, Info는 5건이다. Claude Code가 보완 시험
5 PASS, Baseline 표적 31 PASS, Validation-only 107 PASS, 전체 CPU 867개 중 861 PASS·
6 SKIP·0 FAIL·0 ERROR를 독립 실행했다. 보완의 테스트 추가는 5개, 삭제와 기존
Assertion 약화는 각각 0건이다. 동결 10/10, 기존 결과·Claim 822/822, 최종 후보 28개를
확인했다. 기존 Codex 실행 결과는 각 기록 시점의 결과로 보존한다.

최초 필수 변이 18/18과 Claude Code 최종 필수 재시험 8/8을 각각 기록한다. 재시험
대상은 17·18·X1·X6·X7·X8·X10·X11이었다. 변이 17에서는 Criteria 검사 제거 후에도
소스 지문 결합이 변조를 막았다. X8에서는 Job 승인 검사 제거 후 Bootstrap Claim 가드가
차단했다. X5에서는 SHA 형식 검사를 제거해도 실제 파일 SHA 대조가 잘못된 핀과 변조된
Criteria를 막았다. 기존 중복 방어를 유지한다.

최종 Info 5건은 모두 Commit 비차단이다.

1. 최초 감사의 NOT VERIFIED 2는 Codex의 격리 이전 초기 실행(G-L4)이었음을 확인했다.
2. Dry-run ZIP 항목 수는 문서·증거 추가 시점에 따라 달라졌다.
3. 변이 17과 X8에서 중복 방어를 확인했다.
4. 승인일은 고정 KST 오프셋을 적용하며 시스템 시계의 정확성을 전제로 한다.
5. 기존 개인 백업 경로 표기 관례에서 새로운 민감정보 노출은 발견되지 않았다.

| Dry-run 시점 | PENDING | 모의 활성화 |
|---|---:|---:|
| Codex 후속 검증 | 725 | 727 |
| Claude Code 최종 감사 | 731 | 733 |

차이는 후속 감사 파일 5개와 리뷰 문서 1개다. 최종 감사 ZIP은 CRC·원본 바이트·
Criteria/Draft/Config·Reference 13개 SHA 검증을 통과했고 중복 항목과 자격증명 노출은
0건이었다. 승인 JSON과 `.sha256`은 모의 활성화 ZIP에만 포함됐으며 Claim·`.git`·
개인 백업은 제외됐다. 예상하지 못한 실행 코드·데이터 변경은 없었다. 731/733은 이
append 이전 감사 스냅샷에서 측정했다. 이후 문서 바이트와 Source Archive 지문은
달라질 수 있다.

NOT VERIFIED 1은 실제 L4 Baseline의 Hugging Face Qwen3.5 Processor 적용 순서,
EOS 5-step 종료, Raw Logit·Processed Score의 step 정렬, Generate당 Forward 5회,
GPU 커널 경로, L4 반복 수치 재현성, 실제 Layer 5 Capture·SAE·Zero Hook 검증을
포함한다. 생산 가드·CPU Fixture의 결과는 별도다. 작업 가상환경에 Transformers가
없었고 기존 CPU 환경의 4.57.6은 Qwen3.5를 제공하지 않아 소형 실모델 시험을 생략했다.
패키지 설치와 동결 파일 수정은 없었다. NOT VERIFIED 2에서 최초 비격리 실행의 외부
접근 여부는 UNKNOWN이다. 후속 격리 시험의 접근 이벤트 0건은 해당 실행의 관측이다.
Claude Code 최종 감사에서 NV1과 NV2는 모두 PENDING Commit 비차단으로 판정했다.

최종 감사 원본 46개는 기존 개인 백업 아래 `claude-code-final-20261209-150942/`에
보존했다. 필수 14개와 전체 복사본의 크기·SHA-256, 독립 체크섬, 디렉터리 `0700` 및 파일
`0600`을 확인했다. 기존 감사 증거에 기록된 문서 SHA-256 및 파일 크기는 해당 감사의
스냅샷 시점 값이다. 최종 감사 결과 append로 현재 문서의 SHA와 크기가 달라졌다.
기존 감사 증거와 체크섬은 소급 수정하지 않았다.
[연구 일지](../journal/2026-12-09.md).


## Claude Code 활성화 독립 차분 감사 v1.1 및 활성화 Commit 최종 판정

2026-12-09 16:24:49–16:36:33 KST. 기준 PENDING Commit은
`dfa045d7604d6be36db98feea991b45bb54bb912`다. Claude Code 독립 활성화 감사는
**PASS**이며 GPT는 결과를 채택했다. 신규 Critical·High·Medium·Low는 각각 0건,
Info는 7건이다. 감사 증거 보존·최종 무결성 검증을 통과해 **활성화 Commit·Push GO**
다. 승인 정책은 로컬에서 `approved`, `allocation_authorized=true`,
`execution_ready=true`이며 **실제 GPU 실행은 NO-GO**다. Commit·Push와 회사 WSL의
실행 직전 점검은 사용자가 수행한다.

### 독립 감사 근거

| 항목 | Claude Code 활성화 감사 결과 |
|---|---|
| 승인 정책·사용자 승인 범위·PENDING Fixture | PASS |
| Source·Reference | 461/461·13/13 |
| PENDING·APPROVED Baseline 표적, 기존 Validation-only | 31 PASS·31 PASS·107 PASS |
| 최종 전체 CPU 회귀 | 867개 중 861 PASS·6 SKIP·0 FAIL·0 ERROR |
| 승인 부정 시험·정상 대조군 | 61/61 차단·2/2 격리 대조군 도달 |
| 승인 관련 변이·상태 교차 실행 | 5/5 검출·12 PASS |
| 실제 승인 Dry-run | ZIP CRC 정상, 733/733 원본 바이트 일치 |
| 빌드 설정 정적 감사·제한 Editable Install | PASS·독립 재현 PASS |
| 원격 Editable Install 완전 재현 | NOT VERIFIED |
| 기존 결과·Claim, 감사 전후 작업 트리 | 822/822, 불변 |

Claude Code의 최초 전체 회귀는 14 SKIP이었다. 격리본에서 로컬 A100 원본을
필요로 하는 시험 7개와 고정 Tokenizer 캐시 시험 1개가 추가로 Skip됐다. 필요한
기존 로컬 증거와 캐시를 격리 환경에 반영한 재실행은 기존 사유의 6 SKIP이었다.
최초·대체 실행 로그를 함께 보존했다. 직접 실행한 표적·회귀·부정·변이·상태 교차·
Dry-run·제한 설치 결과와 기존 Codex 증거의 무결성 대조를 구분한다. Codex의
부정 시험 37건은 Claude Code의 독립 61건과 각각의 증거에 해당한다.

### Claude 웹 보완 의견과 GPT 판단

Claude 웹의 빌드 설정 정적 감사 의견을 채택했다. `pyproject.toml`은
`hatchling.build`와 `hatchling>=1.21.0`을 선언하며 명시적 Source 변경 Build Hook과
Version File 설정은 확인되지 않았다. 제한 설치에서 Source가 유지된 독립 실측과
Attempt6의 동일 빌드 설정 원격 성공 1회를 보조 근거로 채택했다. GPT는 원격 빌드
격리와 의존성 해결의 차이를 NV3에 유지하고 아래 Info 7건을 모두 Commit 비차단으로
판정했다.

1. APPROVED 복제본의 실행 Source 변이는 승인 지문 결합에서 차단되며 부수 ERROR가
   발생했다. 격리 PENDING 대체 실행에서 5/5 검출을 확인했다. 중복 방어를 유지한다.
2. Codex 부정 시험 요약은 일부 예외 메시지와 차단 위치를 생략했다. Claude Code의
   독립 61개 결과에 예외, 차단 위치 및 대조군 도달을 기록했다.
3. Editable Install 스크립트의 조건 없는 출력은 완료 메시지다. 전후 Source
   체크섬의 `cmp`와 인벤토리 대조가 실제 검증 근거다.
4. 감사 시점별 Dry-run ZIP SHA가 다르다. 각 시점의 733개 바이트 대조를 보존한다.
   문서 append 이후 새 ZIP의 SHA는 아직 측정하지 않았다.
5. `.git` 디렉터리 mtime은 변했지만 기록된 파일 지문·HEAD·Git 상태는 일치했다.
6. Hatchling 버전은 고정되지 않았다.
7. 원격 Bootstrap의 조건부 Transformers Git 설치 경로가 남아 있다.

### 미검증 범위와 보존

- **NV1** 실제 L4의 HF Qwen3.5 Processor 순서, EOS 5-step, Raw/Processed 정렬,
  Generate당 Forward 5회, GPU 커널·반복 수치 재현성과 실제 Layer 5 Capture·SAE·
  Zero Hook은 미검증이다.
- **NV2** 최초 비격리 CPU 시험의 외부 접근 여부는 UNKNOWN이다. 후속 격리 관측을
  최초 실행에 소급 적용하지 않는다.
- **NV3** Hatchling 1.32.4·editables 0.6으로 제한 설치를 독립 재현했다. Source
  461개와 콘텐츠 Digest는 전후 동일했다. 동일 명령의 오프라인 실행은 빌드 격리에서
  Hatchling을 해결하지 못했다. 원격 버전·빌드 격리·의존성 해결·조건부 Transformers
  경로의 차이가 남아 있다. Attempt6 성공 1회는 해당 실행의 증거이며, 사용자의 보충
  승인은 환경 Drift 및 실제 HF 생성 경로 중단 위험에 해당한다. Editable Install
  위험에 대한 별도 명시 수락은 확인되지 않았다.

NV1·NV2·NV3는 이번 활성화 Commit 비차단이다. 실제 실행은 회사 WSL의 직전 점검을
거친다. 감사 원본 50개와 `SHA256SUMS.audit`를 개인 백업의
`claude-code-final-20261209-162449/`에 보존했다. 목록 SHA-256은
`a557c2c09253a489824688030c1612d5acb9479871c9c9b1ed359bf0614fee1d`이며,
기존 Codex 활성화 백업 72개의 체크섬도 일치했다. 과거 문서 SHA는 해당 감사 시점의
값으로 보존한다. [연구 일지](../journal/2026-12-09.md).

활성화 Commit·Push 후 집 PC에서 Git으로 코드·정책·일지·감사 요약을 동기화하고 CPU
검토를 이어갈 수 있다. 개인 백업·감사 원본·GPU Artifact·Claim/Ledger·Colab 인증·회사
CA/TLS는 로컬에 속한다. 이번 GPU 계획은 회사 WSL에 한정되며 집 PC 환경·승인과
양쪽 Claim 상태는 별도로 검토해야 한다. 다음 작업은 사용자 Commit·Push 후 집 PC
Git 동기화 또는 회사 WSL에서의 실행 직전 점검이다.
