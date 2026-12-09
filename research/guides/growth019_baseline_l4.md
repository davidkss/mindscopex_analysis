# Growth019 Baseline L4 운영 가이드

**신규 승인 PENDING · 실제 GPU NO-GO.** 사용자 WSL에서만 실행할 신규 정책이다.
승인 ID는 `growth019-baseline-20261209-l4`, Run ID는 `growth019_baseline_l4_2b`,
논리적 Session ID는 `mindscopex-growth019-baseline-20261209`다. 기존 Attempt6 승인은
이미 소비됐으며 이 실험에서 사용할 수 없다. NVIDIA L4 이름 정확 일치, Capability (8, 9),
네이티브 BF16 및 Layer 5 BF16 SAE를 사용한다. 개입 계수는 0만 허용한다.
[고정 판정 기준](../../experiments/inputs/growth019_baseline_criteria.json),
[승인 Draft](../../experiments/inputs/growth019_baseline_authorization_draft.json).

## 승인 순서

1. CPU 구현과 판정 기준 SHA 확정 후 Claude Code 읽기 전용 감사 및 GPT 최종 검토
2. 사용자가 PENDING Commit·Push
3. 해당 PENDING Commit의 판정 기준 SHA와 승인된 소스 콘텐츠 지문을 지정한 별도 GPU 승인
4. 별도 변경으로 최종 정책과 로컬 등록 SHA 준비, CPU 재검증 및 독립 활성화 감사
5. 사용자가 활성화 Commit·Push
6. 실행 직전 환경·세션 점검, 승인된 단일 실행, 회수 및 자동 종료 확인

최종 정책에는 PENDING Commit에서 확정한 기준 JSON·Config의 전체 SHA-256과 정렬된
실행 Source 콘텐츠 SHA-256을 바인딩한다. 파일별 SHA-256 인벤토리는
`experiments/`, `src/`, `scripts/`의 Python·Shell·JSON·TOML·CSV 및
`pyproject.toml`, `uv.lock`을 포함한다. 최종 승인 JSON과 별도 등록 SHA 파일은
Source 콘텐츠 인벤토리에서 제외해 자기참조를 방지한다. Launcher는 별도로 전송 ZIP
전체 SHA-256을 계산하고 원격 Bootstrap과 Job에서 확인한다. PENDING Commit·Push 및
승인 활성화 Commit·Push의 검토와 실제 GitHub HEAD 확인은 운영 게이트다.
[정책 코드](../../experiments/growth019_baseline_policy.py).

## 실행 직전 및 사후 점검

회사 WSL의 지정 Hostname·사용자·Checkout과 작업 트리 clean, HEAD와 원격 main 일치,
최종 승인 SHA와 기준 SHA 일치를 확인한다. 기존 H2 Gate와 6개 Fingerprint,
CLI 0.7.5, requests 2.34.2, google-auth 2.62.1, urllib3 2.8.0을 적용한다.
오프라인 CLI Preflight 11 PASS 및 기존 F1 TLS 점검 PASS가 필요하다. 실제 조회에서
활성 Session 0, 할당 0, Usage Rate 0.00/hr를 확인하고 CU 잔액을 기록한다.
새 Launcher와 Runtime Claim 파일 및 Symlink Ledger 부재를 확인한다.
[CLI·Claim 운영 절차](attempt6_pending_validation.md),
[회사 CA와 F1 TLS](colab_cli_corporate_ca_tls.md).

Growth004·016의 TF First Margin 비교에 쓰는 허용폭은 사전 등록한 규칙으로 계산한다.
후보별 Reference Raw Logit이 없어 L4 실측 Logit의 BF16 크기 구간에 따라 허용폭이
달라진다. 적용된 기준점과 허용폭을 결과에 남긴다.
[Fallback 계산식](../plans/2026-12-09_growth019_baseline.md#고정-생성과-수치-기준).

Claim은 할당 전에 소비된다. 논리적 할당 최대 1회, 자동 재시도와 재할당 0회,
실행 Timeout 900초다. 401 인증 갱신과 307/308 Redirect는 HTTP POST를 다시 보낼 수 있다.
중복·잔류 할당과 청구 지연 가능성이 있고 최종 CU·비용 상한은 강제할 수 없다.
900초 Timeout은 원격 실행 대기 제한이다. 3–10분, 0.2–0.6 CU는 계획용 추정치다.
실패하거나 결과가 불확실하면 기존 Claim을 보존한다. 오래된 Checkout·Archive에는
최신 승인 정책이 소급 적용되지 않는다. 자동 회수·종료 뒤 세션, 활성 할당, 사용률,
CU 잔액을 다시 조회하고 원본 기록을 별도 보존한다.

## PENDING CPU 준비

```bash
bash experiments/run_colab.sh experiments/configs/growth019_baseline_l4_2b.toml \
  --session mindscopex-growth019-baseline-20261209 --gpu L4 \
  --allocation-attempts 1 --allocation-retry-delay 0 --exec-timeout 900 --dry-run
```

CPU Dry-run은 Source ZIP, Config, Launcher Manifest, Bootstrap을 생성한다. 실제 실행은
별도 사용자 승인, 활성화 검증·감사, Commit·Push, 직전 점검이 완료된 이후 사용자 WSL에서만
진행한다. [실험 설계](../plans/2026-12-09_growth019_baseline.md).
