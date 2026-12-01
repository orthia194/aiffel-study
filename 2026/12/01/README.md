# D71 개인 미니프로젝트: 경량화 파이프라인

합성 평가 결과(`work_d71/cases/`)를 바탕으로 원본 모델과 경량화 후보의 조건·품질을 비교하고, 기준을 통과하고 승인을 받은 후보만 현재 운영 참조(`current.json`)로 갱신하며, 실패 차단·중복 방지·복구(`rollback`)·CI 리허설까지 연결한 로컬 파이프라인 수행 기록입니다.

---

## 1. 이전 차시 코드에서 바꾼 부분

- **결과 비교 (`work_d71/result_checks.py` — `compare_results`)**
  - D66 Step 2의 `count_flips`와 D69 1절의 평가 판정을 일반화해, `conditions` 필수 키(`mode`, `question_hash`, `questions`, `levels`, `output_tokens`) 존재 여부와 `fp`를 제외한 모든 조건 일치를 검증합니다.
  - `correct`가 동일한 문항 ID를 가진 비어 있지 않은 `bool` 사전인지 확인한 뒤, 맞음→틀림 회귀 문항 목록(`flips`)과 정답 수를 반환하고 비교 불가 시 `None`으로 반환합니다.
- **게이트 정책 (`work_d71/release_policy.py` — `evaluate_gate`)**
  - D68 1.1절 게이트와 3.3절 실패 흐름을 파일 변경 없는 순수 함수로 재구성했습니다.
  - `finite_number()`를 사용해 빠진 측정값을 `0`으로 치환하지 않고 즉시 차단하며, `curve`의 모든 동시성 지점에서 요청 실패·`ttft_p99`·`chunk_gap_p99` SLO를 검사합니다.
- **승인·상태 관리·복구 (`work_d71/release_pipeline.py` — `release`, `rollback`)**
  - D66 Step 6의 MLflow 모델 별칭(`champion`/`previous`) 전환 로직을 파일 기반 참조(`current.json`, `previous.json`, `releases/<release_id>.json`)로 변경했습니다.
  - 게이트 결과를 `gate.json`에 먼저 기록하고 실패 시 즉시 반환하며, 미승인(`PermissionError`) 및 합성 자료의 `purpose='measured'` 시도(`ValueError`)를 차단하고, 동일 `release_id` 중복 실행 시 `changed=False`로 `previous.json` 덮어쓰기를 방지합니다.

---

## 2. 실행 결과와 해석 (`observations.json`, `rehearsal_evidence.json`)

### 2-1. 게이트 판정 결과 (`work_d71/observations.json`)

| 사례 | 예상 | 실제 판정 (`ok`) | 주요 출력 및 사유 | 해석 |
|---|---|---|---|---|
| `pass` / `next_pass` | 통과 | `true` | `flips: []`, `reasons: []` | 조건·정답·용량 비율(`0.4 ≤ 0.45`)·지연 시간 SLO를 모두 충족해 통과 |
| `same_total_flip` | 차단 | `false` | `flips: ["Q1"]`, `맞음→틀림 문항 수 초과: 1개 ['Q1'], 허용=0` | 총 정답 수는 6개로 같지만 `Q1` 회귀를 정확히 탐지해 차단 |
| `missing_weight` | 차단 | `false` | `후보 weights_gib 측정값 누락 또는 오류` | 누락값을 `0`으로 대체하지 않고 안전하게 차단 |
| `different_questions` | 차단 | `false` | `comparable: false`, `조건 불일치: question_hash` | 다른 문항 세트의 비교를 앞단에서 차단하고 정답 수를 `null` 처리 |
| `slow` | 차단 | `false` | `후보 curve[0] ttft_p99 초과: 3.0 > 2.0` | 정확도와 용량이 기준 내여도 응답 지연 SLO 초과 시 차단 |

### 2-2. 승격·실패 중단·복구 (`work_d71/rehearsal_evidence.json`)
- `1_after_pass`: `pass` 승인 후 `current.json`에 `classroom-candidate-v1`(`release_id`: `rehearsal-70fdb900ace2-185ffd90`) 저장.
- `2_after_next_pass`: `next_pass` 승격 시 기존 참조를 `previous.json`에 보관하고 `current.json`을 `classroom-candidate-v2`로 교체.
- `3_after_failed_attempt`: `slow` 후보 실행 시 게이트 실패로 중단되어 `current.json`이 `2_after_next_pass`와 완전히 동일하게 유지됨.
- `4_after_rollback`: `rollback()` 실행 후 `previous.json`은 유지된 채 `current.json`이 `1_after_pass`와 동일하게 복구됨.

---

## 3. 직접 추가한 경계 테스트 (`work_d71/test_my_boundary.py`)

- **테스트 내용**: 후보 모델의 `startup.weights_gib`를 `4.5`로 설정해 가중치 비율(`4.5 / 10.0 = 0.45`)이 규칙 상한(`max_weight_ratio = 0.45`)과 **정확히 같은 경계 사례**를 검증했습니다.
- **타당성 및 의미**: 공개 테스트(`test_contracts.py`)에는 가중치 누락(`missing_weight`)과 정상 비율(`0.40`)만 있고 상한 경계값 검증이 없습니다. 규칙은 **"0.45 이하(`<=`)"**를 허용하므로, 경계값 일치 시 `ok=True`로 통과함을 확인해 부등호 경계 오류(`>=` 오구현)를 예방합니다.
- **테스트 실행 결과 (`work_d71/ci_test.log`, `work_d71/test_status.json`)**: `test_contracts.py` 14개 + `test_my_boundary.py` 1개 총 **15개 테스트 전원 통과 (`15 passed`)**.

---

## 4. CI 리허설 및 온프레미스 배포 명세

- **CI 워크플로우 (`work_d71/.github/workflows/release.yml`, `work_d71/ci_rehearsal.json`)**
  - `Regression`: `python -m pytest -v test_contracts.py test_my_boundary.py` (`returncode: 0`, 15 passed)
  - `Evaluate saved artifacts`: `python release_cli.py --pair cases/pass/pair.json --rules rules.json --check-only` (`returncode: 0`, `{"ok": true, "reasons": []}`)
- **배포 명세 (`work_d71/onprem_deployment.json`)**
  - 고정 이미지 다이제스트(`@sha256`), 모델 저장소 읽기 전용(`:ro`) 마운트, 내부망 프록시 호출 제한, 런타임 시크릿 주입, `/ready`·해시 일치·초기 지연 확인, 복구 후 모델 일치·SLO 회복 확인 항목을 명세했습니다.

---

## 5. Step 6 관찰·분석 질문 답변

1. **실행 전 예상과 실제 결과 비교**
   - `different_questions` 사례는 `question_hash`가 달라 `result_checks.py`의 조건 일치 분기에서 `comparable: False`로 차단되고 정답 수·`flips`가 `None`이 될 것으로 예상했고, `observations.json`에서 실제 결과와 일치함을 확인했습니다.
   - 반면 `rules.json` 작성 단계에서는 `slo_ttft`, `slo_itl`을 밀리초(`2000`, `100`)로 착각하기 쉬웠으나, `lesson_data.py`의 `ttft_p99`(`1.6`, `1.2`, `slow`의 `3.0`)가 초(s) 단위임을 확인해 `2.0`, `0.1`로 설정함으로써 `release_policy.py`의 SLO 차단 분기가 정상 동작함을 확인했습니다.
2. **정답 수가 같은데 보류하는 이유 (`same_total_flip`)**
   - `observations.json`에서 원본과 후보 모두 정답 수는 `6`개로 동일(`base_correct == candidate_correct == 6`)하지만, `Q7`을 새로 맞힌 대신 기존에 맞히던 **`Q1`**이 `True → False`로 뒤집혔습니다(`flips: ["Q1"]`).
   - 총점만 보면 품질이 유지된 것처럼 보이나 실제로는 기존 동작 문항에서 회귀가 발생했기 때문에, `evaluate_gate()`가 `max_flips: 0` 기준으로 보류(`ok: false`)합니다.
3. **측정 누락을 `0`으로 채울 때의 위험 (`missing_weight`)**
   - `cases/missing_weight`처럼 `weights_gib`가 누락된 데이터를 `0`으로 치환하면 `0.0 / 10.0 = 0.0 <= 0.45`가 되어 용량 검증을 거짓 통과하게 됩니다.
   - 마찬가지로 `요청 실패`, `한자 섞인 답 비율`, `ttft_p99`, `chunk_gap_p99` 등의 누락값을 `0`으로 채우면 측정이 실패·누락된 불완전한 후보가 게이트를 통과해 운영 참조(`current.json`)로 승격되는 치명적 오판을 유발합니다.
4. **실패 전후 현재 참조와 복구된 참조의 관계 (`rehearsal_evidence.json`)**
   - 실패 후보(`slow`) 실행 전(`2_after_next_pass`)과 실행 후(`3_after_failed_attempt`)의 `current.json`은 **완전히 동일**하며, 실패 시 게이트 단계에서 중단되어 기존 참조와 `previous.json`을 건드리지 않습니다.
   - 이후 `rollback()`을 실행한 `4_after_rollback` 상태의 `current.json`은 `previous.json`이 가리키던 직전 안정 참조(`1_after_pass`)와 **동일하게 복원**되며, `previous.json` 파일 자체도 삭제되지 않고 유지됩니다.
5. **기준 완화의 이익·위험과 최종 선택 (`policy_comparison.json`)**
   - `cases/same_total_flip`에 대해 `RULES`(`max_flips: 0`)는 `ok: false`로 차단하고 `alternate`(`max_flips: 1`)는 `ok: true`로 통과했습니다. 이때 통과가 늘어난 것은 **모델 품질이 개선된 것이 아니라 판정 기준만 완화되었기 때문**입니다.
   - 기준을 완화하면 총점이 유지되는 후보를 빠르게 통과시켜 경량화 배포 속도를 높이는 이익이 있지만, **규정 안내 업무**에서는 기존에 정확히 답하던 문항(`Q1`) 하나라도 오답으로 바뀌면 잘못된 규정 안내로 인한 업무·법적 리스크가 큽니다. 따라서 **`RULES`(`max_flips: 0`) 유지**를 선택하며, 회귀 문항 원인을 해결한 후보만 승격하는 것이 타당합니다.
6. **이 과제만으로 확인했다고 말할 수 없는 범위 (미확인 범위)**
   - **실제 모델 품질**: `lesson_data.py`의 8문항 합성 데이터(`classroom-fixture`)만 사용했으므로 실제 LLM 추론 정확도와 규정 도메인 품질은 확인하지 못했습니다.
   - **GPU 성능**: CPU에서 사전 저장된 JSON 수치로 게이트 로직만 검증했고, 실제 GPU VRAM 점유율·동시성 부하 곡선(`curve`)·TTFT/ITL 실측 성능은 확인하지 못했습니다(`purpose='measured'`는 양쪽 `mode=='gpu'`가 아니면 차단됨).
   - **원격 CI**: `.github/workflows/release.yml` 작성 및 로컬 `subprocess.run` 리허설(`ci_rehearsal.json`)만 수행했으며, 실제 GitHub Actions 원격 러너에서의 실행은 검증하지 않았습니다.
   - **실제 서버 배포**: 로컬 파일(`current.json`, `previous.json`) 교체 리허설과 배포 명세(`onprem_deployment.json`) 작성만 수행했으므로, 실제 컨테이너 배포·볼륨 마운트·네트워크 라우팅·헬스체크·무중단 복구는 확인하지 못했습니다.

---

## 6. 확인 화면 (`screenshots/`)

> ⚠️ 실제 캡처한 파일명에 맞게 아래 이미지 경로를 맞춰 주세요.

- **결과 비교·게이트 판정 (`observations.json` 및 `policy_comparison.json`)**  
  ![결과 비교와 게이트 판정 화면](screenshots/01-gate.png)
  - `pass`, `same_total_flip`, `missing_weight`, `different_questions`, `slow` 사례의 `comparable`, `flips`, `gate.ok`, `reasons` 및 기준 변경 비교 결과를 확인했습니다.

- **상태 유지·복구 (`rehearsal_evidence.json`)**  
  ![실패 차단과 복구를 확인한 화면](screenshots/02-state.png)
  - `pass` 승격 → `next_pass` 교체 → 실패 후보(`slow`) 시도 시 `current.json` 불변 → `rollback()` 후 첫 참조 복구 결과를 확인했습니다.

- **테스트·CI 리허설 (`pytest` 및 `ci_rehearsal.json`)**  
  ![직접 추가한 테스트와 CI 리허설 결과 화면](screenshots/03-test-ci1.png)
  - 공개 테스트 14건과 `test_my_boundary` 1건 총 15건 통과 및 `Regression`·`Evaluate saved artifacts` 단계 종료 코드 `0`을 확인했습니다.
