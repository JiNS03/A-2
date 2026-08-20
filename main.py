import argparse
import json
import os
import sys
from datetime import datetime
from typing import Any, Dict, List, Tuple

import requests
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError

RESULTS_DIR = "results"
GEMINI_MODEL = "gemini-2.5-flash"


def check_api_keys() -> Tuple[str, str]:
    """환경변수에서 API 키를 로드 및 검증합니다."""
    load_dotenv()
    gemini_key = os.getenv("GEMINI_API_KEY")
    kakao_key = os.getenv("KAKAO_REST_API_KEY")

    if not gemini_key:
        print("[오류] GEMINI_API_KEY가 설정되지 않았습니다.")
        print("방법 1) .env 파일에 GEMINI_API_KEY=your_key 작성")
        print("방법 2) 터미널 환경변수 설정 (export GEMINI_API_KEY='your_key')")
        sys.exit(1)

    if not kakao_key:
        print("[오류] KAKAO_REST_API_KEY가 설정되지 않았습니다.")
        print("방법 1) .env 파일에 KAKAO_REST_API_KEY=your_key 작성")
        print("방법 2) 터미널 환경변수 설정 (export KAKAO_REST_API_KEY='your_key')")
        sys.exit(1)

    return gemini_key, kakao_key


def validate_date(date_str: str) -> str:
    """날짜 형식(YYYY-MM-DD)을 검증합니다."""
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return date_str
    except ValueError:
        print(f"[오류] 잘못된 날짜 형식입니다: '{date_str}'")
        print("올바른 형식: YYYY-MM-DD (예: 2026-03-15)")
        sys.exit(1)


def _extract_json_text(text: str) -> str:
    """```json ... ``` 코드펜스가 섞여 오는 경우를 방어적으로 제거한다."""
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    return cleaned


def get_llm_recommendation(
    client: genai.Client, date_str: str, errors: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """1차 LLM 추천 정보 생성 (JSON 응답 파싱 및 1회 재시도 포함)"""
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

    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    system_instruction="You are a travel advisor. You must respond only in valid JSON format.",
                    temperature=0.7,
                ),
            )

            content = _extract_json_text(response.text)
            parsed_data = json.loads(content)

            # 필수 키 검증
            required_keys = ["recommended_cities", "weather", "events", "reason"]
            if all(k in parsed_data for k in required_keys):
                return parsed_data

            raise ValueError("필수 JSON 키가 누락되었습니다.")

        except (json.JSONDecodeError, ValueError, APIError) as e:
            if attempt == 0:
                print(
                    f"  - [경고] 1차 LLM JSON 파싱 실패 ({e}). 프롬프트를 보완하여 재시도합니다..."
                )
                prompt += "\n\n이전 응답이 올바른 JSON 포맷이 아니었습니다. 반드시 오직 유효한 JSON 객체만 반환하세요."
            else:
                error_msg = f"LLM 추천 생성 실패 (2회 시도 초과): {str(e)}"
                print(f"  - [오류] {error_msg}")
                errors.append(
                    {
                        "step": "llm_recommendation",
                        "type": "JSON_PARSE_ERROR",
                        "message": error_msg,
                    }
                )
                return {
                    "recommended_cities": ["제주"],
                    "weather": "정보 없음",
                    "events": [],
                    "reason": "LLM 응답 생성 실패로 기본값이 설정되었습니다.",
                }


def search_kakao_places(
    city: str, kakao_key: str, errors: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Kakao Local API를 사용해 도시별 맛집을 검색합니다."""
    url = "https://dapi.kakao.com/v2/local/search/keyword.json"
    headers = {"Authorization": f"KakaoAK {kakao_key}"}
    params = {"query": f"{city} 맛집", "category_group_code": "FD6", "size": 5}

    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)

        if response.status_code in (401, 403):
            err_text = f"인증 실패 (HTTP {response.status_code}). API 키를 확인하세요."
            print(f"    - 오류: {err_text}")
            errors.append(
                {
                    "step": "place_search",
                    "type": "AUTH_ERROR",
                    "message": f"HTTP {response.status_code} for {city}",
                }
            )
            return []

        response.raise_for_status()
        data = response.json()

        documents = data.get("documents", [])
        if not documents:
            print(f"    - [{city}] 검색 결과 0건")
            errors.append(
                {
                    "step": "place_search",
                    "type": "EMPTY_RESULT",
                    "message": f"0 results for query={city} 맛집",
                }
            )
            return []

        results = []
        for doc in documents:
            results.append(
                {
                    "city": city,
                    "name": doc.get("place_name", "이름 없음"),
                    "address": doc.get("road_address_name")
                    or doc.get("address_name", "주소 없음"),
                    "category": doc.get("category_name", "카테고리 없음"),
                    "url": doc.get("place_url", ""),
                    "x": float(doc.get("x", 0)),
                    "y": float(doc.get("y", 0)),
                }
            )
        return results

    except requests.RequestException as e:
        err_msg = f"네트워크/요청 오류: {str(e)}"
        print(f"    - 오류: {err_msg}")
        errors.append(
            {
                "step": "place_search",
                "type": "NETWORK_ERROR",
                "message": f"{city}: {err_msg}",
            }
        )
        return []


def generate_markdown_report(
    client: genai.Client,
    date_str: str,
    raw_data: Dict[str, Any],
    errors: List[Dict[str, Any]],
) -> str:
    """LLM을 호출하여 최종 Markdown 리포트를 작성합니다."""
    prompt = f"""
    다음 데이터를 바탕으로 가독성이 높은 여행 리포트 Markdown 문서를 생성하세요.

    [여행 날짜]
    {date_str}

    [1차 추천 데이터]
    {json.dumps(raw_data.get("recommendation", {}), ensure_ascii=False, indent=2)}

    [맛집 데이터]
    {json.dumps(raw_data.get("restaurants", []), ensure_ascii=False, indent=2)}

    [발생한 오류]
    {json.dumps(errors, ensure_ascii=False, indent=2)}

    [작성 요구사항]
    - 문서 제목: `# {date_str} 국내 여행 추천 리포트`
    - 포함 섹션:
      1. ## 추천 지역 및 이유
      2. ## 날씨 요약
      3. ## 행사/축제 정보
      4. ## 지역별 맛집 추천 (맛집 데이터가 비어있다면 "데이터 없음 (장소 검색 결과 없음 또는 오류)" 표기)
      5. ## 추천 1일 일정 제안 (오전 / 점심 / 오후 / 저녁)
      6. ## 시스템 실행 로그 / 오류 요약 (오류가 없으면 "특이사항 없음"으로 작성)
    - 다른 설명 없이 Markdown 본문만 출력하세요.
    """

    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction="You are a helpful travel planning assistant.",
                temperature=0.7,
            ),
        )
        text = (response.text or "").strip()
        if text:
            return text
        raise ValueError("빈 응답이 반환되었습니다.")
    except Exception as e:
        errors.append(
            {
                "step": "report_generation",
                "type": "LLM_REPORT_ERROR",
                "message": str(e),
            }
        )
        # LLM 실패 시 기본 템플릿 반환
        cities_str = ", ".join(
            raw_data.get("recommendation", {}).get("recommended_cities", ["-"])
        )
        return f"""# {date_str} 국내 여행 추천 리포트

## 추천 지역 및 이유
- **추천 지역**: {cities_str}
- **이유**: {raw_data.get('recommendation', {}).get('reason', '정보 없음')}

## 날씨 요약
{raw_data.get('recommendation', {}).get('weather', '정보 없음')}

## 행사/축제 정보
{chr(10).join(['- ' + e for e in raw_data.get('recommendation', {}).get('events', [])]) or '- 정보 없음'}

## 지역별 맛집 추천
{"데이터 없음 (장소 검색 결과 없음 또는 오류)" if not raw_data.get("restaurants") else json.dumps(raw_data.get("restaurants"), ensure_ascii=False, indent=2)}

## 추천 1일 일정 제안
- 오전: 자유 일정
- 점심: 자유 일정
- 오후: 자유 일정
- 저녁: 자유 일정

## 시스템 실행 로그 / 오류 요약
{json.dumps(errors, ensure_ascii=False, indent=2) if errors else "특이사항 없음"}
"""


def main():
    parser = argparse.ArgumentParser(
        description="LLM(Gemini)과 지도 API(Kakao Local)를 결합한 국내 여행 추천 프로그램"
    )
    parser.add_argument(
        "-date",
        required=True,
        help="여행 날짜 (형식: YYYY-MM-DD)",
        type=validate_date,
    )
    args = parser.parse_args()

    date_str = args.date
    os.makedirs(RESULTS_DIR, exist_ok=True)

    json_path = os.path.join(RESULTS_DIR, f"{date_str}_raw.json")
    md_path = os.path.join(RESULTS_DIR, f"{date_str}_travel_plan.md")

    gemini_key, kakao_key = check_api_keys()
    client = genai.Client(api_key=gemini_key)

    # 보너스 과제 2: 캐싱
    if os.path.exists(json_path):
        print(f"[캐시 발견] 기존 데이터('{json_path}')를 사용하여 리포트를 재생성합니다.")
        with open(json_path, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
        errors = raw_data.get("errors", [])
    else:
        errors: List[Dict[str, Any]] = []
        print("[1/3] 1차 추천 생성 중(LLM)...")
        rec_data = get_llm_recommendation(client, date_str, errors)
        cities = rec_data.get("recommended_cities", [])
        print(f"  - recommended_cities: {cities}")

        # 보너스 과제 1: 복수 지역 추천 (도시별 순회하며 맛집 검색)
        print("[2/3] 맛집 검색 중(Kakao Local API)...")
        all_restaurants = []
        for city in cities:
            print(f"  - [{city}] 맛집 검색 중...")
            places = search_kakao_places(city, kakao_key, errors)
            print(f"    -> {len(places)}곳 검색 완료")
            all_restaurants.extend(places)

        raw_data = {
            "date": date_str,
            "recommendation": rec_data,
            "restaurants": all_restaurants,
            "errors": errors,
        }

        # 원본 JSON 저장
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(raw_data, f, ensure_ascii=False, indent=2)

    print("[3/3] 최종 리포트 생성 중(LLM)...")
    report_md = generate_markdown_report(client, date_str, raw_data, errors)

    with open(md_path, "w", encoding="utf-8") as f:
        f.write(report_md)

    print("\n완료! 결과 파일을 확인하세요:")
    print(f"  - 원본 JSON 데이터: {json_path}")
    print(f"  - 최종 Markdown 리포트: {md_path}")


if __name__ == "__main__":
    main()
