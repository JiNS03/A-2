# 국내 여행지 추천 프로그램

여행 날짜를 입력하면 **Gemini API**가 어울리는 국내 여행지를 추천하고, **Kakao Local API**로
해당 지역의 맛집을 검색한 뒤, 두 결과를 조합해 여행 리포트(Markdown)를 자동으로 생성하는
CLI 프로그램입니다.

## 개요

전체 흐름은 다음과 같습니다.

1. Gemini API에 여행 날짜를 전달해 추천 도시 / 날씨 요약 / 행사·축제 / 추천 이유를 JSON으로 받는다.
2. Kakao Local API로 추천 도시의 맛집을 검색한다.
3. Gemini API에 위 두 결과를 다시 전달해 최종 여행 리포트를 Markdown으로 생성한다.
4. `results/` 폴더에 원본 데이터(JSON)와 리포트(Markdown)를 저장한다.

## 설치

Python 3.10 이상이 필요합니다.

```bash
pip install google-genai python-dotenv requests
```

## API 키 설정 방법

이 프로그램은 **Gemini API 키**와 **Kakao REST API 키**, 두 가지가 필요합니다.
키는 코드에 직접 작성하지 않고 `.env` 파일 또는 환경변수로 관리합니다.

### 1) 키 발급

- **Gemini API 키**: [Google AI Studio](https://aistudio.google.com/apikey)에서 발급
- **Kakao REST API 키**: [Kakao Developers](https://developers.kakao.com) 로그인 →
  [내 애플리케이션] → 앱 생성 → [앱 설정 > 요약 정보]에서 확인
  (카카오 로그인 기능은 필요 없으며, REST API 키 값만 있으면 됩니다.)

### 2) .env 파일 생성

프로젝트 루트에 `.env` 파일을 만들고 아래처럼 작성합니다.
(`.env.example` 파일을 복사해서 값만 채워도 됩니다.)

```
GEMINI_API_KEY="발급받은_제미나이_키"
KAKAO_REST_API_KEY="발급받은_카카오_키"
```

> **주의**: `.env` 파일은 절대 git에 커밋하거나 다른 사람과 공유하지 마세요.
> 이 프로젝트의 `.gitignore`에는 이미 `.env`가 등록되어 있습니다.
> 키가 노출되면 즉시 Google AI Studio / Kakao Developers에서 재발급(폐기) 하세요.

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

## 실행 방법

```bash
python main.py -date "2026-09-15"
```

- `-date` 옵션은 필수이며, 형식은 `"YYYY-MM-DD"`여야 합니다.
- 날짜 형식이 잘못되면 사용법을 안내하고 종료합니다.
- API 키가 설정되어 있지 않으면 즉시 종료하고 설정 방법을 안내합니다.

실행하면 아래와 같이 진행 로그가 출력됩니다.

```
[1/3] Gemini로 여행지 추천을 받는 중...
      → 추천 도시: 강릉
[2/3] Kakao Local로 맛집을 검색하는 중...
      → 검색된 맛집 수: 5건
[3/3] Gemini로 최종 리포트를 생성하는 중...

완료되었습니다!
  - 원본 데이터: results/2026-09-15_raw.json
  - 여행 리포트: results/2026-09-15_report.md
```

### 캐싱 (보너스 기능)

같은 `-date` 값으로 다시 실행하면, `results/` 폴더에 이미 저장된 원본 JSON이 있는 경우
Gemini/Kakao API 호출을 건너뛰고 저장된 데이터로 리포트만 다시 생성합니다.
다시 처음부터 API를 호출하고 싶다면 해당 날짜의 `results/{date}_raw.json` 파일을 삭제한 뒤
재실행하세요.

## 결과물 확인 방법

실행이 끝나면 `results/` 폴더에 아래 두 파일이 생성됩니다.

| 파일명 | 내용 |
|---|---|
| `results/{date}_raw.json` | 1차 추천 결과, 맛집 검색 결과, 에러 로그(`errors`)를 담은 원본 데이터 |
| `results/{date}_report.md` | 사람이 읽기 좋은 형태의 최종 여행 리포트 |

`{date}_raw.json` 구조 예시:

```json
{
  "recommendation": {
    "recommended_city": "강릉",
    "weather": "...",
    "events": ["..."],
    "reason": "..."
  },
  "restaurants": [
    {"name": "...", "address": "...", "category": "...", "url": "...", "x": "...", "y": "..."}
  ],
  "errors": []
}
```

`{date}_report.md`에는 추천 지역/이유, 날씨, 행사·축제, 맛집 리스트(검색 결과가 없으면
"맛집 데이터 없음"으로 표기), 1일 일정(오전/오후/저녁)이 포함됩니다. API 호출 중 문제가
있었다면 리포트 하단에 `## errors` 섹션이 추가됩니다.

## 에러 처리 정책

| 상황 | 처리 방식 |
|---|---|
| API 키 미설정 | 즉시 종료 + 설정 방법 안내 |
| Gemini 응답 JSON 파싱 실패 | 1회 재시도 → 그래도 실패하면 기본값으로 진행 |
| Kakao API 인증/네트워크 오류 | 맛집 결과를 "데이터 없음"으로 처리하고 리포트 생성은 계속 진행 |
| Kakao 검색 결과 0건 | 정상 흐름으로 간주, "데이터 없음"으로 표기 |

모든 오류는 프로그램을 중단시키지 않고 `errors` 리스트에 누적되어 결과 JSON과 리포트에
함께 기록됩니다.

## 프로젝트 구조

```
.
├── main.py              # CLI 진입점, 전체 파이프라인 실행
├── src/
│   ├── llm_client.py     # Gemini API 호출 (1차 추천 + 리포트 생성)
│   ├── map_client.py     # Kakao Local API 호출 (맛집 검색)
│   └── utils.py           # 날짜 검증, 환경변수 체크, JSON 파싱 유틸
├── results/               # 실행 결과 저장 폴더 (git 제외)
├── .env.example           # 환경변수 템플릿 (실제 키 값 없음)
├── .gitignore
└── README.md
```
