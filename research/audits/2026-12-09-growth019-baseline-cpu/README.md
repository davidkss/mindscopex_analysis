# Growth019 Baseline CPU 구현 독립 감사 자료

기준 Git HEAD와 GitHub main은 `fe7341041c6f3bc790c19fa6fd949c7a49a44fd6`다.
이 자료는 Claude Code의 읽기 전용 감사 대상이다. 신규 GPU 정책은 PENDING이며
이번 작업의 실제 GPU 실행은 NO-GO다.
[설계](../../plans/2026-12-09_growth019_baseline.md),
[실행 가이드](../../guides/growth019_baseline_l4.md).

## 독립 감사 체크리스트

1. Growth019 Raw·Processed 및 TF First 수치를 원본에서 각각 재추출하고 차이를 순서대로 다시 계산한다.
2. 판정 기준 JSON의 모든 출처 경로·SHA와 근거 파일 바이트를 대조한다.
3. Growth004·016의 Prompt 지문, 공통 Prefix, 분기 index, 후보 ID와 TF 정규화·cache 전제를 확인한다.
4. A100 Model R1과 Tokenizer·SAE R0 및 고정 신규 Revision을 별도로 확인한다.
5. 후보별 ULP와 합산 Margin, 후보별 Raw 부재의 고정 Fallback을 경계에서 재계산한다.
6. Near-zero, 정확 동률 및 정확 일치 항목 우선순위를 검토한다.
7. Processed의 FP32 epsilon·8배 모델, 허용 후보·마스킹·비유한값, 실제 Processor 순서를 검토한다.
8. 기존 모델 로딩·Production Processor·Candidate Trie 및 Raw/Processed 추출의 의미가 보존되는지 확인한다.
9. 0계수 때도 방향 계산·캐스트·Clone·`aten.add.Tensor`가 실행되는지 확인한다.
10. 덧셈 없이 카운터만 기록하는 변이 및 실제 결과 Tensor 위조를 검토한다.
11. B–C 실제 Layer Module·step·입력·mode·shape·dtype·원시 바이트 비교를 확인한다.
12. Production SAE TopK Encode와 새 Decoder 재구성, 모델 미주입과 토큰별 Feature 보존을 검토한다.
13. A–D의 과학 실패·안전 실패와 Hook 예외·복원 절차를 대조한다.
14. 정상 기대 횟수와 상한, 호출 전 차단, 시도·성공·차단을 확인한다.
15. 기존 Attempt6·퇴역 승인 거부 및 새 Launcher·Bootstrap·Job·Runtime Claim 위치·소비 순서를 검토한다.
16. 기존 연구 코드 의미 및 Config·승인·Claim·자료 SHA와 Journal 접두 보존을 확인한다.
17. 새 승인 PENDING 상태와 등록 파일 부재, Dry-run 경로 및 실제 실행 진입점 거부를 검토한다.
18. PENDING Commit에서 기준 확정, Source 콘텐츠 SHA·최종 승인 파일의 자기참조 회피와 업로드 ZIP 대조를 확인한다.
19. Guard 격리·복구 시험과 18개 변이의 독립 검출을 검토한다.
20. 원시 Tensor bytes, Artifact 크기·복원·SHA 검증, 정제본의 출처와 개인정보 검사를 확인한다.

## 증거

보존 후보는 로그의 집계와 시험·변이·Dry-run 결과만 발췌했다. 민감 경로·호스트·사용자·
내부 네트워크 식별자를 Git 후보에서 제외했다. 원본 로그, Guard와 검사 코드, 보호 파일
목록 및 두 격리 Dry-run 산출물은 개인 백업
`$HOME/ai/evidence_backup/mindscopex_growth019_baseline_cpu_20261209/`에 보존했다.
복사본 133개(5,679,467 B)의 크기·SHA-256이 원본과 일치했고 디렉터리 `0700`, 파일
`0600`을 확인했다. 개인 백업 `SHA256SUMS`의 SHA-256은
`7c9283f1dda1b16afbb28b2a198314957a5f6495bc4412df200eaac2399cdd71`이다.
CPU 테스트에서는 설치된 별도 Python 환경을 사용했다. 실제 GPU 모델·패키지 설치·
Runtime 동작은 이 결과의 검증 범위 밖이다.

표적 시험은 축소 CPU 모델, 실제 Torch Tensor와 생산 generation 도우미·SAE·Hook을 연결했다.
전체 회귀의 초기 1 Error는 기존 테스트가 Hook 함수를 AST로 추출해 모듈 import 없이
호출하는 경로에서 외부 `nullcontext` 등가성을 가정한 데서 발생했다. 공통 덧셈을 Hook 내부
함수로 옮겨 정상·0계수 경로가 같은 실제 덧셈을 사용하게 했으며 기존 Assertion을 보존했다.
후속 격리 결과를 최종 결과로 집계했다.

[시험 요약](cpu-results.tsv), [변이 검출 목록](mutation-results.tsv),
[Dry-run ZIP](dry-run.tsv), [보호 파일 대조](preservation.tsv),
[원본 및 정제 SHA](evidence-origins.tsv), [후보 체크섬](SHA256SUMS).
