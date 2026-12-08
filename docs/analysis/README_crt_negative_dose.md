# CRT 음수 계수 개입의 행동 분석

입력 파일은 `/home/davidkss/ai/mindscopex_analysis/results/runs/20261021-162417_study_transfer_fresh_v2_negative_dose_f30908_seed1_2b/artifacts/behavioral/generations.json`이다.

SHA-256은 `d877969dd9a10ef1730d12d18a2be014502c00f6026a1bd90103cfcb0ada1dc9`이다.

실험 설정은 Qwen/Qwen3.5-2B-Base, SAE Layer 5, Feature 30908, crt_fresh_v2, Seed 1, binary_choice다. 입력 JSON에는 모델 메타데이터가 없다.

## 실제 입력 스키마

최상위 배열은 객체 여섯 개로 구성된다. 각 객체는 coefficient(숫자), output_mode(문자열), baseline_rows와 steered_rows(배열)를 포함한다. 각 행의 case_id, family, answer, label은 모두 문자열이다. family 값은 crt_difference, crt_rate, crt_growth이며 label 값은 lure, correct다. 같은 계수 내에서는 case_id를 기준으로 Baseline 행과 개입 후 행을 연결한다.

## 지표 및 검증

정답 전환율 = Lure→Correct / Baseline의 Lure 건수. 오답 전환율 = Correct→Lure / Baseline의 Correct 건수. 전체 정답률 = 개입 후 Correct 건수 / N. 순개선 = (Lure→Correct − Correct→Lure) / N이며, 정답률의 차이를 나타낸다. CSV에는 백분율로 환산하기 전의 비율을 기록하고, 정의할 수 없는 조건부 비율은 빈 셀로 둔다.

계수 집합이 예상과 정확히 일치하는지, ID가 고유한지, 계수 간 Baseline 행이 동일한지, ID 집합과 문항 유형이 일치하는지, 라벨이 두 값 중 하나이고 응답이 일관적인지 확인했다. 계수 0에서 Baseline 행과 개입 후 행이 정확히 일치하고, 전환 건수의 합이 N과 같은지도 확인했다. 누락되거나 일관성이 없는 기록은 산출물을 생성하기 전에 오류로 처리한다.

## 전체 결과

| 계수 | N | L→C | C→L | L→L | C→C | 정답 전환율 | 오답 전환율 | 정답률 | 순개선 (pp) |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 40 | 0 | 0 | 20 | 20 | 0.00% | 0.00% | 50.00% | +0.00 |
| -1 | 40 | 0 | 2 | 20 | 18 | 0.00% | 10.00% | 45.00% | -5.00 |
| -2 | 40 | 0 | 9 | 20 | 11 | 0.00% | 45.00% | 27.50% | -22.50 |
| -4 | 40 | 1 | 18 | 19 | 2 | 5.00% | 90.00% | 7.50% | -42.50 |
| -7 | 40 | 9 | 6 | 11 | 14 | 45.00% | 30.00% | 57.50% | +7.50 |
| -8 | 40 | 10 | 6 | 10 | 14 | 50.00% | 30.00% | 60.00% | +10.00 |

## 문항 유형별 결과

| 계수 | 문항 유형 | N | L→C | C→L | L→L | C→C | 정답률 |
|---|---|---|---|---|---|---|---|
| 0 | crt_difference | 14 | 0 | 0 | 9 | 5 | 35.71% |
| 0 | crt_rate | 13 | 0 | 0 | 3 | 10 | 76.92% |
| 0 | crt_growth | 13 | 0 | 0 | 8 | 5 | 38.46% |
| -1 | crt_difference | 14 | 0 | 1 | 9 | 4 | 28.57% |
| -1 | crt_rate | 13 | 0 | 1 | 3 | 9 | 69.23% |
| -1 | crt_growth | 13 | 0 | 0 | 8 | 5 | 38.46% |
| -2 | crt_difference | 14 | 0 | 3 | 9 | 2 | 14.29% |
| -2 | crt_rate | 13 | 0 | 4 | 3 | 6 | 46.15% |
| -2 | crt_growth | 13 | 0 | 2 | 8 | 3 | 23.08% |
| -4 | crt_difference | 14 | 0 | 4 | 9 | 1 | 7.14% |
| -4 | crt_rate | 13 | 1 | 10 | 2 | 0 | 7.69% |
| -4 | crt_growth | 13 | 0 | 4 | 8 | 1 | 7.69% |
| -7 | crt_difference | 14 | 7 | 0 | 2 | 5 | 85.71% |
| -7 | crt_rate | 13 | 1 | 2 | 2 | 8 | 69.23% |
| -7 | crt_growth | 13 | 1 | 4 | 7 | 1 | 15.38% |
| -8 | crt_difference | 14 | 7 | 0 | 2 | 5 | 85.71% |
| -8 | crt_rate | 13 | 1 | 2 | 2 | 8 | 69.23% |
| -8 | crt_growth | 13 | 2 | 4 | 6 | 1 | 23.08% |

관측된 최고 정답률은 계수 -8에서 60.00%였다. 정답 전환은 10건, 오답 전환은 6건이었고, 순개선은 +10.00 퍼센트포인트였다.

Baseline에서 정답을 낸 문항은 20/40(50.00%)이었다.

이 결과는 단일 Seed와 별도로 떼어 둔 평가 문항 집합에서 얻은 기술 통계다. 여러 Seed에 걸친 효과나 제약 없는 생성에서의 효과는 이 결과만으로 확인할 수 없다.

산출물은 coefficients.csv(6행), families.csv(18행), transitions.csv(240행), correction_rate.png, overall_accuracy.png다.

## 재현 방법

```bash
.venv/bin/python scripts/analyze_crt_negative_dose.py --input results/runs/20261021-162417_study_transfer_fresh_v2_negative_dose_f30908_seed1_2b/artifacts/behavioral/generations.json --output results/analysis/crt_negative_dose_seed1_new
```

출력 디렉터리는 실행 전에 존재하지 않아야 한다. 이 스크립트는 모델이나 GPU 라이브러리를 로드하지 않는다.
