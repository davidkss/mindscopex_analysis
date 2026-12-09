# Growth019 L4 Baseline 통합 실험

기준 Git SHA는 `fe7341041c6f3bc790c19fa6fd949c7a49a44fd6`다. Attempt6에서 L4
고정 파일·Production Processor·BF16 모델·SAE 로딩과 Synthetic Hook을 확인했다. 이번 설계는
실제 무개입 생성, Layer 5 Residual과 SAE, 0계수 Hook, 제거 후 출력을 한 세션에서 비교한다.
[Attempt6 Runtime 감사](../audits/2026-12-09-attempt6-runtime/README.md).

## Reference와 환경

| 케이스 | 유형 | 출처에서 재계산한 Lure − Correct | 비교 규칙 |
|---|---|---:|---|
| Growth019 | `GENERATION_REFERENCE` | Raw −1.375, Processed −1.3749999850988388 | A100 생성·후보 순위·분기·EOS 및 후보별 Raw 값 |
| Growth004 | `TF_FIRST_REFERENCE` | −1.9999999403953552 | 같은 Prefix의 첫 분기 Margin, 후보별 Raw 값 미기록 |
| Growth016 | `TF_FIRST_REFERENCE` | −2.5000000298023224 | 같은 Prefix의 첫 분기 Margin, 후보별 Raw 값 미기록 |

Growth019의 원본 후보는 `" 55 days"`와 `" 28 days"`다. v1.2 §6의 `26 days` 표기는
원본과 불일치하여 채택하지 않았다. 공통 Prefix는 `[220]`, 첫 분기는 0-based 1,
선택 토큰은 20이다. Raw Lure/Correct는 18.875/20.25, Processed는
−1.6004126071929932/−0.22541262209415436이다. 생성 IDs는
`[220, 20, 20, 2756, 248044]`다. 두 Pilot Block의 동일 관측은 동일 세션 계열의 기록이다.
[생성 비교 원본 요약](../audits/2026-10-30-growth019-generation-comparison/summary.json),
[Pilot 독립 대조](../audits/2026-10-30-growth019-minimal-pilot/verification.json).

Growth004의 분기 Correct/Lure는 17/16, Growth016은 19/17이다. 두 케이스의
Behavior-compatible baseline CSV, Token Trajectory와 Attempt6 Processor에서 Prompt ID
지문·후보 토큰 ID·선행 공백·Prefix·분기 위치를 대조했다. CSV의 1-based 위치 2와 생성의
0-based 위치 1은 같은 답변 토큰을 가리킨다. Teacher-forcing은 각 후보를 `use_cache=False`로
별도 Forward해 분기 위치의 full-vocab FP32 log-softmax 차이를 기록한다. 공통 causal context에서
같은 분포라면 정규화 상수는 두 후보의 차에서 상쇄된다. 저장된 분기 logprob를 빼면 CSV
Margin과 일치하며 공통 첫 토큰의 score도 양쪽 후보에서 일치한다. 별도 Forward의 정확한
정규화 상수나 KV-cache 경로의 동등성은 미검증이다. 이 비교는 첫 분기 Margin으로 한정한다.
Full-answer Margin은 기준에서 제외했다. 다른 Prefix·입력이나 비교 근거가 없으면
`NEW_L4_BASELINE` 또는 `INCONCLUSIVE`로 분류하며 전체 생성 재현을 부여하지 않는다.
[Teacher-forcing 구현](../../scripts/diagnose_fresh_v2_full_answer_likelihood.py),
[프롬프트와 SHA·원본 수치](../../experiments/inputs/growth019_baseline_criteria.json).

| 환경 | A100 생성 Reference | Attempt6 L4 |
|---|---|---|
| 장치·Capability | NVIDIA A100-SXM4-40GB, 8.0 | NVIDIA L4, 8.9 |
| Python / CUDA | 3.13.16 / 13.0 | 3.13.16 / 13.0 |
| PyTorch / Transformers | 2.11.0+cu130 / 5.20.2 | 2.14.1+cu130 / 5.24.1 |
| Tokenizers / Accelerate | 0.23.3 / 1.15.0 | 0.23.3 / 1.16.0 |
| cuDNN / Triton | 92700 / 3.6.0 | 92801 / 3.8.0 |
| Attention / 모델 연산 | SDPA / BF16 | SDPA / BF16 |
| FLA / causal-conv1d / flash-attn | 미설치 | 미설치 |
| Deterministic / cuDNN Deterministic / Benchmark / Matmul TF32 | false / false / false / false | false / false / false / false |
| cuDNN TF32 | UNKNOWN | UNKNOWN |
| 실제 Linear Attention 커널 | fallback 경고 4종 관측, 개별 커널 실행 추적 미확인 | Forward 0회, 실행 경로 미검증 |

A100 모델은 R1이다. 환경의 Config 캐시 힌트에 해시가 있으나 가중치 로딩에 연결된
증거가 없다. A100 Tokenizer와 SAE는 R0이다. 원본 Tokenizer Revision과 SAE resolved
Revision 필드가 비어 있다. 이후 pinning 증거의 SHA는 새 실험 입력으로만 사용한다.
고정 Model·Tokenizer는 `b1485b2fa6dfa1287294f269f5fb618e03d52d7c`, SAE는
`132ea3697b591df9ee46d738aa1d528e3c6082f7`다. `REPRODUCED`는 등록된 교차 환경
관측 기준에 대한 판정이며 동일 Revision과 실행 경로의 입증은 별도다.
[Revision 원본 조사](../audits/2026-10-30-feature-specificity-cross-case/revision_evidence.json).

## 고정 생성과 수치 기준

평가 입력은 Chat Template 없이 Production Processor의 기본 Prompt Tokenization으로 고정한다.
후보는 `add_special_tokens=False`, Greedy `do_sample=False`, 1 beam·1 sequence,
`use_cache=True`, `max_new_tokens=16`, `renormalize_logits=True`, EOS/PAD `248044`,
단일 Prompt용 전부 1인 Attention Mask다. Production Candidate Trie와
`prefix_allowed_tokens_fn`, `eval()`, `inference_mode()`를 사용한다. 각 호출의
입력 캐시는 새로 시작한다. 기록된 역사적 유효 설정과 원본에서 미확인인 항목은
기준 JSON에서 구분했다. Runtime이 실제 Processor 조합과 가용 GPU·라이브러리·결정론
설정을 남기며 환경 불일치는 연구 호출 전에 중단한다.

Reference 주석의 FP32 점수 저장과 BF16 모델 연산을 구분한다. BF16 ULP는 정규값에서
`2**(floor(log2(abs(x))) - 7)`, 0·subnormal에서 `2**-133`이다. 정확히 2의 거듭제곱
값에서는 해당 binade의 간격을 사용한다. Growth019의 Raw 후보별 허용폭은
각각 0.125, 합산 Margin 허용폭은 0.250이다. Growth004·016은 후보별 Raw 기준값 부재로
`U=max(abs(L4 Raw Lure), abs(L4 Raw Correct), abs(TF First Margin))`에서
`2 × BF16_ULP(U)`를 적용한다. 동일한 TF First Margin에서도 관측된 L4 Raw Logit의
크기가 다른 BF16 구간에 속하면 허용폭이 달라진다. 규칙은 실행 전에 고정되며, 실행
후에는 실제 기준점과 허용폭을 기록한다. Near-zero는
`abs(Reference Margin) <= Margin 허용폭`이며 작은 부호 변동을 표시한다. 정확
일치 항목 위반을 승격하지 않으며 정확 동률은 부호 강제에서 제외한다.

Processed는 같은 step의 허용 후보 Raw에 대해 max shift → 지수 → 합 → log → 차로
계산한 log-softmax를 기준으로 삼는다. 후보 수는 최대 2, FP32 epsilon은 `2**-23`이다.
각 연산과 FP32 저장 반올림을 포함하는 등록 허용식은
`abs(actual−expected) <= 8 × 2**-23 × max(1, abs(expected))`다. 후보 이외는
마스킹된 `−inf`, 허용 후보와 Raw에는 유한값이 필요하다. 현재 GPU 값으로 상수를
조정하지 않는다. [수치 기준 및 비교](../../experiments/growth019_baseline_checks.py).

## Phase 게이트와 증거

| Phase | Generate / Forward 기대값 | 조건과 결과 |
|---|---:|---|
| A | 9 / 45 | 세 케이스별 무개입 3회. 최종 IDs, EOS, 후보 값과 모든 step의 Raw·Processed 원시 바이트 지문 일치가 B 진입 조건 |
| B | 3 / 15 | 실제 Layer 5 Capture, SAE TopK Encode 및 Decoder Reconstruction. A와 출력 일치, 토큰별 Feature 및 통계 기록 |
| C | 3 / 15 | Layer 5 / 30908 / 0 / all. 계수 적용 전 방향 검사, 실제 residual clone과 덧셈, B–C 편집 전 맥락·해시, A의 최종 바이트 대조 |
| D | 3 / 15 | finally 제거 및 초기 Hook Registry 복원 뒤 No-hook으로 A의 출력 재확인 |

A 내부 반복 실패 또는 Runtime 안전 실패는 후속 Phase를 차단한다. A 내부 반복 일치 시
Reference 판정과 독립적으로 B–D를 진행한다. B·C의 과학적 실패는 안전성이 유지되는 경우 후속
Phase를 허용한다. B Capture가 없으면 C에서 B–C 비교가 `INCONCLUSIVE`다. 0계수 진단은
PyTorch 실제 `aten.add.Tensor` 호출과 반환 텐서를 확인한다. Signed-zero 변화는 Residual
값 비교에 별도 기록하고 최종 출력 비트 비교에는 동일성을 요구한다. SAE Encoder·Decoder는
캡처 후 실행하고 Reconstruction은 모델에 주입하지 않는다. 구조·유한성을 검증하며 L0나
Reconstruction 품질 임계값은 두지 않았다.

정상 Generate/Forward는 18/90이며 상한은 18/288이다. Capture·Zero Hook·실제 덧셈·SAE
Encode·Decode는 각각 기대 15, 상한 48이다. 추가 Forward·Nonzero 개입·재할당 기대와
상한은 0, 논리적 할당은 1이다. 런타임은 연구 호출, Launcher는 할당과 회수 무결성을
확인한다. 모델 Forward는 실제 `forward` 진입이며 성공한 Generate와 별도다.
Artifact는 케이스별 Phase A 첫 성공의 Raw 텐서 5개를 native dtype, little-endian
C-order 바이트로 기록하고 모든 실행의 step별 Raw/Processed dtype·shape·SHA-256을
남긴다. 텐서당 2,000,000 B, 관리 Artifact 총 64 MiB 상한과 읽기 대조를 적용한다.
모델 로딩이나 Phase 실패 시 남은 증거도 회수하도록 구성했다.

Technical PASS는 A–D·정확 예산·Artifact 검사를 모두 통과해야 한다. 이 조건과 Growth019
`REPRODUCED` 또는 `QUALITATIVE`가 후속 개입 설계의 진입 기준이다. `NOT REPRODUCED`,
기술 실패 또는 판정 불능은 후속 개입을 보류한다. 해당 실행 세션에서는 Nonzero 개입을
수행하지 않는다. [운영 가이드](../guides/growth019_baseline_l4.md).
