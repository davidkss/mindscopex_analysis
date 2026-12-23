# Growth019 Baseline L4 운영 가이드

**사용자 승인 및 로컬 정책 등록 완료 · 독립 활성화 감사 대기 · 실제 GPU NO-GO.**
사용자 회사 WSL에서 실행할 정책이다.
승인 ID는 `growth019-baseline-20261209-l4`, Run ID는 `growth019_baseline_l4_2b`,
논리적 Session ID는 `mindscopex-growth019-baseline-20261209`다. 기존 Attempt6 승인은
이미 소비됐으며 이 실험에서 사용할 수 없다. NVIDIA L4 이름 정확 일치, Capability (8, 9),
네이티브 BF16 및 Layer 5 BF16 SAE를 사용한다. 개입 계수는 0만 허용한다.
[고정 판정 기준](../../experiments/inputs/growth019_baseline_criteria.json),
[최종 승인 JSON](../../experiments/inputs/growth019_baseline_authorization.json),
[등록 SHA](../../experiments/inputs/growth019_baseline_authorization.sha256).

## 승인 순서

1. CPU 구현과 판정 기준 SHA 확정 후 Claude Code 읽기 전용 감사 및 GPT 최종 검토
2. 사용자가 PENDING Commit·Push
3. 해당 PENDING Commit의 판정 기준 SHA와 승인된 소스 콘텐츠 지문을 지정한 별도 GPU 승인
4. 최종 정책과 로컬 등록 SHA 준비, CPU 재검증, 독립 활성화 감사 및 GPT 최종 검토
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

승인은 PENDING Commit `dfa045d7604d6be36db98feea991b45bb54bb912`의 Source 461개와
콘텐츠 SHA-256 `5e43db94fb6ad2b0e7a056d0e0473f7586bec69e88199ab3ebb93b2f12987c3b`에
결합됐다. 최종 승인 SHA-256은
`c85eb3f42489d7a2d4d2f42dbc34a0a8997233f4b51e791dfab5fec48c8921af`이다.
`execution_ready=true`는 코드의 로컬 등록 상태다. 독립 활성화 감사, GPT 최종 검토,
사용자 활성화 Commit·Push 및 직전 점검이 끝날 때까지 실제 GPU 실행은 NO-GO다.

격리 CPU에서 Bootstrap과 같은 `python -m pip install -q -e .`를 실행했으며 오프라인
빌드 격리에서 Hatchling을 해결하지 못했다. 캐시된 빌드 도구를 읽어
`--no-build-isolation --no-deps`로 수행한 프로젝트 Editable Install은 성공했고
Source 파일 461개의 경로와 SHA가 일치했다. 원격의 전체 설치 및 의존성 경로는
**NOT VERIFIED**이며 독립 활성화 감사와 GPT 최종 검토에서 판단한다.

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

2026-12-09 KST 사용자는 Attempt6 대비 Python·PyTorch·cuDNN 등의 환경 Drift로 모델
로딩 뒤 `SafetyFailure`가 발생할 가능성과, 실제 Hugging Face의 Logits Processor·
Hybrid Cache·5-step EOS가 Phase A 첫 생성에서 달라 안전 중단할 가능성을 보충 승인문으로
명시적으로 수락했다. 이 경우에도 소비된 승인과 Claim은 재사용할 수 없고 재실행에는
새 정책과 사용자 명시 승인이 필요하다.
[사용자 승인 원문 및 보충 승인](../journal/2026-12-09.md).

## 승인된 정책의 CPU Dry-run

```bash
bash experiments/run_colab.sh experiments/configs/growth019_baseline_l4_2b.toml \
  --session mindscopex-growth019-baseline-20261209 --gpu L4 \
  --allocation-attempts 1 --allocation-retry-delay 0 --exec-timeout 900 --dry-run
```

CPU Dry-run은 Source ZIP, Config, Launcher Manifest, Bootstrap을 생성한다. 실제 실행은
별도 사용자 승인, 활성화 검증·감사, Commit·Push, 직전 점검이 완료된 이후 사용자 WSL에서만
진행한다. [실험 설계](../plans/2026-12-09_growth019_baseline.md).

## 후속 실행별 승인 정책 v2

위 절차는 2026-12-09에 등록하고 이후 소비한 최초 Baseline 승인에 대한 이력이다.
다음 실행은 `--authorization`에 새 실행별 ID를 지정하는 v2 정책을 따른다. 신규
Draft는 PENDING이며 독립 감사·최종 검토와 사용자 승인 전 실제 GPU 실행은 NO-GO다.
[실행별 승인 정책과 CPU 검증](growth019_baseline_authorization_v2.md).

승인 활성화 및 GPU 할당 직전에는 지정 환경의 Windows 동기화 상태와 Windows·WSL의 UTC를
확인한다. 조회 오류·동기화 불확실 또는 두 UTC의 절댓값 차이가 30초를 초과하면 중단한다.
[Windows와 WSL 사전 점검 절차](growth019_baseline_authorization_v2.md#windows와-wsl의-utc-사전-점검).
