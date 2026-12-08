# 2026-12-08 Attempt6 Claude 웹 독립 검토 기록

기준 HEAD는 `c7e4944fbe9d1c853403298e3e40e8e9e7ca3189`다. 검토 내용은 사용자가
전달한 Claude 웹 의견과 통합 지시서 v2.2에 근거한다. 아래 Codex 반영 및 검증과
Claude 웹의 판단을 구분했다.

| 의견 | 전달받은 요구와 반영 결과 |
|---|---|
| H-A 및 §11.1 | T4 고아 할당 1건 해제와 세션·할당·사용률의 사전·사후 확인을 반영했다. H-A 해소는 약 13:59 KST 수동 진단 당시의 관측이며 공식 Attempt5·6 실행과 별개다. |
| H-B | `NVIDIA L4` 장치명 완전 일치를 적용했다. 후속 N6-L1에서 L4의 기대 CUDA Capability `(8, 9)`도 명시적으로 고정했다. |
| M-1 | L4를 후속 2B 실험의 우선 후보로 기록했다. 후속 실험과 수치적 동등성 평가는 별도 범위다. |
| M-2 및 §11.2 | Attempt5는 활성화 이력이 없는 Draft로 퇴역했다. 모의 최종 정책과 SHA로도 재등록할 수 없다. |
| M-3 | Config·Launcher 옵션·실제 장치명에 정책의 GPU를 적용했다. |
| M-4 | Runtime 장치명·Capability·네이티브 BF16·VRAM과 Python·PyTorch·CUDA·Transformers 버전을 기록한다. |
| L-1 | 기존 CLI Preflight 및 네 패키지·여섯 지문 기준을 유지했다. 실제 설치 환경의 통과는 Claude Code 독립 감사에 별도 기록했다. |
| L-2 | `--exec-timeout 900`을 유지했다. 실제 다운로드·모델 로딩 시간과 900초의 충분성은 미확인이다. |
| L-3 | L4 가용성·CU 소비율·총비용 및 서버의 실제 할당 수는 미확인이다. |
| §11.3 | 다운로드 전에 네이티브 BF16을 확인하고 에뮬레이션만 제공하는 환경은 중단한다. 기존 Model·SAE의 실제 dtype 검사를 유지했다. |

N6-L1 보완은 Runtime의 Capability 검사에 한정했다. Draft·Config와 고정 Revision,
5단계 검증과 호출 예산을 보존했다. 실제 GPU 실행은 NO-GO다.
[Attempt6 실행 가이드](../guides/attempt6_pending_validation.md),
[Claude Code 독립 감사 및 후속 보완](2026-12-08_attempt6_claude_code.md).
