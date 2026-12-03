# 🔐 LLM Security Audit & Model Supply Chain Study

> **“속지 않는 완벽한 모델을 만들려 하지 말고, 모델이나 부품이 속더라도 시스템에서 중요한 것은 아무것도 망가지지 않게 설계하라.”**

LLM 애플리케이션 및 모델 공급망(Supply Chain) 보안 위협을 이해하고, 실제 감사 파이프라인(`의존성 → 모델 역직렬화 → 시크릿 → API 보안 → 증적 및 재검증`)을 구현·검증한 학습 기록입니다.

---

## 1. 실습 감사 파이프라인 (Audit Workflow)

감사 대상(`audit_target/`)과 증적 리포트(`reports/`)를 분리하고, **범위 정의 → 탐지 → 조치 → 재검증(Recheck) → 보고서화** 흐름으로 구성했습니다.

| 단계 | 대상 (Asset) | 사용 도구 / 방식 | 주요 점검 내용 및 결과 |
| :--- | :--- | :--- | :--- |
| **0. 범위 설정** | `SCOPE` | JSON 명세 | 점검 자산, 점검 항목, **제외 범위(외부 시스템·실제 고객정보 등)** 사전 정의 |
| **1. 패키지 취약점** | `requirements.txt` | `pip-audit` | `requests==2.19.1` 내 알려진 취약점(5종, 중복 포함 10건) 탐지 및 증적 로그 저장 |
| **2. 모델 역직렬화** | `numeric.pkl`, `unsafe.pkl` | `picklescan` | 악성 `__reduce__` 페이로드(`unsafe.pkl`) 실행 없이 정적 탐지 후 로드 대상에서 격리 |
| **3. 시크릿 노출** | `config.py` | `detect-secrets` | 하드코딩 API 키 탐지 → `os.environ` 참조로 교체 → 재스캔 `0건` 검증 |
| **4. 로컬 API 보안** | `audit_api.py` (FastAPI) | `httpx` 회귀 검증 | `SECURE=0` (기본키 허용·`/docs` 200 노출) → `SECURE=1` (인증 강제 401·`/docs` 404 차단) 검증 |
| **5. 감사 보고서** | `audit_report.json` | 구조화된 리포트 | `finding`, `evidence`, `action`, `status`, `recheck`, `owner`, `priority` 관리 |

---

## 2. 핵심 보안 원리: 왜 위험한가?

### ① 직렬화(`pickle`) = 데이터가 아니라 "실행 프로그램"
* **원리**: 직렬화(Serialization)는 메모리의 객체를 바이트로 바꾸는 과정이고, 역직렬화(Deserialization)는 이를 복원하는 과정입니다.
* **위험한 이유**: 파이썬의 `pickle` 포맷(`.pkl`, `.pt`, `.pth`, `.bin` 등)은 단순 데이터 배열이 아니라 **스택 기반 가상머신(PVM) 명령어와 조립 설명서(`__reduce__`)**를 포함합니다.
* **공격 시점**: 악성 코드가 심어진 모델을 `pickle.load()`나 `torch.load()`로 **불러오는(여는) 순간**, 모델 가중치가 로드되기도 전에 원격 코드 실행(RCE)이 즉시 발생합니다. 심지어 파일 끝이 손상되어 있어도 앞부분의 악성 명령어가 먼저 실행될 수 있습니다.

### ② "내 허깅페이스 저장소엔 나만 올릴 수 있는데 왜 당할까?"
공격자는 내 저장소를 직접 해킹해 몰래 파일을 심기보다, **내가 외부 자산을 가져와 여는 순간**이나 **생태계의 연결 틈새**를 노립니다.
1. **미끼용 오픈소스 모델/어댑터 사용**: 가짜 파인튜닝 모델이나 LoRA 어댑터, `training_args.bin` 등 부속 파일에 악성 피클을 심어 배포
2. **네임스페이스 하이재킹(AI Jacking) & 사칭**: 원작자가 삭제한 계정/모델 경로를 공격자가 재선점하거나 유사 아이디(Typosquatting)로 위장
3. **토큰 유출 및 PR(`refs/pr/...`) 테스트**: 실수로 노출된 쓰기 권한 `HF_TOKEN` 탈취 또는 외부인이 보낸 Pull Request 브랜치를 로컬에서 검증·로드하다 감염
4. **연쇄 참조(`auto_map`)**: 정상처럼 보이는 모델의 `config.json`이 `--` 문법 등으로 제3의 악성 저장소 파이썬 코드를 끌어오도록 지정
5. **`trust_remote_code=True` 남용**: 가중치가 안전한 포맷이라도 이 옵션이 켜져 있으면 저장소 내 `modeling_*.py` 등 임의 파이썬 스크립트가 즉시 실행됨

---

## 3. 모델 역직렬화 방어 기술의 진화

| 구분 | 대표 도구 / 기술 | 작동 원리 | 장점 및 한계 |
| :--- | :--- | :--- | :--- |
| **사후 탐지 (Blacklist)** | `Picklescan`, `ModelScan` | 실행 없이 바이트코드에서 위험 함수 목록 탐지 | 빠르지만 압축 변조(`nullifAI`), 확장자 트릭, 미등록 표준 라이브러리 우회에 취약 |
| **안전 로더 / 디컴파일** | `Fickling`, PyTorch `weights_only=True` | 상징 실행(디컴파일) 또는 텐서 복원 최소 기능만 허용 | 보안성이 높으나 정상 커스텀 모델(~15%) 호환성 실패 및 구버전(PyTorch ≤ 2.5.1) 우회 취약점 주의 |
| **자동 허용 목록 (Allowlist)** | **PickleBall** (ACM CCS '25) | ML 라이브러리 소스코드를 정적 분석해 필수 함수만 허용 정책 생성·강제 | 악성 100% 차단·정상 ~79.8% 호환, 공격을 코드 재사용 수준으로 어렵게 만듦 (약 20% 오탐 한계 존재) |
| **구조적 예방 (권장)** | **SafeTensors** | 실행 설명서(함수 호출) 자체가 없는 순수 텐서 포맷 | 파일 로드 시 RCE 원천 차단. **단, 가중치 숫자 자체를 조작한 모델 오염(백도어)은 막지 못함** |

---

## 4. 항상 생각해야 할 원칙 & OWASP LLM Top 10 (2026)

### 🛡️ 5대 보안 설계 원칙
1. **LLM이 읽는 모든 것은 지시가 될 수 있다.** (프롬프트 인젝션)
2. **AI에게는 작업에 필요한 최소한의 권한만 부여한다.** (최소 권한 / 과도한 위임 방지)
3. **되돌릴 수 없는 행동(삭제·결제·발송 등)은 사람이 최종 승인한다.** (Human-in-the-loop)
4. **AI 출력은 신뢰할 수 없는 외부 입력처럼 검증·이스케이프한다.** (출력 검증 & 환각 방어)
5. **남이 만든 부품(모델·패키지)은 출처·무결성을 확인하고 격리 환경에서 다룬다.** (공급망 방어)

### 📋 OWASP LLM App Checklist (2026) 요약
| 순위 | 항목 | 핵심 위험 |
| :---: | :--- | :--- |
| **1** | 프롬프트 인젝션 (Prompt Injection) | 남이 몰래 숨겨둔 지시를 모델이 따름 |
| **2** | 민감정보 노출 (Sensitive Info Disclosure) | 학습·RAG·대화 내 기밀/개인정보를 출력 |
| **3** | 과도한 권한 (Excessive Agency) | 에이전트/도구 호출 시 필요 이상의 시스템 권한 보유 |
| **4** | 공급망 (Supply Chain) | 출처·무결성이 불명확한 모델, 패키지, 도구 사용 |
| **5** | 데이터·모델 오염 (Data & Model Poisoning) | 학습 데이터 또는 가중치 자체가 조작(백도어)됨 |
| **6** | 무제한 소비 (Unbounded Consumption) | 무한 루프·대량 요청으로 비용·자원 고갈(DoS/DoW) |
| **7** | 허위정보 (Misinformation) | 사실이 아닌 내용을 그럴듯하게 생성(환각) |
| **8** | 숨은 컨텍스트 노출 (Hidden Context Exposure) | 시스템 프롬프트·내부 규칙·도구 스키마가 외부로 노출 |
| **9** | 벡터·임베딩 약점 (Vector & Embedding Weaknesses) | RAG 검색 시 권한 분리 미흡 또는 문서 인젝션 |
| **10** | 부적절한 출력 처리 (Improper Output Handling) | LLM 출력을 검증 없이 SQL/HTML/셸에 그대로 전달 |

---

## 5. 어떻게 막을 수 있는가? (실무 방어 체크리스트)

### ✅ ① 모델 로딩 및 공급망 방어
* **포맷 정책**: 프로덕션 환경에서는 **`SafeTensors`** 전용 사용을 원칙으로 하며, 부속 파일(`training_args.bin`, `.joblib`, `.npz` 등) 내 숨은 피클도 함께 점검합니다.
* **안전한 로딩 코드**:
  ```python
  # 권장 환경변수: DISABLE_SAFETENSORS_CONVERSION=1 (미승인 PR 자동 변환 브랜치 조회 방지)
  from transformers import AutoModelForCausalLM

  model = AutoModelForCausalLM.from_pretrained(
      "internal-mirror/verified-llm",     # 사내 미러/검증 레지스트리 권장
      revision="a1b2c3d4e5f6...",         # main 대신 정확한 Commit Hash 고정
      use_safetensors=True,               # SafeTensors만 허용
      trust_remote_code=False,            # 원격 Python 코드 실행 차단
  )
  ```
* **PyTorch 버전 관리**: PyTorch **2.6 이상** 사용을 권장합니다 (`weights_only=True` 기본 적용 및 구버전 우회 취약점 패치).
* **격리 변환(Sandbox)**: 불가피하게 외부 피클 모델을 열어야 할 때는 API 키·DB·클라우드 권한이 없고 네트워크(Egress)가 차단된 **일회성 격리 컨테이너**에서 스캔·로드 후 `SafeTensors`로 변환해 반입합니다.

### ✅ ② 패키지 의존성 감사 (`pip-audit`) 주의점
* 검사 중 악성 `setup.py` 실행을 막기 위해 **`--disable-pip --no-deps`** 옵션을 사용하는 것은 매우 중요합니다.
* **단, 한계 보완 필수**: 단순 `requirements.txt`에 `--no-deps`만 쓰면 하위 패키지(전이 의존성) 취약점을 놓칩니다. 실무에서는 `uv lock`이나 `pip-compile --generate-hashes`로 **모든 하위 의존성과 해시를 고정한 Lockfile**을 생성한 뒤 `--disable-pip --no-deps`로 검사해야 안전성과 완전성을 모두 잡을 수 있습니다.
* 다수 취약점이 보고될 때는 **`fix_versions` 중 모든 취약점을 해결하는 최상위 호환 버전**을 기준으로 패치합니다.

### ✅ ③ 시크릿 관리 & API 시큐어 코딩
* **시크릿 유출 대응**: 코드에서 키를 제거해 수정하는 것만으로 끝나지 않습니다. **Git 커밋 히스토리에 키가 남기 때문에 탐지 즉시 해당 키를 폐기·재발급(Key Rotation)**해야 하며, `pre-commit` 훅으로 사전 유입을 차단합니다.
* **Fail-Safe 기본값**: 보안 모드(`SECURE`)는 기본값을 활성화(`'1'`) 상태로 설계해 실수로 환경변수가 누락되어도 개발 모드로 열리지 않게 합니다.
* **타이밍 공격 방지**: API 키 검증 시 `!=` 대신 상수 시간 비교 함수인 **`secrets.compare_digest(provided_key, expected_key)`**를 사용합니다.
* **불필요한 정보 노출 차단**: 운영 환경에서 `/docs`, `/redoc`, `/openapi.json`은 비활성화(`None`)하고, `/health` 응답에는 내부 설정 상태를 노출하지 않습니다.

### ✅ ④ 런타임 격리 (Defense-in-Depth)
* 추론/서빙 컨테이너는 **최소 권한 유저**로 실행하고 모델 디렉터리를 **읽기 전용(Read-Only)**으로 마운트합니다.
* 외부로의 무단 연결(리버스 셸, 키 탈취)을 막기 위해 컨테이너의 **아웃바운드 네트워크(Egress)를 차단**합니다.

---

## 6. 추가로 알면 좋은 심화 학습 키워드

* **모델 파일 외 숨은 공격면**: 토크나이저(`tokenizer_config.json`)의 Jinja2 기반 **`chat_template` 인젝션**, GGUF 메타데이터 파서 취약점도 함께 점검 대상이 됩니다.
* **AI 에이전트(MCP / Tool Calling) 보안**: 단순 챗봇을 넘어 파일 읽기·DB 조회·API 실행 권한을 가진 에이전트에서는 웹문서/이메일 속에 숨은 **간접 프롬프트 인젝션(Indirect Prompt Injection)**이 곧바로 권한 오용으로 이어지므로 도구별 권한 분리와 승인 절차가 핵심입니다.
* **정적 분석 심화 실습**: `fickling`으로 피클 바이트코드를 직접 파이썬 코드로 디컴파일해 보며 Opcode(`GLOBAL`, `REDUCE`, `BUILD` 등) 동작 방식을 익히면 우회 기법을 이해하는 데 큰 도움이 됩니다.
