# 경량화 파이프라인 수행 기록

- 이름: 황인성
- GitHub 저장소 주소: https://github.com/orthia194/aiffel-study/edit/main/2026/12/01
- 실행 환경: Docker (`python:3.12-slim` / Python 3.12.16, Linux CPU, VS Code 연결), `pytest 9.2.0`, `pyyaml>=6,<7`
- 구현·검사한 범위 / 미완성 범위:
  - 구현·검사 완료: `result_checks.py`(`compare_results`), `release_policy.py`(`evaluate_gate`), `release_pipeline.py`(`release`, `rollback`), `test_my_boundary.py`, `.github/workflows/release.yml` 작성 및 CPU 환경에서 합성 평가 자료 기반 게이트 판정·상태 전이·복구·pytest(15건 통과)·로컬 CI 리허설·온프레미스 배포 명세·기준 변경 비교 완료.
  - 미완성(미수행) 범위: 실제 경량화 모델 추론 품질 및 GPU 실측(`mode='gpu'`), 원격 GitHub Actions 러너 실행, 실제 온프레미스 서버 컨테이너 배포·트래픽 전환·복구.

## 실행 방법

실행 환경과 필요한 패키지는 위에 기록합니다. 저장소의 자료로 확인할 때는 다음과 같이 실행합니다.

```bash
cd work_d71
python -m pytest -q test_contracts.py test_my_boundary.py
python release_cli.py --pair cases/pass/pair.json --rules rules.json --check-only
```

## 1. 목표와 이전 코드의 변형

원본 모델과 경량화 후보의 평가 결과를 비교해 조건·품질·승인을 통과한 후보만 현재 운영 참조를 갱신하고, 실패·중복 차단 및 이전 참조 복구와 CI 리허설까지 연결한 경량화 출시 파이프라인을 완성한다.

| 작성한 함수 | 참고한 교안·Step·함수 | 가져온 동작과 이번에 바꾼 부분 |
| --- | --- | --- |
| `compare_results` | D66 Step 2 `count_flips`, D69 1절 평가 판정 | 맞음→틀림 문항 추적과 평가 판정 흐름을 가져와 `conditions` 필수 키(`mode`, `question_hash`, `questions`, `levels`, `output_tokens`)와 `fp` 제외 전 조건 일치 및 비어 있지 않은 `bool` 사전 검증을 추가했습니다. 비교 불가 시 정답 수와 `flips`를 `None`으로, 가능 시 `flips`를 회귀 문항 ID 리스트로 반환하도록 바꿨습니다. |
| `evaluate_gate` | D68 1.1절 `gate`, D68 3.3절 실패 흐름 | 정확도·지연·가중치·언어 기준 검증과 실패 차단 흐름을 가져와 `base`·`candidate`·`rules`를 받아 `{'ok', 'reasons'}`를 반환하는 순수 함수로 일반화했습니다. `finite_number()`로 누락값의 `0` 치환·음수·`NaN`을 차단하고 `curve` 전 지점의 실패/TTFT/ITL을 검사하며 파일은 변경하지 않도록 분리했습니다. |
| `release` / `rollback` | D66 Step 6 `rollback` | 모델 승격·이전 버전 복구 동작을 가져와 MLflow 별칭 대신 파일 참조(`current.json`, `previous.json`, `releases/<release_id>.json`) 기반으로 바꿨습니다. `gate.json` 기록 후 실패 즉시 중단, 미승인(`PermissionError`)·비GPU 실측 시도(`ValueError`) 차단, 동일 `release_id` 중복 실행 시 `previous.json` 유지(`changed=False`), `rollback` 시 `previous.json` 보존 조건을 구현했습니다. |

## 2. 실행 결과와 스크린샷

### 결과 비교와 게이트

- 실행 전 예상과 실제 결과: `pass`·`next_pass`는 통과(`ok: true`), `same_total_flip`·`missing_weight`·`different_questions`·`slow`는 차단(`ok: false`)될 것으로 예상했고 `observations.json`에서 모두 동일하게 나타났습니다. `rules.json` 작성 단계에서는 `slo_ttft`·`slo_itl`을 밀리초(`2000` 등)로 착각하기 쉬웠으나 `lesson_data.py`의 `ttft_p99`(`1.6`, `1.2`, `slow`의 `3.0`)가 초(s) 단위임을 확인해 `2.0`, `0.1`로 설정함으로써 `release_policy.py`의 SLO 초과 분기에서 `slow`가 정상 차단됨을 확인했습니다.
- 정답 총수는 같지만 판정이 달라진 문항과 이유: `same_total_flip` 사례는 원본·후보 모두 정답 총수가 `6`개(감소 `0`)로 같지만, `Q7`이 틀림→맞음으로 바뀐 대신 기존에 맞히던 `Q1`이 맞음→틀림(`True→False`)으로 뒤집혀 `flips: ["Q1"]`이 발생했습니다. 총점만 보면 품질이 유지된 것처럼 보여도 회귀가 발생했으므로 `max_flips: 0` 기준에 의해 차단(`맞음→틀림 문항 수 초과: 1개 ['Q1'], 허용=0`)됐습니다.
- 측정 누락을 0으로 처리하면 생길 잘못된 판단: `missing_weight` 사례는 후보의 `startup.weights_gib`이 누락되어 있습니다. 이를 `0`으로 대체하면 가중치 비율이 `0.0 / 10.0 = 0.0 <= 0.45`가 되어 용량 검증을 거짓 통과하고, `요청 실패`·`한자 섞인 답 비율`·`ttft_p99`·`chunk_gap_p99` 누락을 `0`으로 채워도 미측정·불완전 후보가 게이트를 통과해 운영 참조로 승격되는 오판을 하게 됩니다.
- 근거 파일: [work_d71/observations.json](work_d71/observations.json), [work_d71/rules.json](work_d71/rules.json)
- 스크린샷과 설명:
  ![결과 비교와 게이트 판정 화면](screenshots/01-gate.png)
  `observations.json` 실행 출력에서 `pass`, `same_total_flip`(`flips: ["Q1"]`), `missing_weight`, `different_questions`(`comparable: false`), `slow`(`ttft_p99` 초과) 사례별 판정과 사유를 확인했습니다.

### 실패 전후 상태와 복구

- 실패 전후 current가 유지됐는지: `rehearsal_evidence.json`에서 `next_pass` 승격 직후(`2_after_next_pass`)와 실패 후보 `slow` 실행 직후(`3_after_failed_attempt`)의 `current.json` 내용이 `classroom-candidate-v2`로 완전히 동일하게 유지됐습니다(`test_release_and_failure_preserves_current`에서도 바이트 동일성 통과).
- 복구 뒤 어떤 기록과 같아졌는지: `rollback()` 실행 후 `4_after_rollback`의 `current.json`은 직전 안정 버전인 첫 번째 승인 참조(`1_after_pass`, `classroom-candidate-v1`, `release_id: rehearsal-70fdb900ace2-185ffd90`)와 동일하게 복구됐습니다.
- 같은 후보를 다시 실행했을 때 previous가 유지됐는지: `test_contracts.py`의 `test_duplicate_and_rollback`에서 `next_pass`를 재실행했을 때 `changed=False`를 반환하고 `previous.json` 바이트가 실행 전과 동일하게 유지됨을 확인했습니다.
- 근거 파일: [work_d71/rehearsal_evidence.json](work_d71/rehearsal_evidence.json), [work_d71/ci_test.log](work_d71/ci_test.log)
- 스크린샷과 설명:
  ![실패 전후 상태 유지와 복구 화면](screenshots/02-state.png)
  `rehearsal_evidence.json`의 4단계 스냅샷(`1_after_pass` → `2_after_next_pass` → `3_after_failed_attempt` → `4_after_rollback`)으로 실패 시 현재 참조가 불변이며 복구 시 첫 참조로 되돌아감을 확인했습니다.

### 테스트와 CI 리허설

- 직접 추가한 경계 입력·기대 판정·실제 결과: `test_my_boundary.py`에서 후보의 `startup.weights_gib`를 `4.5`로 변경해 가중치 비율(`4.5 / 10.0 = 0.45`)이 `max_weight_ratio`(`0.45`)와 정확히 같은 경계 입력을 만들었습니다. 기준이 "0.45 이하(`<=`)"이므로 `ok=True`, `reasons=[]`를 기대했고 실제 `pytest` 실행에서 통과(`PASSED`)했습니다.
- 이 테스트가 찾으려는 오류: 공개 테스트(`test_contracts.py`)에 없는 상한 경계 일치 사례를 점검해, `ratio > max_weight_ratio` 대신 `>=`로 잘못 작성해 기준에 딱 맞는 정상 경계 후보까지 차단하는 부등호 경계 오류를 탐지합니다.
- 로컬과 CI에 연결한 명령:
  - 로컬 pytest(`test_status.json`): `["/usr/local/bin/python", "-m", "pytest", "-v", "test_contracts.py", "test_my_boundary.py"]` (`15 passed in 0.40s`, `returncode: 0`)
  - CI 리허설(`.github/workflows/release.yml`, `ci_rehearsal.json`):
    - `Regression`: `python -m pytest -v test_contracts.py test_my_boundary.py` (`returncode: 0`, `15 passed in 1.33s`)
    - `Evaluate saved artifacts`: `python release_cli.py --pair cases/pass/pair.json --rules rules.json --check-only` (`returncode: 0`, `{"ok": true, "reasons": []}`)
- 근거 파일: [work_d71/test_my_boundary.py](work_d71/test_my_boundary.py), [work_d71/test_status.json](work_d71/test_status.json), [work_d71/ci_test.log](work_d71/ci_test.log), [work_d71/ci_rehearsal.json](work_d71/ci_rehearsal.json), [work_d71/.github/workflows/release.yml](work_d71/.github/workflows/release.yml)
- 스크린샷과 설명:
  ![테스트와 CI 리허설 결과 화면](screenshots/03-test-ci.png)
  공개 테스트 14건과 `test_my_boundary` 1건 총 15건 통과 및 CI 리허설(`Regression`, `Evaluate saved artifacts`) 두 단계 모두 종료 코드 `0`으로 통과한 화면을 확인했습니다.

## 3. 기준 변경과 나의 판단

- 같은 자료에 적용한 원래 기준과 완화한 기준: `cases/same_total_flip` 자료에 원래 기준 `RULES`(`max_flips: 0`)와 사본 `alternate`(`max_flips: 1`)를 동일하게 적용했습니다.
- 판정이 달라진 이유: `original`에서는 `Q1` 맞음→틀림 1건이 허용치 `0`을 초과해 `ok: false`로 차단된 반면, `alternate`에서는 `1 <= 1`이 되어 `ok: true`로 통과했습니다. 통과 판정이 늘어난 것은 **모델 품질이 향상되어서가 아니라 판정 기준(`max_flips`)만 완화됐기 때문**입니다.
- 내가 선택할 기준과 업무상 이유: **원래 기준(`RULES`, `max_flips: 0`) 유지**를 선택합니다. 규정 안내 업무에서는 다른 문항(`Q7`)을 더 맞히더라도 기존에 정확히 답하던 규정 문항(`Q1`)이 틀리면 오안내로 인한 법적·운영적 위험이 큽니다. 따라서 기준을 완화해 회귀 후보를 통과시키기보다 `Q1` 회귀 원인을 먼저 수정해 `max_flips: 0`을 통과시키는 것이 안전합니다.
- 근거 파일: [work_d71/policy_comparison.json](work_d71/policy_comparison.json)

## 4. 배포 준비와 한계

- 모델 경로·권한·준비 상태에서 확인할 조건: 검증된 이미지는 `latest` 대신 고정 태그·SHA-256 다이제스트로 확인하고, 모델 저장소는 서빙 컨테이너 `/models`에 읽기 전용(`:ro`) 및 비루트 계정 읽기 권한만 부여해 `current.json` 참조 모델만 로드합니다. 호출 경로는 사내 API 게이트웨이/내부망으로 제한하고 시크릿은 런타임 시크릿 저장소·마운트(`/run/secrets/`)로 주입하며, 요청 전환 전 `/ready` 200 응답·로드된 모델의 `release_id`/`candidate_sha256` 일치·스모크 추론 및 초기 TTFT·ITL 지연을 확인합니다.
- 참조 복구 후 실제 서비스에서 추가로 확인해야 할 일: `rollback()`으로 `current.json`을 `previous.json`으로 복구한 뒤 서빙 프로세스를 재로드/재기동하고, 실제 응답 모델이 복구된 `release_id`와 일치하는지, `/ready` 정상 응답·요청 실패 `0`건·TTFT/ITL SLO 회복 여부를 확인해야 합니다.
- 합성 입력·로컬 CI·파일 참조 리허설만으로 확인하지 못한 범위: ① **실제 모델 품질**(8문항 `classroom-fixture` 합성 자료만 사용), ② **GPU 성능**(CPU에서 사전 저장 JSON으로 로직만 검증해 실제 VRAM 점유와 GPU 부하 곡선 미확인), ③ **원격 CI**(로컬 `subprocess.run` 리허설만 수행해 실제 GitHub Actions 러너 환경 미검증), ④ **실제 서버 배포**(로컬 JSON 파일 참조 교체와 배포 명세 작성만 수행해 실제 컨테이너·네트워크·트래픽 전환 미수행).
- 미완성 부분이나 오류, 원인으로 추정한 내용과 다음 확인: 로컬 파이프라인·테스트·리허설 범위에서는 실패·미완성 항목이 없습니다(`15 passed`, CI 리허설 `returncode: 0`). 단, `purpose='measured'` 경로는 양쪽 `conditions.mode == 'gpu'` 조건으로 인해 합성 자료에서는 의도적으로 `ValueError`로 차단되므로, 추후 실제 GPU 환경에서 실측 평가(`mode='gpu'`)를 수행하고 원격 self-hosted 러너 및 스테이징 서버에서 실서빙·복구를 검증할 예정입니다.
- 근거 파일: [work_d71/onprem_deployment.json](work_d71/onprem_deployment.json)

## 제출 전 확인

- [x]  저장한 노트북, 작성 코드와 위 근거 파일을 저장소에 올렸습니다.
- [x]  스크린샷 경로가 맞고 GitHub의 README에서 실제로 표시됩니다.
- [x]  서로 토의한 내용도 제 실행과 근거로 설명했습니다.
- [x]  합성 입력을 실측 결과로 표시하지 않았고 미완성·미수행을 구분했습니다.
- [x]  평가자가 저장소에 접근할 수 있는지 확인하고 저장소 URL을 제출합니다.
