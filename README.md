# 국내 여행지 추천 프로그램

여행 날짜를 입력하면 **Gemini API**가 국내 여행지 1~2곳을 추천하고, **Kakao Local API**로
추천 지역별 맛집을 검색한 뒤, 두 결과를 조합해 여행 리포트(Markdown)를 자동으로 생성하는
CLI 프로그램입니다.

## 1. 개요

전체 흐름은 다음과 같습니다.

1. Gemini API에 여행 날짜를 전달해 추천 도시(1~2곳) / 날씨 요약 / 행사·축제 / 추천 이유를
   JSON으로 받는다.
2. 추천된 도시별로 순회하며 Kakao Local API로 맛집을 검색하고 결과를 합친다.
3. Gemini API에 위 두 결과를 다시 전달해 최종 여행 리포트를 Markdown으로 생성한다.
4. `results/` 폴더에 원본 데이터(JSON)와 리포트(Markdown)를 저장한다.

프로그램 중 어떤 단계에서 오류(인증 실패, 네트워크 오류, 검색 결과 0건, JSON 파싱 실패 등)가
발생해도 프로그램은 중단되지 않고, `{step, type, message}` 형태로 오류를 기록하며 다음
단계로 계속 진행합니다.

## 2. 설치

Python 3.10 이상이 필요합니다.

```bash
pip install google-genai python-dotenv requests
```

## 3. API 키 설정 방법

이 프로그램은 **Gemini API 키**와 **Kakao REST API 키**, 두 가지가 필요합니다.
키는 코드에 직접 작성하지 않고 `.env` 파일 또는 환경변수로 관리합니다.

### 3.1 키 발급

- **Gemini API 키**: [Google AI Studio](https://aistudio.google.com/apikey)에서 발급 (무료 티어 제공)
- **Kakao REST API 키**: [Kakao Developers](https://developers.kakao.com) 로그인 →
  [내 애플리케이션] → 애플리케이션 추가 → [앱 설정 > 요약 정보]에서 REST API 키 확인
  (카카오 로그인 기능은 필요 없으며, REST API 키 값만 있으면 됩니다.)

### 3.2 .env 파일 생성

프로젝트 루트에 `.env` 파일을 만들고 아래처럼 작성합니다.
(`.env.example` 파일을 복사해서 값만 채워도 됩니다.)

```
GEMINI_API_KEY="발급받은_Gemini_키"
KAKAO_REST_API_KEY="발급받은_카카오_키"
```

> **주의 (API 키 유출 방지)**
> - `.env` 파일은 절대 git에 커밋하거나 다른 사람과 공유하지 마세요. 이 프로젝트의
>   `.gitignore`에 이미 `.env`가 등록되어 있습니다.
> - 코드, README, `results/`에 저장되는 산출물 어디에도 실제 키 값이 남지 않습니다.
>   모든 키는 `os.getenv()`로 실행 시점에만 읽어옵니다.
> - 만약 키가 실수로 노출되었다면 Google AI Studio / Kakao Developers에서 즉시
>   재발급(기존 키 폐기) 하세요.

환경변수로 직접 설정할 수도 있습니다.

```bash
# macOS/Linux (현재 터미널 세션에만 적용)
export GEMINI_API_KEY="발급받은_Gemini_키"
export KAKAO_REST_API_KEY="발급받은_카카오_키"
```

```powershell
# Windows PowerShell (현재 세션에만 적용)
$env:GEMINI_API_KEY="발급받은_Gemini_키"
$env:KAKAO_REST_API_KEY="발급받은_카카오_키"
```

## 4. 실행 방법

```bash
python main.py -date "2026-03-15"
```

- `-date` 옵션은 필수이며, 형식은 `"YYYY-MM-DD"`여야 합니다.
- 날짜 형식이 잘못되면 올바른 형식을 안내하고 종료합니다.
- API 키가 설정되어 있지 않으면 즉시 종료하고 설정 방법을 안내합니다.

실행 예시:

```
[1/3] 1차 추천 생성 중(LLM)...
  - recommended_cities: ['제주']
[2/3] 맛집 검색 중(Kakao Local API)...
  - [제주] 맛집 검색 중...
    -> 5곳 검색 완료
[3/3] 최종 리포트 생성 중(LLM)...

완료! 결과 파일을 확인하세요:
  - 원본 JSON 데이터: results/2026-03-15_raw.json
  - 최종 Markdown 리포트: results/2026-03-15_travel_plan.md
```

## 5. 결과물 확인 방법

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

`errors` 배열의 각 항목은 아래 형태를 가집니다.

```json
{"step": "place_search", "type": "AUTH_ERROR", "message": "HTTP 401 for 제주"}
```

- `step`: 오류가 발생한 단계 (`llm_recommendation`, `place_search`, `report_generation`)
- `type`: 오류 종류 (`JSON_PARSE_ERROR`, `AUTH_ERROR`, `NETWORK_ERROR`, `EMPTY_RESULT`, `LLM_REPORT_ERROR`)
- `message`: 상세 메시지

`{date}_travel_plan.md`에는 추천 지역/이유, 날씨 요약, 행사·축제, 지역별 맛집 추천
(검색 결과가 없으면 "데이터 없음"으로 표기), 1일 일정(오전/점심/오후/저녁), 시스템 실행
로그/오류 요약 섹션이 포함됩니다.

## 6. 에러 처리 정책

| 상황 | 처리 방식 |
|---|---|
| API 키 미설정 | 즉시 종료 + 설정 방법 안내 |
| Gemini 응답 JSON 파싱 실패 / 필수 키 누락 | 프롬프트를 보완해 1회 재시도 → 그래도 실패하면 기본값(`제주`)으로 진행 |
| Kakao API 인증 오류(401/403) | 해당 도시의 맛집을 "데이터 없음"으로 처리하고 다음 도시/단계로 계속 진행 |
| Kakao API 네트워크 오류 | 위와 동일하게 처리 |
| Kakao 검색 결과 0건 | 프로그램 중단 없이 정상 진행, `EMPTY_RESULT`로 기록 |
| 리포트 생성(LLM) 실패 | 로컬에서 조립한 기본 템플릿 리포트로 대체 |

모든 오류는 `errors` 리스트에 `{step, type, message}` 형태로 누적되어 원본 JSON과 최종
리포트의 "시스템 실행 로그 / 오류 요약" 섹션에 함께 기록됩니다. 오류가 없으면 "특이사항
없음"으로 표기됩니다.

## 7. 프로젝트 구조

```
.
├── main.py            # CLI 진입점 (전체 파이프라인: 추천 → 맛집 검색 → 리포트 생성)
├── results/            # 실행 결과 저장 폴더 (git 제외)
├── .env.example         # 환경변수 템플릿 (실제 키 값 없음)
├── .gitignore
└── README.md
```

## 8. 보너스 과제 수행 내용

### 8.1 복수 지역 추천

1차 추천 단계에서 `recommended_city`(단일값) 대신 `recommended_cities`(배열)로 확장하여
LLM이 국내 도시 1~2곳을 함께 추천하도록 프롬프트를 설계했다.

```python
prompt = f"""
사용자가 {date_str} 날짜에 국내 여행을 계획 중입니다.
이 시기에 여행하기 좋은 국내 도시 1~2곳을 추천하고 날씨 및 행사 정보를 작성하세요.

반드시 다음 키를 포함하는 '순수 JSON' 형식으로만 응답하세요:
{{
    "recommended_cities": ["도시명1", "도시명2"],
    "weather": "날씨 요약",
    "events": ["행사/축제 1", "행사/축제 2"],
    "reason": "추천 근거 (2~4문장)"
}}
"""
```

추천받은 `recommended_cities` 배열을 순회(반복 처리)하며 도시별로 Kakao Local API를
호출해 맛집을 검색하고, 결과를 하나의 리스트로 합친다. 각 맛집 항목에는 어느 도시에서
검색된 결과인지 알 수 있도록 `city` 필드를 포함시켰다.

```python
all_restaurants = []
for city in cities:
    print(f"  - [{city}] 맛집 검색 중...")
    places = search_kakao_places(city, kakao_key, errors)
    print(f"    -> {len(places)}곳 검색 완료")
    all_restaurants.extend(places)
```

```python
results.append(
    {
        "city": city,          # 어느 지역에서 검색된 맛집인지 구분
        "name": doc.get("place_name", "이름 없음"),
        "address": doc.get("road_address_name") or doc.get("address_name", "주소 없음"),
        "category": doc.get("category_name", "카테고리 없음"),
        "url": doc.get("place_url", ""),
        "x": float(doc.get("x", 0)),
        "y": float(doc.get("y", 0)),
    }
)
```

최종 리포트를 생성하는 LLM 프롬프트에도 맛집 데이터 전체(`city` 필드 포함)를 그대로
전달하여, 리포트 내 "지역별 맛집 추천" 섹션에서 도시별로 구분되어 정리되도록 했다.

**배움 포인트**: 단일 API 호출로 끝내지 않고, 추천 결과(배열)를 반복 처리하며 각 항목마다
별도의 API 요청을 관리하고, 그 결과를 하나의 통합된 데이터 구조(`city` 필드로 태깅된
리스트)로 설계해 다음 단계(리포트 생성)에 넘기는 흐름을 구현했다.

### 8.2 결과 캐싱

동일한 `-date` 값으로 프로그램을 재실행할 때, 이미 `results/{date}_raw.json` 파일이
존재하면 Gemini(1차 추천)와 Kakao(맛집 검색) API 호출을 모두 건너뛰고, 저장되어 있던
원본 데이터를 그대로 불러와 리포트 생성 단계만 다시 수행하도록 구현했다.

```python
json_path = os.path.join(RESULTS_DIR, f"{date_str}_raw.json")

if os.path.exists(json_path):
    print(f"[캐시 발견] 기존 데이터('{json_path}')를 사용하여 리포트를 재생성합니다.")
    with open(json_path, "r", encoding="utf-8") as f:
        raw_data = json.load(f)
    errors = raw_data.get("errors", [])
else:
    errors: List[Dict[str, Any]] = []
    print("[1/3] 1차 추천 생성 중(LLM)...")
    rec_data = get_llm_recommendation(client, date_str, errors)
    ...
    print("[2/3] 맛집 검색 중(Kakao Local API)...")
    ...
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(raw_data, f, ensure_ascii=False, indent=2)

print("[3/3] 최종 리포트 생성 중(LLM)...")
report_md = generate_markdown_report(client, date_str, raw_data, errors)
```

캐시가 있을 경우 실행 로그에는 아래처럼 표시되며, `[1/3]`, `[2/3]` 단계 없이 바로
`[3/3]`으로 넘어간다.

```
[캐시 발견] 기존 데이터('results/2026-03-15_raw.json')를 사용하여 리포트를 재생성합니다.
[3/3] 최종 리포트 생성 중(LLM)...
```

API를 처음부터 다시 호출하고 싶다면 해당 날짜의 `results/{date}_raw.json` 파일을
삭제한 뒤 재실행하면 된다.

**배움 포인트**: 이미 확보한 데이터를 재사용함으로써, 동일한 요청에 대해 불필요하게
반복되는 외부 API 호출(비용/속도)을 줄이는 기본적인 캐싱 전략을 경험했다.
