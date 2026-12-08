# Growth019 A100 0/+7/+8 산출물 비교

검증 완료

모든 Margin은 Lure에서 Correct를 뺀 값이다. TF는 Teacher-forced 점수를, ‘실제’는 생성 과정에서 관측한 값을 가리킨다.

| 계수 | 실제 Raw | 실제 Processed | TF 첫 분기 | 전체 응답 | 실제−TF | 계수 0 대비 Raw 변화량 | 응답 | 라벨 | EOS / 동등성 |
|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| 0 | -1.375000000 | -1.374999985 | -1.375000060 | -1.460028678 | 0.000000060 | 0.000000000 | 55 days | correct | 통과 / 통과 |
| 7 | -0.375000000 | -0.375000000 | -0.500000000 | 1.573784351 | 0.125000000 | 1.000000000 | 55 days | correct | 통과 / 통과 |
| 8 | 0.000000000 | 0.000000000 | -0.125000000 | 0.733229876 | 0.125000000 | 1.375000000 | 28 days | lure | 통과 / 통과 |

## 인접 조건 간 전환

[{"from_coefficient": 0, "to_coefficient": 7, "raw_margin_delta": 1.0, "from_label": "correct", "to_label": "correct", "answer_changed": false}, {"from_coefficient": 7, "to_coefficient": 8, "raw_margin_delta": 0.375, "from_label": "correct", "to_label": "lure", "answer_changed": true}]


## 실행 환경 (전체 값과 입력 SHA-256은 summary.json에 기록)

| 필드 | 비교 결과 |
|---|---|
| environment.model_id | 기록된 값이 일치함 |
| environment.model_configs.model._commit_hash | 기록 없음 |
| environment.model_configs.text._commit_hash | 기록 없음 |
| environment.tokenizer_name_or_path | 기록된 값이 일치함 |
| environment.tokenizer_revision_metadata.revision | 기록 없음 |
| environment.tokenizer_revision_metadata._commit_hash | 기록 없음 |
| environment.cached_config_snapshot_hint | 기록된 값이 일치함 |
| sae.repo_id | 기록된 값이 일치함 |
| sae.resolved_revision | 기록 없음 |
| sae.dtype | 기록된 값이 일치함 |
| sae.device | 기록된 값이 일치함 |
| environment.torch | 기록된 값이 일치함 |
| environment.transformers | 기록된 값이 일치함 |
| environment.packages | 기록된 값이 일치함 |
| environment.requested_dtype | 기록된 값이 일치함 |
| environment.model_configs | 기록된 값이 일치함 |
| environment.parameter_groups | 기록된 값이 일치함 |
| environment.cuda_runtime | 기록된 값이 일치함 |
| environment.cudnn_version | 기록된 값이 일치함 |
| environment.gpus | 기록된 값이 일치함 |
| environment.generation_config | 기록된 값이 일치함 |
| environment.deterministic_algorithms | 기록된 값이 일치함 |
| environment.environment_variables | 기록된 값이 일치함 |
| config_without_coefficient | 기록된 값이 일치함 |
| source_hashes | 기록된 값이 일치함 |
| input_hashes | 기록된 값이 일치함 |

## 검증 실패 항목

[]

## 한계

- 모델·Tokenizer·SAE의 Revision이 기록되지 않았다. null 값이 같아도 같은 Revision을 사용했는지는 확인할 수 없다.
- 캐시 스냅샷 경로는 실제로 로드한 모델·Tokenizer Revision을 추정할 단서이며, Revision을 확정하기에는 충분하지 않다.
- 단일 문항에 세 조건을 적용했다. Seed 2/4는 과거 기록을 참조한 값으로, 새로 반복 측정한 결과에는 포함되지 않는다.
- 동등성 검증은 같은 계수에서 계측 경로와 비계측 경로를 비교한다.
- +8에서 기록된 Margin은 0으로 동률이다. Lure의 Logit이 더 높았다는 근거는 없다.
- Teacher forcing과 실제 생성은 별개의 연산 경로를 사용한다.
