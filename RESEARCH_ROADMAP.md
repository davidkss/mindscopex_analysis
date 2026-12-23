# MindScopeX 연구 Roadmap

기준일 2026-12-23 KST · 연구 목표, 일정, 진행 상태는 GitHub main의 이 문서에서 공유한다.
승인·실험 안전·협업 절차는 [운영 규칙](MINDSCOPEX_WORKFLOW_RULES.md)을 따른다.

## 연구 목표와 마감

SAE로 LLM 내부 메커니즘을 분석해 reasoning lure의 특이성, 인과성, 일반화를 검증한다.
Feature 30908 가설을 지지하지 않는 결과와 반례도 보고한다. 운영 체계는 이 연구를 지원한다.

| 마일스톤 | 사용자 확정 계획 |
|---|---|
| 핵심 실험 완료 | 2027-01-17 |
| 내부 논문 마감 | 2027-01-27 |
| 1차 제출 목표 · ICLR 2027 CogInterp Workshop | 2027-02-01 AoE |
| 2차 제출 목표 | NeurIPS 2027 Main Track |

마감은 사용자 확정 계획이다. 이번 문서 작업에서는 공식 CFP를 별도로 확인하지 않았다.
실험 결과와 제출 일정은 검증·승인과 실제 진행 상황에 따라 달라질 수 있다.

## 현재 상태

- **Authorization v2 PENDING 정책 Commit·Push 완료.**
  `27db1d76e9a0e0b7885f8039928b4677ee6278c5`는 독립 감사가 확인한 연구 코드의 기준이다.
  Research Harness 문서는 별도의 문서 Commit으로 검토한다.
- **독립 감사 PASS · GPT 최종 검토 GO.** 최신 CPU State A는 수집 926개 중
  920 PASS·6 SKIP·0 FAIL이다. B/C는 이전 동등성 증거를 재사용했고 신규 실행은 0회다.
  기존 F6 미완료분과 Codex 변이 17개 독립 재검증을 마쳤다. L-4는 정상 대조의 차단과
  변이 대조의 대상 assertion 실패를 확인했다.
- **L-4 절차 일탈 D-1.** 표적 시험 2회에서 Git 래퍼의 실행 비트가 사라져 호출별
  작업 디렉터리·목적지·종료 코드 기록과 래퍼의 목적지 차단이 적용되지 않았다.
  기타 격리 및 보호 대상 불변은 Claude Code 보고에 근거한다. 사용자가 2026-12-23에
  명시적으로 수용했고 GPT는 PENDING 정책 반영을 차단하지 않는다고 판정했다. 기록 공백은 남아 있다.
- **F1-A/B는 ICLR 2027 제출 이후 검토.** 사용자는 지정 회사 WSL, 신뢰된 운영자,
  검증된 CLI를 전제로 이번 단일 R2의 잔여 위험을 수용했다. 첫 실제 CLI 호출 전에
  도구 루트 5,220개를 읽기 전용으로 다시 대조한다. 변동이나 불확실성이 있으면 중단한다.
  이 대조가 보증하는 범위는 관측 시점의 등록 항목이다. 전체 실행 환경과 실행 중 불변은 미검증이다.
- **연구 결과 미확보.** 12월 10일 L4 할당 실패와 기존 소비 Claim을 보존했다. 새 L4
  Baseline과 인과 개입 결과는 없다. NV1·NV3는 NOT VERIFIED, NV2는 UNKNOWN이며
  NV-A/B/C의 기존 한계를 유지한다.
- **R2 PENDING · 신규 GPU 승인 NOT GRANTED · GPU NO-GO.**
  `growth019-baseline-20261210-l4-r2`의 Draft는 PENDING이다. Audit Anchor, 시간창 확정,
  승인 등록과 활성화는 별도 단계다. [R2 Draft](experiments/authorizations/growth019-baseline-20261210-l4-r2/draft.json)

상태 근거는 기준 Commit 메시지, [Authorization v2 감사](research/audits/2026-12-10-growth019-authorization-v2/README.md),
[운영 가이드](research/guides/growth019_baseline_authorization_v2.md), [12월 10일 일지](research/journal/2026-12-10.md),
12월 23일 Claude Code 최종 및 L-4 보고다. 원본 보고와 자료는 비공개로 보존한다.
최종 감사 265개 목록 SHA-256은 `293ccedc03b25a7b61d645f22a2849fb2cdcaa79fafb5bf5545a78af264bd7a6`,
L-4 19개 목록 SHA-256은 `6927a63a4b3e5123c87f638436367211771597f6c0c0a1c8e9e197ceaccb94ff`다.

## 다음 연구 순서와 완료 기준

1. Research Harness 문서 네 개를 작성하고 경량 검토 후 사용자가 별도 Commit·Push한다.
2. 연구 지문과 PENDING Draft 불변을 확인하고, GPT 검토에서 문서 Commit과 감사 기준의 관계를 확정한다.
   이후 기존 재승인 절차에 따라 Anchor, UTC 시간창, 명시적 사용자 승인, 등록, 활성화 Commit·Push,
   재승인 검증과 실행 직전 점검을 완료한다. 첫 CLI 호출 전 5,220개 재대조, 단일 할당,
   자동 재시도 0, 비용과 잔류 할당 위험에 관한 기존 조건을 유지한다.
3. 승인 후 Growth019 L4 통합 Baseline을 수행하고 실제 Phase와 Artifact를 검증한다.
   Draft의 Growth019·004·016 조건과 [고정 Criteria](experiments/inputs/growth019_baseline_criteria.json)를
   유지한다. 승인 범위 밖 개입은 금지한다.
4. Dose Response, Cross-Case 세 문항(Growth019·004·016), Feature 30908의 Random/Peer Feature
   대조군 실험을 설계한다. 각 실험은 연구 설계·통계·비용 검토와 별도 승인을 거친다.
   효과 크기·부호·반례·실패 조건을 분석한다.
5. 2027-01-17 핵심 실험, 01-27 내부 원고, 02-01 AoE 제출 목표에 맞춰 검증된 결과를 정리한다.
   마감까지 확보되지 않은 항목은 미실행 또는 한계로 표시한다.

기존 안전·연구 타당성·승인 기준을 지키며 가설 검증을 우선한다. F1 구현, 신규 변이 8종,
전체 CLI Manifest 자동 등록·재검증, 다중 할당과 Parent/Sub-Claim은 ICLR 2027 제출 이후 검토한다.

2026-12-23 Research Harness 문서 초안 작성. GPT 경량 검토와 사용자 문서 Commit·Push 대기.
