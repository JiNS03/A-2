# 국내 여행지 추천 프로그램

여행 날짜를 입력하면 **Gemini API**가 국내 여행지 1~2곳을 추천하고, **Kakao Local API**로
추천 지역별 맛집을 검색한 뒤, 두 결과를 조합해 여행 리포트(Markdown)를 자동으로 생성하는
CLI 프로그램입니다.

> 이 문서는 AI 사전평가(17개 항목, 65% 통과) 결과를 반영해 개정되었습니다. 각 섹션에
> 어떤 평가 항목을 보완했는지 표시해 두었습니다.

## 1. 개요

전체 흐름은 다음과 같습니다.

1. Gemini API에 여행 날짜를 전달해 추천 도시(1~2곳) / 날씨 요약 / 행사·축제 / 추천 이유를
   JSON으로 받는다. (응답 스키마의 키/타입을 검증한다.)
2. 추천된 도시별로 순회하며 지도 API 어댑터(기본: Kakao Local)로 맛집을 검색하고 결과를
   합친다.
3. Gemini API에 위 두 결과를 다시 전달해 최종 여행 리포트를 Markdown으로 생성한다.
4. `results/` 폴더에 원본 데이터(JSON)와 리포트(Markdown)를 원자적으로 저장한다.

어느 단계에서 오류(인증 실패, 네트워크 오류, 검색 결과 0건, JSON 파싱/타입 검증 실패 등)가
발생해도 프로그램은 중단되지 않고, `{step, type, message, timestamp, context}` 형태로
오류를 표준화해 기록하며 다음 단계로 계속 진행합니다.

## 2. 프로젝트 구조 <sub>(평가 #6 보완: 모듈 단위 분리)</sub>

```
.
├── main.py                     # CLI 진입점, 전체 파이프라인 오케스트레이션
├── src/
│   ├── llm_client.py            # Gemini 호출 + 1차 추천 스키마/타입 검증 + 재시도(backoff)
│   ├── report.py                 # 최종 리포트(Markdown) 생성 + 실패 시 로컬 fallback 템플릿
│   ├── utils.py                   # 날짜 검증, 에러 표준화, 도시명 정규화, 원자적 파일 쓰기, 캐시 TTL
│   └── map_providers/              # 지도/장소 검색 API 어댑터 레이어
│       ├── __init__.py              # 공급자 팩토리 (설정값만으로 구현체 교체)
│       ├── base.py                  # PlaceProvider 추상 인터페이스
│       └── kakao.py                 # Kakao Local 구현체
├── scripts/
│   └── check_secrets.py           # 제출 전 API 키 노출 여부 점검 스크립트
├── results/                      # 실행 결과 저장 폴더 (git 제외)
├── .env.example                   # 환경변수 템플릿 (실제 키 값 없음)
├── .gitignore                      # .env 등 민감 파일 제외
└── README.md
```

역할별로 모듈을 분리해 LLM 연동(`llm_client.py`), 리포트 생성(`report.py`), 지도 API 연동
(`map_providers/`), 공용 유틸(`utils.py`)이 서로 독립적으로 테스트/교체될 수 있도록 했습니다.

## 3. 지도 API 교체 가능한 설계 (어댑터 패턴) <sub>(평가 #8 보완)</sub>

`src/map_providers/base.py`에 정의된 `PlaceProvider` 추상 클래스가 공통 인터페이스입니다.

```python
class PlaceProvider(ABC):
    @abstractmethod
    def search(self, city: str, errors: list, size: int = 5) -> list[dict]:
        ...
```

`src/map_providers/kakao.py`의 `KakaoLocalProvider`가 이를 구현하고, `main.py`는
`get_place_provider()` 팩토리 함수가 반환하는 객체만 알고 있으면 됩니다.

```python
# src/map_providers/__init__.py
_PROVIDERS = {
    "kakao": lambda: KakaoLocalProvider(api_key=os.getenv("KAKAO_REST_API_KEY", "")),
    # "naver": lambda: NaverLocalProvider(...),  # 새 공급자는 이렇게 등록만 하면 됨
}

def get_place_provider() -> PlaceProvider:
    name = os.getenv("PLACE_PROVIDER", "kakao").strip().lower()
    return _PROVIDERS[name]()
```

Naver Local Search 등 다른 공급자로 교체하려면:
1. `PlaceProvider`를 상속한 새 클래스를 `src/map_providers/`에 추가하고 `search()`를 구현
2. `_PROVIDERS` 딕셔너리에 등록
3. `.env`에 `PLACE_PROVIDER="naver"`만 설정

`main.py`나 `report.py` 등 다른 코드는 전혀 수정할 필요가 없습니다.

## 4. 설치

Python 3.10 이상이 필요합니다.

```bash
pip install google-genai python-dotenv requests
```

## 5. API 키 설정 방법

이 프로그램은 **Gemini API 키**와 **Kakao REST API 키**, 두 가지가 필요합니다.

### 5.1 키 발급

- **Gemini API 키**: [Google AI Studio](https://aistudio.google.com/apikey)에서 발급 (무료 티어 제공)
- **Kakao REST API 키**: [Kakao Developers](https://developers.kakao.com) 로그인 →
  [내 애플리케이션] → 애플리케이션 추가 → [앱 설정 > 요약 정보]에서 **REST API 키** 확인
  (카카오 로그인 기능은 필요 없으며, REST API 키 값만 있으면 됩니다.)

### 5.2 .env 파일 생성

프로젝트 루트에 `.env` 파일을 만들고 아래처럼 작성합니다. (`.env.example`을 복사해서
값만 채워도 됩니다.)

```
GEMINI_API_KEY="발급받은_제미나이_키"
KAKAO_REST_API_KEY="발급받은_카카오_키"
```

환경변수로 직접 설정할 수도 있습니다.

```bash
# macOS/Linux (현재 터미널 세션에만 적용)
export GEMINI_API_KEY="발급받은_제미나이_키"
export KAKAO_REST_API_KEY="발급받은_카카오_키"
```

```powershell
# Windows PowerShell (현재 세션에만 적용)
$env:GEMINI_API_KEY="발급받은_제미나이_키"
$env:KAKAO_REST_API_KEY="발급받은_카카오_키"
```

### 5.3 API 키 유출 방지 (필수 확인) <sub>(평가 #5 보완)</sub>

> ⚠️ **`.env` 파일은 절대 git에 커밋하거나 다른 사람과 공유하거나 제출물에 포함하지
> 마세요.** 실제 키가 담긴 `.env`가 그대로 제출되면 키가 유출된 것으로 간주됩니다.

- `.gitignore`에 `.env`가 이미 등록되어 있어 일반적인 git 작업에서는 자동으로 제외됩니다.
- 제출 전에는 아래 점검 스크립트를 실행해 실제 키가 하드코딩되어 남아있지 않은지 확인하세요.

  ```bash
  python scripts/check_secrets.py
  ```

  이 스크립트는 (1) `.env` 파일이 프로젝트에 존재하는지, (2) 코드/문서에 Google API 키
  형식(`AIzaSy...`)이나 32자 이상의 16진수 문자열 같은 비밀키 패턴이 하드코딩되어 있는지
  검사하고, 발견 시 종료 코드 1과 함께 파일 경로를 보고합니다.

- 만약 키가 실수로 노출(git에 커밋, 캡처 화면 공유, 채팅 붙여넣기 등)되었다면:
  1. 즉시 해당 서비스(Google AI Studio / Kakao Developers)에서 **기존 키를 폐기**한다.
  2. 새 키를 재발급받아 `.env`에만 반영한다 (코드에는 절대 반영하지 않는다).
  3. git 히스토리에 키가 커밋된 적이 있다면 히스토리에서도 제거(`git filter-repo` 등)를
     고려한다.
  4. 정기적으로(예: 학기/프로젝트 종료 시) 사용하지 않는 키는 폐기하는 것을 권장한다
     (키 회전).

## 6. 실행 방법

```bash
python main.py -date "2026-03-15"
```

| 옵션 | 필수 | 설명 |
|---|---|---|
| `-date "YYYY-MM-DD"` | 예 | 여행 날짜. 형식이 잘못되면 예시(`2026-03-15`)와 함께 안내 후 종료 |
| `--refresh` | 아니오 | 캐시된 결과가 있어도 무시하고 API를 다시 호출 |
| `--cache-ttl <시간>` | 아니오 | 캐시 유효 시간(시간 단위). 기본값 `0`은 만료 없이 항상 캐시 사용 |

API 키가 설정되어 있지 않으면 즉시 종료하고 설정 방법을 안내합니다.

실행 예시:

```
[1/3] 1차 추천 생성 중(LLM)...
  - recommended_cities: ['제주']
[2/3] 맛집 검색 중(지도/장소 API)...
  - [제주] 맛집 검색 중...
    -> 5곳 검색 완료
[3/3] 최종 리포트 생성 중(LLM)...

완료! 결과 파일을 확인하세요:
  - 원본 JSON 데이터: results/2026-03-15_raw.json
  - 최종 Markdown 리포트: results/2026-03-15_travel_plan.md
```

### 캐싱 <sub>(보너스 과제, 평가 #16 보완: TTL/강제 갱신)</sub>

같은 `-date` 값으로 다시 실행하면 `results/{date}_raw.json`이 이미 존재하는 경우
1·2단계(Gemini 추천, 지도 API 검색)를 건너뛰고 저장된 데이터로 3단계(리포트 생성)만
재수행합니다.

- **강제 갱신**: `--refresh` 옵션을 주면 캐시 존재 여부와 무관하게 항상 API를 새로 호출합니다.
  ```bash
  python main.py -date "2026-03-15" --refresh
  ```
- **캐시 유효 기간(TTL)**: `--cache-ttl <시간>`으로 캐시 만료 시간을 지정할 수 있습니다.
  예를 들어 `--cache-ttl 24`는 24시간이 지난 캐시를 만료된 것으로 보고 API를 다시
  호출합니다. 기본값(`0`)은 만료 없이 항상 캐시를 사용합니다.
  ```bash
  python main.py -date "2026-03-15" --cache-ttl 24
  ```

### 복수 지역 추천 <sub>(보너스 과제)</sub>

1차 추천은 `recommended_cities` 배열로 1~2개 도시를 추천하며, 각 도시마다 맛집 검색을
반복 수행해 결과를 합칩니다. 각 맛집 항목에는 `city` 필드가 포함되어 있어 리포트에서도
지역별로 구분되어 정리됩니다.

## 7. 결과물 확인 방법

실행이 끝나면 `results/` 폴더에 아래 두 파일이 생성됩니다.

| 파일명 | 내용 |
|---|---|
| `results/{date}_raw.json` | 1차 추천 결과, 맛집 검색 결과, 오류 목록(`errors`)을 담은 원본 데이터 |
| `results/{date}_travel_plan.md` | 사람이 읽기 좋은 형태의 최종 여행 리포트 |

`{date}_raw.json` 구조 예시:

```json
{
  "date": "2026-03-15",
  "recommendation": {
    "recommended_cities": ["제주"],
    "weather": "3월 중순 평균 15°C 내외, 바람이 있으나 비교적 온화함",
    "events": ["유채꽃 관련 지역 행사"],
    "reason": "..."
  },
  "restaurants": [
    {
      "city": "제주",
      "name": "...",
      "address": "...",
      "category": "...",
      "url": "...",
      "x": 126.5,
      "y": 33.4
    }
  ],
  "errors": []
}
```

### errors 항목 스키마 <sub>(평가 #9 보완: timestamp/context 표준화)</sub>

```json
{
  "step": "place_search",
  "type": "AUTH_ERROR",
  "message": "인증 실패 (HTTP 403). REST API 키, 카카오맵 API 활성화 설정을 확인하세요.",
  "timestamp": "2026-08-20T02:00:00+00:00",
  "context": {
    "provider": "kakao_local",
    "query": "제주 맛집",
    "status_code": 403,
    "response_body": "..."
  }
}
```

- `step`: 오류가 발생한 단계 (`llm_recommendation`, `place_search`, `report_generation`)
- `type`: 오류 종류 (`JSON_PARSE_ERROR`, `AUTH_ERROR`, `NETWORK_ERROR`, `HTTP_ERROR`, `EMPTY_RESULT`, `LLM_REPORT_ERROR`)
- `message`: 사람이 읽을 수 있는 상세 메시지
- `timestamp`: 오류 발생 시각 (UTC, ISO 8601)
- `context`: 디버깅에 필요한 추가 메타데이터 (요청 쿼리, HTTP 상태 코드, 응답 본문 일부 등)

`{date}_travel_plan.md`에는 추천 지역/이유, 날씨 요약, 행사·축제, 지역별 맛집 추천
(검색 결과가 없으면 "데이터 없음"과 함께 **원인 요약**을 표기, 평가 #15 보완), 1일 일정
(오전/점심/오후/저녁), 시스템 실행 로그/오류 요약 섹션이 포함됩니다.

## 8. 설계 근거 <sub>(평가 #10, #11 보완)</sub>

### 8.1 왜 GET을 사용했는가

이 프로그램이 호출하는 두 외부 API(Gemini 추천/리포트 생성, Kakao Local 맛집 검색) 중
**Kakao Local API는 GET**을 사용합니다. GET을 선택한 이유는:

- 맛집 검색은 서버에 새로운 리소스를 생성하거나 상태를 변경하지 않는 **순수 조회(read-only)**
  작업이기 때문입니다 (REST 의미상 GET은 조회, POST는 생성/제출에 사용).
- 검색 조건(`query`, `category_group_code`, `size`)이 URL 쿼리 파라미터로 전달 가능한
  단순한 키-값 형태이기 때문입니다. Kakao Local API 자체도 GET 방식으로 스펙이 정의되어
  있습니다.
- GET 요청은 캐시하기 쉽고, 실패 시 부작용 없이 재시도할 수 있다는 장점이 있습니다
  (POST로 리소스를 생성하는 요청은 재시도 시 중복 생성 위험이 있지만, 조회는 그렇지 않음).

Gemini API 호출(`client.models.generate_content`)은 SDK 내부적으로 POST 요청을 사용합니다
(요청 본문에 프롬프트/설정을 JSON으로 담아 전송해야 하므로 GET의 URL 쿼리로는 표현하기
어려운 대용량 페이로드이기 때문입니다). 이 부분은 SDK가 감싸고 있어 코드에서 직접 HTTP
메서드를 지정하지는 않습니다.

### 8.2 왜 LLM에 JSON 응답을 강제하는가

`llm_client.py`에서 Gemini 호출 시 `response_mime_type="application/json"`을 설정해
순수 JSON만 반환하도록 강제합니다. 이렇게 하는 이유:

- **후처리 안정성**: LLM이 자연어 설명이나 마크다운 코드펜스를 함께 반환하면 `json.loads()`
  파싱이 실패할 확률이 높아집니다. JSON 모드를 강제하면 파싱 실패 확률이 크게 줄어듭니다.
- **다음 단계와의 연결**: 1차 추천의 `recommended_cities`를 그대로 Kakao Local API의
  검색어로 사용해야 하므로, 이 값이 항상 예측 가능한 구조(문자열 배열)로 나와야 프로그램이
  안정적으로 동작합니다. 구조화되지 않은 자연어 출력이라면 도시명을 다시 추출하는
  별도의 파싱 로직이 필요해져 오류 지점이 하나 더 늘어납니다.
- **검증 가능성**: JSON 형태로 받으면 `validate_recommendation_schema()`처럼 필수 키/타입을
  코드로 검증할 수 있어, 잘못된 응답을 조기에 감지하고 재시도하거나 fallback으로 전환할 수
  있습니다.

이러한 이유로 1차 추천(구조화된 데이터가 필요한 단계)에는 JSON 모드를, 최종 리포트
생성(사람이 읽는 문서가 필요한 단계)에는 자연어(Markdown) 모드를 각각 다르게 사용했습니다.

## 9. 에러 처리 정책

| 상황 | 처리 방식 |
|---|---|
| API 키 미설정 | 즉시 종료 + 설정 방법 안내 |
| Gemini 응답 JSON 파싱 실패 / 필수 키 누락 / **타입 불일치** | 프롬프트를 보완해 1회 재시도(1.5초 지연 후) → 그래도 실패하면 기본값(`제주`)으로 진행 |
| Kakao API 인증 오류(401/403) | 해당 도시의 맛집을 "데이터 없음"으로 처리하고 원인과 함께 리포트에 표기, 다음 단계로 계속 진행 |
| Kakao API 네트워크 오류 | 위와 동일하게 처리 |
| Kakao 검색 결과 0건 | 도시명을 정규화(예: "제주도"→"제주")해 1회 더 시도 → 그래도 0건이면 정상 진행, `EMPTY_RESULT`로 기록 |
| 리포트 생성(LLM) 실패 | 로컬에서 조립한 기본 템플릿 리포트로 대체 |

### 401/403 디버깅 체크리스트 <sub>(평가 #12 보완)</sub>

Kakao Local API에서 401/403이 발생하면 아래 순서로 점검하세요.

1. **키 종류**: `.env`의 `KAKAO_REST_API_KEY`가 카카오 디벨로퍼스의 **REST API 키**인지
   확인 (JavaScript 키, Admin 키, 네이티브 앱 키는 동작하지 않습니다).
2. **헤더 형식**: `Authorization: KakaoAK {키}` 형식에서 `KakaoAK`와 키 사이 공백 1칸이
   정확히 있는지, 키 값 앞뒤에 불필요한 공백/줄바꿈이 섞이지 않았는지 확인.
3. **API 활성화 여부**: 카카오 디벨로퍼스 [제품 설정] > [카카오맵]에서 활성화(ON) 상태인지
   확인.
4. **쿼터 초과**: 일일 호출 한도를 초과하지 않았는지 카카오 디벨로퍼스 대시보드에서 확인.
5. **네트워크/방화벽**: 사내망, VPN, 프록시 등으로 `dapi.kakao.com`으로의 아웃바운드
   요청이 차단되어 있지 않은지 확인.
6. **curl로 직접 검증**: 아래 명령으로 코드와 분리해서 키 자체가 정상인지 확인.
   ```bash
   curl -G "https://dapi.kakao.com/v2/local/search/keyword.json" \
     --data-urlencode "query=제주 맛집" \
     -H "Authorization: KakaoAK <REST_API_키>"
   ```

모든 오류는 `errors` 리스트에 표준 스키마로 누적되어 원본 JSON과 최종 리포트의 "시스템
실행 로그 / 오류 요약" 섹션에 함께 기록됩니다. 오류가 없으면 "특이사항 없음"으로
표기됩니다.

## 10. 보너스 과제 수행 내용

### 10.1 복수 지역 추천

`recommended_cities` 배열(1~2개 도시)을 순회하며 도시별로 `PlaceProvider.search()`를
호출하고, 결과를 하나의 리스트로 합칩니다. 각 맛집 항목에 `city` 필드를 포함시켜 리포트
생성 시 지역별로 구분되도록 했습니다.

```python
for city in cities:
    print(f"  - [{city}] 맛집 검색 중...")
    places = provider.search(city, errors)
    all_restaurants.extend(places)
```

**배움 포인트**: 추천 결과(배열)를 반복 처리하며 각 항목마다 별도의 API 요청을 관리하고,
그 결과를 통합된 데이터 구조로 설계해 다음 단계(리포트 생성)에 넘기는 흐름을 구현했다.

### 10.2 결과 캐싱

동일한 `-date`로 재실행 시 저장된 원본 JSON을 재사용해 API 호출(1·2단계)을 건너뛰고
리포트만 재생성합니다. 여기에 더해 `--cache-ttl`로 캐시 유효 기간을, `--refresh`로 강제
갱신을 지원하도록 확장했습니다.

**배움 포인트**: 이미 확보한 데이터를 재사용해 불필요한 외부 API 호출(비용/속도)을
줄이는 캐싱 전략과, 캐시가 무한정 유효한 것이 항상 바람직하지는 않다는 점(TTL의 필요성)을
함께 경험했다.

## 11. 참고: AI 사전평가 보완 사항 요약

| 평가 항목 | 상태 | 보완 내용 |
|---|---|---|
| #5 API 키 노출 | 개선 | `.env`는 예시 파일만 제공, `scripts/check_secrets.py`로 제출 전 자동 점검, 키 회전 절차 문서화 |
| #7 JSON 타입 검증 | 개선 | `validate_recommendation_schema()`로 필드별 타입/빈값 검증 후 실패 시 상세 사유와 함께 재시도 |
| #8 지도 API 추상화 | 개선 | `PlaceProvider` 인터페이스 + 공급자 팩토리로 설정값만으로 교체 가능한 구조 도입 |
| #10 GET/POST 근거 | 개선 | 8.1절에 API별 HTTP 메서드 선택 이유 명시 |
| #11 JSON 강제 이점 | 개선 | 8.2절에 구조화 출력의 장점과 후처리 이점 설명 |
| #17 도시명 정규화 | 개선 | `normalize_city_name()`으로 행정구역 접미사 제거/별칭 매핑, 0건 시 정규화 후 1회 재검색 |
| #4 원자적 파일 쓰기 | 개선 | `atomic_write_json/text()`로 임시파일 작성 후 `os.replace` |
| #6 모듈 분리 | 개선 | `src/llm_client.py`, `src/report.py`, `src/map_providers/`, `src/utils.py`로 역할 분리 |
| #9 에러 메타 표준화 | 개선 | 모든 에러에 `timestamp`, `context` 필드 추가 |
| #12 401/403 체크리스트 | 개선 | 9절에 단계별 디버깅 체크리스트 추가 |
| #13 키 회전 | 개선 | 5.3절에 키 노출 시 대응 절차(폐기·재발급·회전) 문서화 |
| #14 재시도 backoff | 개선 | 재시도 전 1.5초 지연 추가, 최대 2회(최초 1회 + 재시도 1회)로 제한 |
| #15 빈 결과 원인 안내 | 개선 | 맛집 0건일 때 리포트에 원인(인증/네트워크/0건 등) 요약 포함 |
| #16 캐시 TTL | 개선 | `--cache-ttl`, `--refresh` 옵션으로 캐시 만료/강제 갱신 지원 |
