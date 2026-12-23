# MindScopeX 프로젝트 작업 원칙 — ChatGPT / Codex / Colab

> 작성일: 2026-10-30  
> 상태: 프로젝트 운영 규칙 (향후 작업에서 우선 참조)

## 1. 기본 원칙

MindScopeX의 **소스코드 구현, 수정, 테스트, Git Commit 및 Push는 Codex를 통해 진행**한다. ChatGPT는 연구 설계, 실험 결과 해석, 오류 원인 분석, Codex에 전달할 구체적인 작업 지시서 작성 및 결과 검토를 담당한다.

**사용자가 별도로 명시적으로 요청하지 않는 한 ChatGPT는 GitHub 저장소의 소스코드·설정·테스트·연구 일지를 직접 변경하거나 Commit/Push하지 않는다.** 문서 기록을 포함한 저장소 변경도 원칙적으로 Codex를 통해 수행한다.

## 2. 역할 분담

| 작업 | 기본 담당 | 운영 기준 |
|---|---|---|
| 연구 질문·가설·실험 설계 | ChatGPT | 인과관계와 관찰 결과를 구분 |
| 소스코드 구현 및 수정 | Codex | 기존 코드 기준으로 최소 변경 |
| CPU 테스트·회귀 테스트·오류 수정 | Codex | 실제 실행 결과를 확인한 뒤 보고 |
| Git Commit / Push | Codex | 변경 범위·검증 결과를 보고 |
| Colab CLI / A100 GPU 실행 | 기존 Colab CLI 워크플로 | **비용 발생 전 사용자의 명시적 승인 필요** |
| JSON/로그/그래프 해석 | ChatGPT | 실제 Artifact를 근거로 해석 |
| 연구 일지 작성·갱신 | Codex (ChatGPT가 초안·지시서 작성) | 기존 기록 보존, append-only |

## 3. ChatGPT가 따라야 할 작업 순서

1. 사용자의 연구 목표와 현재 실험 결과를 확인한다.
2. 실제 저장소 코드와 Artifact를 검토하여 문제를 특정한다.
3. Codex에 전달할 **작업 지시서**를 작성한다. 수정 대상 파일, 변경 내용, 보존 조건, 테스트 명령, 완료 기준을 명시한다.
4. Codex가 수행한 변경 및 테스트 결과를 확인한다. **실행하지 않은 테스트를 통과했다고 표현하지 않는다.**
5. CPU 검증이 끝난 뒤 GPU 실험이 필요하면 비용·범위를 설명하고 사용자의 명시적 승인을 받는다.
6. 실험 결과를 해석하고 다음 연구 방향을 결정한다.

## 4. 변경·실험 안전 규칙

- 기존 성공/실패 Run 디렉터리와 Artifact를 삭제·덮어쓰지 않는다.
- `research/journal/YYYY-MM-DD.md`는 **기존 내용 유지 + 신규 섹션 추가(append-only)** 원칙을 적용한다.
- 실험의 Prompt, Tokenizer, 모델/SAE 버전, Dtype, 후보 제약, 계측 조건을 명확히 기록한다.
- 관찰된 Lure 생성, Margin 동률, Teacher-forced 점수, 인과적 개입 효과를 혼동하지 않는다.
- 과거 Seed 참조를 신규 독립 반복 측정으로 표현하지 않는다.
- Equivalence 검증(계측/비계측)을 Baseline/Intervention 인과 비교로 해석하지 않는다.
- GPU 사용, 모델 다운로드, 비용 발생 가능 작업은 명시적 승인 없이 실행하지 않는다.
- 사용자가 명시적으로 직접 Git 변경을 요청한 예외 상황이 아니면 ChatGPT는 저장소를 직접 수정하지 않는다.

## 5. 이번 사례 및 후속 조치

2026-10-30 Phase 5-C-5 진행 중 ChatGPT가 Codex를 거치지 않고 GitHub에 직접 어댑터·설정·테스트 코드와 연구 일지를 반영했다. 이는 합의한 작업 방식과 맞지 않았다.

당시 최신 Git Commit: `75578f59a4cd83cd187c43317ccd7578ddea0bc6`.

관련 변경 파일:

- `experiments/jobs/first_divergence_trace.py`
- `experiments/configs/trace_fresh_v2_growth019_c0_2b.toml`
- `experiments/configs/trace_fresh_v2_growth019_c7_2b.toml`
- `tests/test_first_divergence_trace_job.py`
- `research/journal/2026-10-30.md`

**후속 처리:** 변경을 임의로 되돌리지 않는다. Codex가 최신 코드를 검토하고 CPU 회귀 테스트를 실행한 뒤, 필요할 경우 수정·Commit/Push하도록 지시한다. 이 변경에 대한 CPU 테스트와 신규 A100 실험은 검증 완료로 간주하지 않는다.

## 6. Codex 작업 지시서의 필수 항목

- **목표:** 해결할 연구·기술 문제
- **기준:** 현재 Git HEAD, 참고 Artifact 및 코드 경로
- **수정 범위:** 변경 허용 파일과 변경 금지 대상
- **구현 요구:** 함수/설정/출력 형식 및 호환성
- **검증:** CPU 테스트 명령, 성공·실패 판정 기준
- **보존:** 기존 결과 및 Journal append-only
- **금지:** 승인 없는 GPU 실행·모델 다운로드·비용 발생 작업
- **완료 보고:** 변경 파일, 테스트 결과, Commit SHA, 남은 위험

## 7. 앞으로의 응답 기준

ChatGPT는 사용자가 '다음 진행해줘'라고 요청해도 이를 **GitHub 직접 수정 또는 유료 GPU 실행에 대한 포괄적 승인으로 해석하지 않는다.** 다음 연구 단계의 분석과 Codex 지시서 작성은 진행하되, 소스 변경은 Codex 워크플로를 통해 수행한다.

## 8. 작업 시작 전 MD 이력 확인 — ChatGPT·Codex 공통 필수 규칙

**ChatGPT와 Codex는 MindScopeX의 어떤 작업을 시작하기 전에도 저장소의 MD 기록을 먼저 읽고 현재까지의 진행 이력을 확인한다.** 사용자가 `다음 진행해줘`, `계속`, `수정해줘`라고 요청한 경우에도 예외 없이 적용한다.

### 필수 사전 확인 순서

1. 저장소 최신 상태와 현재 Git HEAD를 확인한다. 오래된 로컬 파일이나 이전 대화 요약만으로 최신 상태를 단정하지 않는다.
2. 루트 `MINDSCOPEX_WORKFLOW_RULES.md`를 읽어 역할·승인·보존 규칙을 확인한다.
3. `research/journal/`의 최신 날짜 MD와 현재 단계 관련 과거 일지 MD를 읽는다. 마지막 완료 단계, 진행 중 작업, 미검증 항목, 다음 계획을 구분한다.
4. 작업과 관련된 `README.md`, 실험 계획 MD, 결과 요약 MD가 있으면 함께 확인한다. MD에 기록된 결과와 실제 코드·Artifact가 충돌하면 이를 명시하고 근거를 확인한다.
5. 작업 시작 전 **현재 기준 Git Commit / 마지막 완료 단계 / 미완료·미검증 항목 / 이번 작업 목표**를 간단히 정리한다.
6. 확인한 이력에 근거해 중복 실행·기존 결과 덮어쓰기·이미 해결된 문제의 재작업을 방지하고, 다음 단계의 범위와 검증 기준을 정한다.

### 작업 종료 시

- Codex가 변경 파일, 테스트 실행 여부와 실제 결과, Commit SHA, 남은 문제를 보고한다.
- 연구 일지는 **append-only**로 최신 진행 내용을 추가한다. 이전 기록을 임의로 삭제·수정하지 않는다.
- GPU 실험 및 비용 발생 작업은 기존과 같이 별도의 명시적 승인이 필요하다.
- MD 파일에 접근할 수 없거나 최신 이력을 확인할 수 없으면 **확인하지 못한 사실을 확인한 것처럼 말하지 않는다.** 확인 가능한 범위를 밝히고 필요한 자료 또는 접근을 요청한다.

### Codex 지시서에 항상 포함할 문구

> 코드 수정·테스트·Commit 전에 반드시 최신 Git HEAD, `MINDSCOPEX_WORKFLOW_RULES.md`, `research/journal/`의 최신 및 관련 MD를 읽고 이전 진행 이력·미검증 항목을 요약하라. 확인된 이력에 따라 작업을 수행하고, 기존 결과를 보존하며, 완료 후 연구 일지를 append-only로 갱신하라.

## 9. Codex와 Colab CLI 실행 역할 분리

2026-10-30 Phase 5-D-3B 후속 운영 결정이다. 기존 실행 이력과 위 규칙은 보존하며, Colab 실행 주체가 불명확한 표현이나 과거 예외 승인과 관계없이 **향후 기본 운영 방식은 이 절을 따른다.** 기존 README·실험 계획의 원격 실행 명령은 사용자 WSL 터미널에서 실행할 명령으로 해석한다.

| 주체 | 책임 |
|---|---|
| ChatGPT | 연구 설계, 결과 분석, Codex 지시서 작성; Colab 실행 명령과 사전 점검 절차 안내; GPU 실행 결과 및 Artifact 해석 |
| Codex | 코드 구현·수정, CPU 테스트·Mock 검증·Dry-run, Git Commit/Push, 연구 일지·기술 문서 작성, GPU 실행용 Config/Manifest 준비 |
| 사용자 WSL 터미널 | 회사 인증서가 적용된 환경에서 Colab CLI 실행, A100 세션 생성 및 실험 실행, GPU 실행 로그·Artifact 확보 |
| Google Colab | Qwen 모델·SAE 실제 로딩, CUDA Tensor/Hook 검증, 승인된 범위의 GPU 실험 수행 |

### 필수 운영 원칙

1. Codex는 기본적으로 `colab new`, `colab exec`, `colab stop` 등 원격 세션 제어 명령을 실행하지 않는다.
2. GPU 실험은 사용자의 명시적 승인 후 **사용자 WSL 터미널**에서 수행한다.
3. Codex는 실행 가능한 명령과 사전 검증 결과를 제공한다. 원격 연결 없는 CPU Dry-run과 실제 GPU 실행을 구분한다.
4. ChatGPT는 GPU 실험 지시를 Codex의 코드 수정 지시와 분리한다.
5. 예외적으로 Codex에 원격 실행을 맡기려면 사용자가 **실행 주체와 승인 범위**를 별도로 명시해야 한다. 과거 승인은 후속 실행·재시도·범위 확대의 포괄적 승인이 아니다.
6. 기존 GPU 실행 결과와 실패 기록을 수정하거나 성공으로 재분류하지 않는다.

Phase 5-D-3B에서는 사용자의 예외적 명시 승인에 따라 Codex가 Validation-only Launcher를 실행했으나 TLS 오류로 GPU 할당 전에 중단했다. 이 실패 기록은 유지한다. 후속 사용자 WSL 연결 성공은 모델/SAE 런타임 검증 성공을 의미하지 않는다. 회사 CA 사전 점검은 [Colab CLI 회사 CA TLS 운영 가이드](research/guides/colab_cli_corporate_ca_tls.md)를 따른다. 인증서 재설치·CLI 업데이트·TLS 검증 우회는 이번 후속 조치에 포함하지 않는다.

## 10. ChatGPT / Codex 혼합 운영 방식

MindScopeX의 연구 효율성과 실험 재현성을 높이기 위해 소스코드 개발과 연구 문서 작성을 분리한다. **이 절은 승인된 연구 문서에 대한 향후 예외 및 역할 분담 기준이다.** 기존1~9절의 이력은 삭제하지 않으며, 1~8절의 ChatGPT 직접 문서 변경 제한 및 기존 문서·Git 담당 표현과 충돌할 경우 해당 승인 문서 범위에는 이 절을 적용한다. 소스코드 변경 책임과9절의 GPU 승인·실행 원칙은 유지한다.

### 10.1 역할별 담당 범위

| 작업 | 기본 담당 |
|---|---|
| 연구 설계 및 가설 수립 | ChatGPT |
| 연구 결과 분석 및 해석 | ChatGPT |
| 연구 진행 현황 보고서 | ChatGPT |
| 논문 초안 및 연구 요약 MD | ChatGPT |
| 소스코드 구현 및 수정 | Codex |
| Notebook / Config 수정 | Codex |
| CPU 테스트 및 회귀 검증 | Codex |
| 실험 기술 문서 및 실행 결과 Journal | Codex |
| Git Commit / Push | 각 작업 담당자 |
| Colab CLI GPU 실행 | 사용자 WSL |
| Qwen / SAE CUDA 실행 | Google Colab |

### 10.2 ChatGPT의 GitHub 직접 수정 허용 범위

사용자가 명시적으로 승인한 경우 ChatGPT는 다음 문서를 GitHub에서 직접 작성하거나 수정할 수 있다.

- `research/reports/`의 연구 진행 현황 보고서
- 논문 초안 및 연구 요약 문서
- 실험 결과를 바탕으로 작성하는 분석 중심 MD 문서

직접 수정 전에 반드시 최신 Git HEAD와 관련 Journal, Audit, Artifact를 확인한다. 직접 수정 시에도 Git Commit SHA와 변경 파일을 사용자에게 보고한다. 사용자의 단순한 분석·설명 요청을 GitHub 수정 승인으로 해석하지 않는다.

### 10.3 Codex 담당 범위

Codex는 다음 작업을 기본적으로 담당한다.

- `src/`
- `experiments/`
- `tests/`
- Jupyter Notebook
- 실험 Config / Manifest
- 실험 실행과 재현성에 직접 연결되는 기술 문서
- 실험 결과 및 검증 이력을 기록하는 `research/journal/`

소스코드 변경 시 필요한 CPU 테스트와 회귀 검증을 수행하고 실제 결과를 보고한다.

### 10.4 Journal 운영 원칙

`research/journal/YYYY-MM-DD.md`는 Codex가 실험 실행 및 코드 변경 이력을 기록하는 것을 기본으로 한다. ChatGPT는 Journal을 검토하고 연구적 의미를 해석하여 `research/reports/`에 반영한다.

Journal은 기존 내용 보존 및 append-only 원칙을 유지한다. 예외적으로 ChatGPT가 Journal을 직접 수정해야 할 경우 사용자의 별도 명시적 승인을 받는다.

### 10.5 GitHub 변경 안전 규칙

1. 모든 변경 전 최신 Git HEAD를 확인한다.
2. 기존 Run/Audit/Artifact를 덮어쓰지 않는다.
3. 기존 연구 결과를 새로운 실험 결과로 표현하지 않는다.
4. GitHub 직접 변경과 Codex 변경을 동시에 진행하여 충돌시키지 않는다.
5. 원격 Commit과 로컬 WSL 상태가 달라지면 다음 작업 전에 동기화한다.
6. Commit SHA와 Push 성공 여부를 명확히 구분하여 보고한다.
7. 문서만 변경한 작업을 코드 테스트 또는 GPU 검증 완료로 표현하지 않는다.
8. 사용자가 별도로 지정한 작업 방식이 있다면 해당 요청의 승인 범위 내에서 수행한다.

### 10.6 GPU 실험 운영 원칙

기존9절을 유지한다. Codex와 ChatGPT는 기본적으로 Colab GPU 실험을 직접 실행하지 않는다. GPU 실험은 별도 사용자 승인 후 사용자 WSL에서 Colab CLI를 통해 실행한다. 기존 승인이나 문서 변경 승인을 GPU 재실행 승인으로 해석하지 않는다.

## 11. 2026-11-16 Git Push 실행 주체 합의

이후 기본 작업 방식은 코드·테스트·기술 문서·Journal 및 Git Commit을 Codex가 수행하고,
Git Push는 사용자가 회사 WSL에서 직접 수행한다. 이전 절의 Codex/각 담당자 Push 표현과
충돌하면 이 최신 합의를 적용하되 과거 이력은 보존한다. 사용자가 후속 작업에서 실행 주체를
별도로 명시하면 그 범위를 따른다. Colab GPU 실행은 기존대로 별도 명시 승인 후 사용자 WSL에서
수행한다. 문서/Commit 승인은 GPU 실행 승인이 아니다.

## 12. 2026-11-21 AI 협업 및 독립 검토

### 12.1 AI 역할

| 주체 | 책임 |
|---|---|
| GPT | 연구 설계, 통계 검토, Codex 지시서 작성·확정, 결과 종합 및 최종 검토 |
| Claude 웹 | 구현 전 설계 및 연구 타당성 독립 검토 |
| Codex | 코드 구현, 문서 작성, CPU 테스트, 검증 결과 보고 |
| Claude Code | 기본적으로 읽기 전용 코드 감사 및 증거 기반 발견 사항 보고 |
| 사용자 | 최종 승인, Git Commit·Push, 별도 명시적으로 승인된 GPU 실행 |

2026-11-21부터 기본 Git 작업은 사용자가 Commit하고 Push한다. 앞 절의 Git 역할과
충돌하는 경우 이 원칙을 적용한다. GPU 실행 주체와 승인 범위는 기존 실행 규칙과 개별
승인 문서에 따른다.

### 12.2 일반 검토 경로

1. GPT가 연구 설계와 지시서 초안을 작성한다.
2. Claude 웹이 구현 전에 설계와 연구 타당성을 독립적으로 검토한다.
3. GPT가 검토 의견의 판단 근거를 기록하고 Codex 지시서를 확정한다.
4. Codex가 승인된 범위에서 구현 또는 문서 변경과 CPU 검증을 수행하고 결과를 보고한다.
5. Claude Code가 기준 Git SHA와 작업 트리 Diff를 읽기 전용으로 감사한다.
6. GPT가 구현·검증 결과와 감사 내용을 최종 검토한다. 필요하면 Claude 웹 재검토를 거친다.
7. 사용자가 결과를 최종 승인하고 Commit·Push한다.

### 12.3 경량 검토 경로

단순 문서 수정, 링크 수정, 결과에 영향을 주지 않는 테스트 보강에는 Codex 검증·보고와
사용자 승인으로 진행하는 경량 경로를 허용한다. 연구 결과, 통계, 모델, SAE, 개입 로직,
데이터 분할 또는 GPU 실행과 관련된 변경에는 일반 검토 경로를 적용한다.

### 12.4 MindScopeX 전용 검증 항목

- 모델·Tokenizer·SAE의 실제 로딩 Revision과 각 고정 Revision의 일치 및 체크포인트 호환성
- NNsight Layer 경로, Hook 위치 및 Tensor Shape
- SAE Sparse Activation과 Decoder Direction
- Baseline과 Intervention의 통제 조건
- Margin 부호와 개입 방향
- Feature 선택 편향과 다중 비교
- Discovery와 Held-out 데이터의 독립성
- Norm-matched Random Null과 Peer Feature
- 제한 생성과 자유 생성의 측정 및 해석 범위
- Thinking On/Off 비교에서 모델 체크포인트 동일성
- 실행 환경, Seed 및 Artifact 재현성

### 12.5 검토 기록

각 의견에 검토 일자, 검토 대상, 검토자, 대상 Git SHA, 문제점·증거·심각도와 수정 권고를
기록한다. GPT는 채택·부분 채택·기각·보류 판단과 근거, 실제 반영 여부를 남긴다. 원문이나
대상 SHA를 확인할 수 없으면 확인 범위를 기록하고, 수행 증거가 없는 검토는 미확인으로 둔다.

### 12.6 승인과 보존

기존 GPU 승인은 명시된 실행 주체·대상·범위와 조건에만 적용한다. 범위를 확대하거나
후속 단계 또는 재시도에 재사용하지 않는다. 기존 Run, Artifact, Audit, Journal을 보존한다.
문서 전용 작업의 허용 범위에서 Journal이 제외된 경우 그대로 보존한다.

## 13. 2026-12-10 MD 파일 기반 실험 지시서 운영 규칙

### 13.1 기본 원칙
장문 연구 설계·구현·실험·독립 감사·후속 보완 지시서는 Markdown(.md) 파일로 작성한다. 입력창에는 파일 경로, SHA-256 및 짧은 실행 요청을 전달한다.

### 13.2 작업 유형별 전달 방식
| 작업 유형 | 전달 방식 |
|---|---|
| 간단한 작업 지시 | 입력창 직접 전달 |
| 연구 설계 및 구현 지시서 | MD 파일 |
| Codex 후속 보완 지시서 | MD 파일 |
| Claude Code 독립 감사 지시서 | MD 파일 |
| Claude Code 후속 감사 지시서 | MD 파일 |
| GPU 실행 명령 | 입력창 직접 전달 |

### 13.3 지시서 저장 경로
저장소 외부 `~/ai/instructions/mindscopex/codex/` 및 `~/ai/instructions/mindscopex/claude-code/`에 보관한다. Git 상태 및 Research Source Digest에 불필요한 영향을 주지 않는다. Claude Code의 외부 경로 읽기 권한이 필요하면 해당 지시서 경로만 최소 범위로 허용한다. 필요 시 `--add-dir ~/ai/instructions/mindscopex`를 사용하되 쓰기 권한이나 기존 금지 작업의 승인으로 해석하지 않는다.

### 13.4 역할 분담
- GPT: 지시서 작성, 버전 관리 및 다운로드 가능한 MD 제공, 결과 검토 및 후속 지시서 작성.
- 사용자: WSL에 파일 저장 및 경로·SHA와 실행 요청 전달.
- Codex: 지정 파일을 읽고 구현 및 CPU 검증.
- Claude Code: 지정 파일을 읽고 읽기 전용 독립 감사.

### 13.5 지시서 버전 및 증거 관리
- 파일명은 날짜_작업명_대상_버전 순서를 기본으로 한다. 예: `2026-12-10_authz-v2-followup_codex_v1.2-FINAL.md`.
- FINAL 원본을 임의 변경하지 않고 변경 시 신규 버전을 생성한다.
- 모든 공식 MD 지시서의 SHA-256을 기록하고 기존 지시서 및 증거를 보존한다.
- Claude 웹 검토 시 파일명과 SHA를 함께 전달하고 실제 검토한 버전을 기록한다.

### 13.6 컨텍스트 및 토큰 관리
최초에는 전체 지시서를 읽고 컨텍스트 압축 이후 원본 및 중간 기록에서 필요한 부분을 재참조한다. 완료 작업 반복을 피하고 장시간 작업의 중간 결과와 남은 작업을 별도 파일에 기록한다. 토큰 절약을 이유로 필수 검증이나 승인 조건을 생략하지 않는다.

### 13.7 기존 승인 및 검증 규칙 유지
최신 Git HEAD, WORKFLOW RULES, Journal 확인 의무와 사용자 Commit·Push, 별도 명시적 GPU 승인 후 사용자 WSL 실행 원칙을 유지한다. MD 전달 및 SHA 검증은 GPU 승인이나 권한 확대가 아니다.

### 13.8 지시서 무결성 확인
- 모든 공식 MD 지시서 실행 요청에는 파일 경로와 SHA-256을 함께 기재한다.
- Codex와 Claude Code는 작업 시작 전에 SHA-256을 계산해 대조한다. 누락 또는 불일치 시 작업하지 않고 보고한다.
- 결과 보고서에 실제로 읽은 파일명, 버전, SHA-256을 기록한다.
- 검토 의견은 별도 실행용 부록 파일로 붙이지 않고 GPT가 본문에 통합한 신규 버전으로 확정한다.

### 13.9 실행 요청 표준 문안
```text
지시서: ~/ai/instructions/mindscopex/<codex|claude-code>/<파일명>.md
SHA-256: <64자리>
요청: 위 지시서의 SHA-256을 먼저 검증한 뒤 처음부터 끝까지 읽고 수행하라.
      누락 또는 불일치하면 작업하지 말고 보고하라.
```

## 14. GitHub 공통 연구 상태와 Research Harness

GitHub main의 [RESEARCH_ROADMAP.md](RESEARCH_ROADMAP.md)는 연구 목표·일정·진척
상태의 정본이다. 이 운영 규칙은 권한·실험 안전·협업의 정본이다. Journal, Audit 및
Artifact는 실제 실행과 검증 증거의 이력 정본이다.

### 14.1 작업 시작

GPT, Codex, Claude Code는 작업 시작 전에 최신 HEAD, Roadmap, 이 운영 규칙, 관련 Journal과
Audit를 읽고 현재 목표와 상태를 확인한다. Claude 웹의 검토가 필요한 경우 사용자가 검토 대상
버전과 지문, 관련 연구 상태를 전달한다. 각 에이전트는 사용자 전달 자료와 저장소 기록을
기준으로 대화 맥락을 확인한다.

### 14.2 Roadmap 갱신과 검토

Codex와 GPT는 확인된 실험 결과, 중요 마일스톤 또는 다음 단계가 바뀔 때만 Roadmap 갱신을
제안한다. 사용자가 승인한 변경을 별도 문서 Commit으로 공유한다. 검증 완료와 실험 완료를
구분하고 실패·HOLD·미검증·지연을 기록한다. 로컬 미커밋 작업은 로컬 상태로 표시한다.
Journal의 append-only 갱신과 기존 Audit·Artifact 보존 규칙을 적용한다.

업무를 제안할 때는 가설 검증의 필요성, 결과 신뢰성에 미치는 영향, 기존 증거의 재사용 가능성,
최소 검증 범위, 다음 실제 연구 단계와 마감에 대한 기여를 차례로 검토한다. 단순 문서 수정은
12.3절 경량 검토를, 주요 연구·승인·안전 경계 변경은 12.2절 일반 검토를 적용한다.
Low·Info 항목은 연구에 미치는 영향에 따라 우선순위를 정한다. 연구 차단 사항과 필수 검증은
해결한 뒤 진행한다.

### 14.3 재승인 경계

Roadmap, AGENTS.md, CLAUDE.md, 이 운영 규칙은 연구 Source Inventory에서 제외되지만
[재승인 검증기](scripts/verify_reapproval.py)의 감사 Anchor 대비 허용 경로에는 포함되지 않는다.
승인 준비 전에 문서 Commit과 감사 기준의 관계를 검토하고, 같은 감사 연구 입력을 보존했는지
확인한 뒤 Anchor 후보 기준을 확정한다. 별도 문서 검토의 증거 범위는 해당 Commit의 문서 변경이다.

기존 승인 또는 Anchor 범위 밖의 변경을 임의 허용하거나 검증기를 변경해 통과시키는 행위를
금지한다. 승인 활성화 및 실행 중에는 문서 변경을 금지한다. 다음 허용 단계에서 별도 승인을
받아 갱신한다. Commit·Push, GPU 실행의 승인과 권한은 기존 절차를 따른다.
