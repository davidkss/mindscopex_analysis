# Colab 배치 실험 실행기

이 디렉터리에는 탐색용 노트북과 함께 사용하는 배치 실험 실행 파일이 있다.
노트북은 결과를 살펴보고 설명하는 데 유용하다. 이곳의 실행 파일은 노트북과 동일한
`mindscopex_analysis` 핵심 함수를 재현 가능한 Colab 작업으로 실행한다.
저장소 전체의 모듈 경계는 [../docs/architecture.md](../docs/architecture.md)에 정리되어 있다.

## 디렉터리 구성

- `configs/`에는 실험 조건별로 TOML 파일이 하나씩 있다.
- `suites/`에는 실행 순서대로 묶은 설정 파일 목록이 있다.
- `jobs/`에는 실제 실험을 실행하는 Python 진입점이 있다.
  - `crt_text_responses.py`는 CRT 응답의 행동 Baseline을 측정한다(노트북 00).
  - `research_experiments.py`는 **통제 연구**를 실행한다. 학습·평가 데이터 분할,
    무작위 방향 귀무 모형, 매칭된 대조군을 이용한 특이성 평가, 자유 생성 정답률 측정을
    포함한다. 자세한 내용은 [../docs/study_design.md](../docs/study_design.md)를 참조한다.
- `runners/`에는 로컬 Colab 실행기, 원격 부트스트랩 스크립트 생성기, 산출물 처리 도구가 있다.
- `run_colab.sh`는 WSL에서 실행기를 쉽게 호출할 수 있게 하는 래퍼다.

## 통제 연구

학습용 데이터에서 Lure Feature를 탐색하고, 별도로 떼어 둔 평가 문항에서
Teacher-forced Margin과 자유 생성 정답률을 *모두* 사용해 해당 Feature를 검증한다.
연구 설계의 출발점이 된 노트북은 [../docs/notebook_paper_audit.md](../docs/notebook_paper_audit.md)에서 검토한다.

```bash
# whole study (long; raise the timeout)
./experiments/run_colab.sh experiments/suites/study.toml -s mindscopex --gpu A100 --exec-timeout 9000

# all model sizes; switches from A100 to H100 before 27B
./experiments/run_colab.sh experiments/suites/study_all.toml -s mindscopex-all --exec-timeout 18000

# one stage at a time
./experiments/run_colab.sh experiments/configs/study_discover_2b.toml -s mindscopex
./experiments/run_colab.sh experiments/configs/study_behavioral_2b.toml -s mindscopex
```

`study_all.toml`처럼 여러 종류의 가속기를 사용하는 실험 묶음에서는 `--gpu`를
지정하지 않는다. 명령줄에서 지정한 가속기가 모든 설정에 적용되기 때문이다.
실행기는 현재 세션의 하드웨어를 확인하고, 다음 설정에 다른 가속기가 필요하면
런타임을 교체한다. 일시적인 할당 실패는 재시도하며, 재시도 동작은
`--allocation-attempts`와 `--allocation-retry-delay`로 조정할 수 있다.

실험 설계, 데이터셋, 결과 해석은 [../docs/study_design.md](../docs/study_design.md)에 정리되어 있다.

## 첫 스모크 테스트

WSL에서 아래 명령을 실행한다.

```bash
cd ~/dev/colab
./experiments/run_colab.sh experiments/suites/smoke.toml --session mindscopex-smoke
```

실행기는 `results/runs/` 아래에 로컬 실행 디렉터리를 만들고 현재 작업 공간을
아카이브로 묶어 Colab에 업로드한다. 설정에 지정된 작업을 실행한 뒤 원격 산출물 ZIP을
다운로드하고 Colab 실행 로그를 내보낸다. `--keep`을 지정하지 않으면 VM을 종료한다.

Colab에 연결하지 않고 패키징을 확인하려면 `--dry-run`을 사용한다.

```bash
./experiments/run_colab.sh experiments/suites/smoke.toml --dry-run
```

## 소스 전달 방식

기본 설정은 아카이브 방식이다.

```toml
[remote]
source = "archive"
```

이 방식은 커밋하지 않은 실험 변경 사항을 포함해 현재 로컬 작업 공간을 업로드한다.
`.git`, `.venv`, `outputs/`, `results/`와 캐시 디렉터리는 제외한다.
실행에 필요한 변경 사항을 모두 원격 저장소에 푸시했다면, 아래 설정으로 전환해 실행을 재현할 수 있다.

```toml
[remote]
source = "git"
repo_url = "https://github.com/JeonDongJun/mindscopex_analysis"
repo_ref = "main"
```

## 산출물

CRT 텍스트 응답 실험은 실행할 때마다 다음 파일을 기록한다.

- `responses.json`에 생성 응답 전문과 메타데이터를 기록한다.
- `summary.md`에 검토용 보고서를 작성한다.
- `summary.json`과 `family_summary.json`에 집계표를 기록한다.
- `figures/*.png`에 빠르게 검토할 수 있는 그래프를 저장한다.
- `manifest.json`에 설정, 실행 환경, GPU, Seed, Git 메타데이터를 기록한다.

`research_experiments`는 실행할 때마다 다음 산출물을 기록한다.

- `<figure>.csv`는 실험 유형별로 논문에 사용할 수 있는 CSV다(`phenomenon.csv`,
  `discover_localization.csv`, `causal_heldout.csv`, `behavioral.csv`,
  `control_specificity.csv`). 각 CSV에는 대응하는 `<figure>.png` 미리보기가 있다.
  필요한 파일은 `paper/data/`로 복사한다.
- `study_feature.json`에 탐색으로 찾았거나 미리 고정한 Lure Feature의 Layer와 ID를 기록한다.
- 실험 유형별 `summary.json`과 원본 행 데이터를 저장한다. `manifest.json`에는 설정,
  실험 유형, 데이터 분할, 실행 환경, GPU, Git 정보를 기록한다.

로컬 실행기는 `launcher_manifest.json`, `colab_log.md`, `colab_log.jsonl`도
해당 `results/runs/<timestamp>_<run>/` 디렉터리에 기록한다.
