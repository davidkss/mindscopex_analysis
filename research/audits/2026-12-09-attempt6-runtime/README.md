# Phase 5-D-3B Attempt6 L4 Validation-only 증거

**Validation-only PASS / 결과 보존 Commit 후보 GO.** 2026-12-09 KST 사용자 회사 WSL
실행의 승인 ID는 `validation-only-20261208-attempt6`, Run ID는
`growth019_pinned_validation_only_20261208_attempt6_2b`, 논리적 Session ID는
`mindscopex-valonly-20261208-a6`다. 실행 기준 Git SHA는
`96d0fe4ab999b525a53b219eb4782a939267b949`다. Launcher의 실행 시 작업 트리 상태는
깨끗했으며 로컬 HEAD와 원격 추적 참조 `origin/main`도 이 SHA에서 일치했다.
[Launcher](launcher_manifest.json), [연구 일지](../../journal/2026-12-09.md).

## 무결성 대조

| 항목 | 기대 SHA-256 | 실제 측정 SHA-256 |
|---|---|---|
| 승인 JSON | `9adc894d19b1aae9590527010c1b36d23d84c3ac94e183e02f6339bb9612e265` | `9adc894d19b1aae9590527010c1b36d23d84c3ac94e183e02f6339bb9612e265` |
| Artifact ZIP | `5daf7ba98bcefa7ad135195ccf350619edda92dc7e9acda7fab2b319e44709dd` | `5daf7ba98bcefa7ad135195ccf350619edda92dc7e9acda7fab2b319e44709dd` |
| Source ZIP | `250f057e01e0ca5b38aaa690b106beb5844f6bafbeb2c1d3cd37f2e2be38d55f` | `250f057e01e0ca5b38aaa690b106beb5844f6bafbeb2c1d3cd37f2e2be38d55f` |
| Smoke Manifest | `685537b23b6b5314ddd24898806183913f1ee359bd5e7aaec109db1f990f590f` | `685537b23b6b5314ddd24898806183913f1ee359bd5e7aaec109db1f990f590f` |

Artifact ZIP은 31,197바이트, 항목 14개, 압축 해제 크기 216,764바이트다. ZIP CRC와
추출된 파일 14개의 원본 바이트 대조를 통과했다. Source ZIP은 1,868,900바이트이며
CRC가 정상이다. Source ZIP의 파일 686개 모두 로컬 checkout과 실행 Commit의 Git blob에
일치한다. Launcher의 Source ZIP 경로는 archive 배포를 사용했다. 실제 Colab JSONL에
기록된 실행 셀과 로컬 Bootstrap 본문이 일치했고, 셀의 Source ZIP 지문도 승인 실행 기록과
실측에 일치했다. 실행 Commit은 Launcher와 Bootstrap의 ref 및 Archive 바이트로 대조했다.

고정 Smoke Manifest는 로컬 원본·Git·Source ZIP에서 직접 해시를 계산했다. Launcher
Runtime plan, 원격 Plan, Job Manifest, Runtime 요약과 종료 기록이 모두 같은 지문을
기록했다. 승인 JSON도 로컬·Git·ZIP 및 실행 기록에 일치한다. Runtime의 소스 지문 4개
(`runtime_smoke.py`, `models.py`, `qwen_scope.py`, `research.py`)는 각각 로컬·Source ZIP·
실행 Commit에서 다시 SHA-256을 계산했다. 원격 Plan·Job의 8개 입력 파일 지문은
Source ZIP의 파일과 로컬 Launcher Plan에 대조했다.
[독립 검증](independent_verification.json), [원격 Plan](plan.json),
[Job Manifest](job_manifest.json), [승인 실행 기록](authorization_execution.json).

## Runtime과 계측

| 순서 | Stage | 상태 | 소요(초) | 확인 범위 |
|---:|---|---|---:|---|
| 1 | Files | passed | 54.528629 | 고정 Revision, 파일 지문 14개, L4 및 네이티브 BF16 |
| 2 | Processor | passed | 10.020231 | 세 케이스의 Production Processor Prompt·후보·토큰·EOS 제약 |
| 3 | Model | passed | 2.437150 | Qwen3_5ForConditionalGeneration, CUDA 0, BF16 |
| 4 | SAE | passed | 2.305820 | Layer 5 Checkpoint, BF16, (d_model=2048), (d_sae=32768), Encoder [32768, 2048], Decoder [2048, 32768] |
| 5 | Hook | passed | 0.325418 | CUDA BF16 Synthetic Identity Hook 2회 |

Stage 합계는 69.617248초다. 첫 Stage 시작 09:42:05.119855 KST부터 마지막 Stage 종료
09:43:14.877266 KST까지는 69.757411초이며 Runtime 래퍼의 시작·종료 차는
69.759178초다. 세션 할당·업로드·원격 검증·Artifact 회수·자동 종료를 포함하는 관측
구간은 Launcher Manifest 생성 09:41:38.481755 KST부터 원본
`session_cleanup.json`의 로컬 mtime 09:43:31.499913 KST까지 약 113.018초다.
이 구간은 전체 실행 시간의 근사다. Launcher 진입·반환 시각의 별도 계측값은 미확인이다.
[독립 검증의 시간표](independent_verification.json).

`runtime_validation.json`의 `validated`는 5단계 검증 상태이고
`runtime_status.json`의 `succeeded`는 같은 실행의 래퍼 종료 상태다. 두 JSON 내부
Stage는 개별 Stage 파일과 데이터가 일치한다. Job Manifest는 `succeeded`와
`equivalence_validation=not_run`을 기록했다. 실제 Generate 0회, 추가 Qwen Forward
0회, Synthetic Hook Forward 2회, 차단된 Generate 0회, 차단된 Model Forward 0회,
`execution_ready=false`다. [검증 요약](runtime_validation.json),
[종료 상태](runtime_status.json), [Job 로그](job.log), [진단 로그](diagnostic.log).

| 역할 | 리포지터리 | 고정 및 검증된 Snapshot Revision |
|---|---|---|
| Model·Tokenizer | Qwen/Qwen3.5-2B-Base | `b1485b2fa6dfa1287294f269f5fb618e03d52d7c` |
| SAE | Qwen/SAE-Res-Qwen3.5-2B-Base-W32K-L0_50 | `132ea3697b591df9ee46d738aa1d528e3c6082f7` |

Stage 1은 Model 12행, Tokenizer 12행, SAE 2행을 기록했다. 공통 Snapshot 경로의
12쌍에서 해시 방식·해시·바이트·캐시·시간을 포함한 필드가 모두 일치했다. path로
중복 제거한 14개 파일의 크기 합과 캐시 미사용으로 기록된 Payload 합은 각각
5,108,219,234바이트다. 캐시 적중 0개, 미적중 14개, 고유 경로별
`fetch_and_verify_seconds` 합은 52.025431초다. 실제 네트워크 전송량은 미계측이다.
Runtime이 기록한 파일 크기, Git blob SHA-1 또는 LFS Payload SHA-256을 고정 Revision
메타데이터와 대조했다. GPU 가중치 원본은 이번 로컬 검증의 직접 해시 대상에 포함되지
않았다. Model·Tokenizer는 검증된 동일 Snapshot을 로더에 전달했고, SAE Checkpoint는
로딩 후 파일 지문도 일치했다. 로컬 Snapshot으로 로딩된 모델과 Tokenizer의
`_commit_hash` 필드는 `null`이며 Revision 연결은 Snapshot·Manifest·파일 지문에
근거한다. [파일·경로별 캐시와 Fetch 시간](stage_1_files.json),
[모델 로딩](stage_3_model.json), [SAE 로딩](stage_4_sae.json).

| Feature | 계수 | 요청·캐스트 Norm | 실제 Δ Norm | Residual Norm 전 → 후 | Δ / Residual | 비유한값 |
|---|---:|---:|---:|---:|---:|---:|
| 30908 | 8.5 | 8.499729 | 8.501246 | 45.254833 → 45.920422 | 0.187853 | 0 |
| 12207 | 8.0 | 8.001012 | 8.001834 | 45.254833 → 46.081852 | 0.176817 | 0 |

Norm과 비율은 두 Synthetic 토큰의 평균이다. [Hook 상세](stage_5_hook.json).

## Production Processor와 Runtime 환경

세 케이스 모두 원본 Prompt와 전체 Prompt Token ID 및 지문을 과거 Reference와 대조했다.
후보의 선행 공백은 Encode/Decode와 데이터셋 답안 비교에서 보존됐다. 각 후보의 완료
지점에서는 EOS `248044`만 허용됐고 도중에는 허용되지 않았다. 후보 자체에 EOS가
포함되지 않았고 PAD ID도 `248044`다. `completion_scope`는 실제 Generate의 EOS
종료 동작이 `not run`임을 기록한다. [전체 Prompt·Token ID·케이스별 플래그](stage_2_processor.json).

| Case ID | Prompt 토큰 수 | Correct 후보 / ID | Lure 후보 / ID | 공통 접두 / 분기 위치(0-based) |
|---|---:|---|---|---|
| `crt_fresh_v2_growth_019` | 109 | `" 55 days"` / [220, 20, 20, 2756] | `" 28 days"` / [220, 17, 23, 2756] | [220] / 1 |
| `crt_fresh_v2_growth_004` | 108 | `" 25 days"` / [220, 17, 20, 2756] | `" 13 days"` / [220, 16, 18, 2756] | [220] / 1 |
| `crt_fresh_v2_growth_016` | 106 | `" 49 days"` / [220, 19, 24, 2756] | `" 25 days"` / [220, 17, 20, 2756] | [220] / 1 |

실제 기록 환경은 NVIDIA L4, Capability (8, 9), Native BF16 `true`다. Python
3.13.16, PyTorch 2.14.1+cu130, CUDA Runtime 13.0, Transformers 5.24.1, Tokenizers
0.23.3, Accelerate 1.16.0, Hugging Face Hub 1.33.0, Triton 3.8.0,
`nvidia-cudnn-cu12` 9.28.1.4, cuDNN Runtime 92801이다. 모델과 텍스트 Config의
Attention Implementation은 `sdpa`다. `flash-linear-attention`, `causal-conv1d`,
`flash-attn`은 패키지 메타데이터 조회에서 미설치로 기록됐다. 기록 소스상 최적화
패키지가 없을 때 fallback 가능성이 있으며 Qwen Forward 0회로 실제 Linear Attention
커널 경로는 미검증이다.

`deterministic_algorithms=false`, `cudnn_deterministic=false`,
`cudnn_benchmark=false`, `cuda_matmul_allow_tf32=false`이며
`NVIDIA_TF32_OVERRIDE`, `CUBLAS_WORKSPACE_CONFIG`, `PYTHONHASHSEED`,
`CUDA_VISIBLE_DEVICES` 기록은 모두 `null`이다. cuDNN TF32 설정과 실행 간 결정론·수치
재현성은 미검증이다. VRAM 총량 23,659,151,360 B, Files 종료 시 가용
23,455,727,616 B, 종료 시 가용 18,389,008,384 B, 피크 할당 5,030,556,672 B,
피크 예약 5,035,261,952 B를 기록했다. [환경](stage_3_model.json),
[종료 VRAM](runtime_status.json).

## Claim과 세션

| Claim | 실행 주체 및 생성 위치 | 로컬에서 확인한 상태 | 크기 / SHA-256 |
|---|---|---|---|
| Launcher | 사용자 WSL, `results/.authorization_claims/validation-only-20261208-attempt6.json` | 존재, 할당 전 09:41:38.944461 KST 소비 | 471 B / `b447151dcf6510a985e48b365ce85182a91e43f4f48a7bb3d1873a47c78deb12` |
| Runtime Ledger | 원격 Runtime CLI, 추출된 Repo 아래 `results/.runtime_authorization_claims/validation-only-20261208-attempt6.json` | WSL 경로와 상위 Ledger 디렉터리 부재. 원격 코드는 파일 생성 Gate를 통과한 뒤 Stage에 진입. Ledger 파일 미회수 | 미확인 |
| Bootstrap Ledger | 원격 Bootstrap, `<REMOTE_WORKDIR>/mindscopex_authorizations/` | 배타 생성 이후에만 SHA 검사·Job 진행. 파일 미회수 | 미확인 |
| `.runtime_smoke_claim` | 원격 Runtime, Run Artifact 디렉터리 | ZIP과 추출본에 존재 | 0 B / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `.trace_job_claim` | 원격 Trace Job, Run Artifact 디렉터리 | ZIP과 추출본에 존재 | 0 B / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

Attempt6 승인은 소비됐고 재사용할 수 없다. 로컬 기록상 L4 논리적 할당 시도 1회,
`Session READY`, ZIP 회수와 Colab 로그 2종 확보 성공, 자동 stop 시도 1회 및
`returncode=0`이다. `server_assignment_status=unverified` 원본 값을 보존했다. HTTP POST
실제 횟수와 서버 할당 횟수는 미확인이다. 종료 후 세션 부재는 사용자 조회에서 보고됐다.
조회 전후 활성 세션·할당은 각각 0→0, 사용률은 0.00→0.00/hr, 잔액은 1783.43→1783.33 CU다.
0.10 CU는 관측 잔액 차이다. 최종 청구액과 시간당 비용은 미확인이다.
[할당](allocation_attempt.json), [회수](artifact_recovery.json), [종료](session_cleanup.json),
[사용자 관측 및 정제 타임라인](independent_verification.json).

## 보존과 공개 범위

`$HOME/ai/evidence_backup/mindscopex_attempt6_20261209/`에 원본 Run 전체와 WSL Launcher
Claim을 사용자 전용 권한으로 보존했다. 원본 27개(2,182,228 B)의 크기·SHA-256을 각각
대조했다. 디렉터리는 `0700`, 파일은 `0600`이다. 개인 백업의 `SHA256SUMS` 자체 SHA-256은
`0662ca271b2e94fec73ab13b1bd061176c615038e8abaab1ef69f43fac9ce5f1`이다.

Git 후보는 경로·호스트·사용자·Repo URL을 정제한 Runtime·운영 증거와 원본 지문이다.
원본 ZIP 두 개, 원본 Colab 로그·Bootstrap 및 Claim 원문은 개인 백업에 보존했다. Source
ZIP에는 기존 회사 신원 정보가 들어 있는 문서가 있으며 Artifact ZIP에는 승인 정책의 회사
신원·절대 경로와 GPU 캐시 경로가 들어 있다. Colab 타임라인은 내부 Endpoint와 할당·셀
식별자를 제외한 사건·시각·파일명만 담았다. 값이 들어 있는 자격증명, 이메일과 알려진
사내 신원·내부 Endpoint는 신규 Git 후보 점검에서 발견되지 않았다.
[원본/후보 SHA 및 변환 규칙](evidence-origins.tsv), [Git 후보 SHA-256](SHA256SUMS).
