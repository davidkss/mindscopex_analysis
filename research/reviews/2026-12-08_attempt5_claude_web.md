# 2026-12-08 Attempt5 Claude 웹 검토 기록

기준 Git SHA는 `e85f115bab03570a47e2991d67c980158262e0e7`이다. 사용자 제공 최종 지시서
v2.1에 따르면 Claude(claude.ai)는 저장소를 열람했고 테스트를 실행하지 않았다. 1차 독립
설계 검토는 **CONDITIONAL GO**, 2차 지시서 v2.0 검토는 **GO**였다. 아래 GPT 판단은
제공된 지시서에서 옮겼다. 개별 회차의 원문과 시각은 직접 확인하지 못했다. Codex가 확인한
구현 근거와 실제 시험 결과는 마지막 열과 연구 일지에 기록했다.

| 의견 | 심각도 | 문제와 GPT 판단 | 반영과 확인 근거 |
|---|---|---|---|
| H1 | 높음 | Attempt3·4 ID를 열거해 신규 승인에서 환경 Gate가 빠질 수 있었다. 채택. | 활성 승인을 검증한 모든 Validation-only Launcher가 같은 Gate를 호출한다. Attempt5 Gate 호출, Claim 이후 할당 순서, Gate 실패 무호출을 Mock으로 검증했다. |
| H2 | 높음 | 지정 PC·WSL 사용자·checkout을 강제하지 않았다. 채택. | OS hostname, UID→계정명, 코드와 Launcher Root 및 정책 경로를 비교한다. 환경변수 표시값과 실제 신원이 다른 경우를 검사했고, 원격 Runtime에는 로컬 환경 검사를 적용하지 않는다. |
| M1 | 중간 | 예전 checkout에는 퇴역이 소급되지 않는다. 집 PC 확인은 보류한다는 조건으로 부분 채택. | Attempt3·4 `UNKNOWN`, 이전 실행 파일·Archive의 잔여 위험, 재사용 금지를 가이드와 일지에 기록했다. |
| M2 | 중간 | Attempt별 활성 슬롯 특수 분기가 늘어났다. 채택. | 현재 Draft·퇴역 정책 기록·단일 활성 슬롯을 구분했다. 미등록 상태 활성 슬롯은 `None`이며, 기존 Attempt3·4 정책 재구성을 보존했다. |
| M3 | 중간 | CLI 의존성·Fingerprint 재검증이 필요하다. 채택. | 오프라인 실제 설치 버전 및 6개 파일 지문을 대조했다. `google-auth`와 requests transport 지문 불일치로 Gate가 차단했다. 기존 허용값을 보존했다. |
| L1 | 낮음 | Claim이 할당 전에 소비돼 미할당 실패에도 승인이 소비될 수 있다. 채택. | 기존 배타 Claim 보존 정책을 유지했다. 기존·불확실 세션의 할당 중단과 Claim 보존·중복 거부를 Mock으로 확인했다. |
| L2 | 낮음 | 이전 승인 전체를 차단해야 한다. 채택. | PENDING과 Mock 활성화에서 과거 5개 승인을 대상으로 Launcher·Job·Runtime·Claim 차단을 확인했다. |
| L3 | 낮음 | 실제 실행 직전에는 설치한 CLI 0.7.5로 세션을 재조회해야 한다. 채택. | 가이드에 0.7.5의 세션 목록과 Attempt3·4·5의 세션별 조회를 기록했다. 실제 조회는 사용자 사전 점검이다. |

2차 검토 보완으로 `google-auth 2.62.1` 복구 제안만 기록했다. 실제 환경 변경과 새
Fingerprint 허용은 별도 사용자 승인 및 검토 사항이다. 유효 사용자명 검증, 실제 실행 직전
동일 Gate·F1 TLS·세션·CU 점검도 반영했다. 설치된 2.63.3과 캐시의 2.62.1은 오프라인
Mock으로 비교했다. 집·회사 WSL 간 Artifact와 Tokenizer 캐시 차이는 CPU Skip 사유로
구분한다.

[이번 CPU 검증·CLI 비교·남은 상태](../journal/2026-12-08.md),
[Attempt5 실행 가이드](../guides/attempt5_pending_validation.md).
