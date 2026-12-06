# 지원사업 코너 수집 규격 (남도 브리핑)

**한 줄 규격** — 기업마당·전남TP·광주TP 수집 결과를 `reports/grants/latest.json` 한 파일로 올리면 `collector/grants.py`가 `paper/data/grants.json`으로 바꿔 `https://bella3367888-sys.github.io/News-1/#/p/newsletter`의 "💼 이번 주 광주·전남 기업 지원사업 요약" 코너에 그대로 실립니다. (main에 push되면 `paper.yml`이 최신 파일 확인 → 변환 → 배포까지 자동으로 합니다.)

## 올리는 파일: `reports/grants/latest.json`

```json
{
  "collectedAt": "2026-12-06T22:40:00+09:00",
  "basisDate": "2026-12-06",
  "sample": false,
  "total": 300,
  "sources": {"bizinfo": "기업마당", "jntp": "전남테크노파크", "gjtp": "광주테크노파크"},
  "items": [
    {
      "title": "공고명 (필수)",
      "org": "수행기관 (예: 나주시, 광주테크노파크)",
      "source": "bizinfo | jntp | gjtp",
      "region": "시·군 필터값 (예: 나주, 광양, 광주, 전남)",
      "area": "화면에 보일 지역 표기 (예: 전남광주 전역, 광주 광산구)",
      "sector": "업종 필터값 (예: 농업·식품, 수출, 제조·환경, 반도체, 에너지, 관광)",
      "start": "2026-12-03",
      "due": "2026-12-09",
      "dueText": "예산 소진 시까지",
      "url": "공고 원문 링크",
      "note": "한 줄 메모 (선택)"
    }
  ],
  "missed": [
    {"title": "TP 자체 공고명", "org": "전남테크노파크", "period": "2026.11.13 ~ 11.27 마감", "note": "기업마당 미게재 사례", "url": "..."}
  ]
}
```

- `title`만 있으면 나머지는 비어도 됩니다. `source`가 비면 `bizinfo`로 봅니다.
- `due`가 비면 "상시"로 표시하고 목록 맨 뒤로 보냅니다(`dueText`로 문구 지정 가능).
- **다른 시·도 공고, 마감 지난 공고, 같은 공고 중복은 올리기 전에 빼 주세요.** 마감이 지난 항목은 `grants.py`가 한 번 더 걸러 냅니다.
- `filters`(시·군/업종 칩)와 마감 D-day는 데이터에 넣지 않습니다. 칩 목록은 `items`에서 자동으로 뽑고, D-day는 방문자가 페이지를 열 때 그날 날짜로 계산합니다.

## 변환·확인

```bash
python3 collector/grants.py      # reports/grants/latest.json → paper/data/grants.json
```

`latest.json`이 없으면 아무것도 바꾸지 않고 끝납니다(이미 배포된 `grants.json` 유지).
이 파일을 손으로 고치지 말고 `latest.json`을 고친 뒤 위 명령을 다시 실행하세요.

## 이번 1호에 실린 것

`latest.json`은 2026-12-06에 기업마당·전남TP·광주TP 게시판에서 실제로 확인한 공고 7건(마감 12.08 / 12.09 / 12.17 / 12.31·상시)과, 기업마당에 뜨지 않는 TP 자체 공고 사례 1건(전남TP `피지컬 AI 얼라이언스 2차`, 11.27 마감)을 `"sample": true`로 담고 있습니다. 코너 구조를 보여 주는 샘플이며, 실제 발행 때는 그 주 수집분으로 바뀝니다.
