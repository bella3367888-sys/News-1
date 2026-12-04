"""출입처별 최근 언론 기사 목록(제목·매체·날짜·링크)을 구글 뉴스 RSS로 모은다.

'기사 만들기' 탭의 참고 자료용이다. 본문은 가져오지 않고 제목과 출처만 저장한다.
결과: site/news.json  {"generated_at":..., "orgs": {기관명: [{title, source, date, url}]}}
"""
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests

KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUERIES = {
    "목포시청": ["목포시"],
    "무안군청": ["무안군"],
    "신안군청": ["신안군"],
    "전남광주특별시청": ["전남광주통합특별시"],
    "전남소방본부": ["전남광주소방", "전남소방본부"],
    "전남광주교육청(본청·교육지원청)": ["전남광주교육청", "전남광주특별시교육청"],
    "목포경찰서": ["목포경찰서"],
    "무안경찰서": ["무안경찰서"],
    "신안경찰서": ["신안경찰서"],
    "전남경찰청": ["전남경찰청"],
    "목포해양경찰서": ["목포해경"],
    "서해지방해양경찰청": ["서해해경청", "서해지방해양경찰청"],
    "서해정비창(해경정비창)": ["해양경찰정비창", "서부정비창"],
    "목포지청(공소청)": ["목포지청 공소청", "광주지검 목포지청"],
    "광주지법 목포지원": ["광주지법 목포지원", "목포지원 판결"],
    "목포교도소": ["목포교도소"],
    "선관위(전남광주·목포·무안·신안)": ["전남광주 선관위", "목포시 선관위"],
    "고용노동부 목포지청": ["고용노동부 목포지청", "광주고용노동청 목포지청"],
    "목포지방해양수산청": ["목포지방해양수산청", "목포해수청"],
}
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0"})


def fetch(q):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": f"{q} when:14d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    for i in range(3):
        try:
            r = S.get(url, timeout=25)
            r.raise_for_status()
            return ET.fromstring(r.content).findall("./channel/item")
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(3 + 3 * i)
    print("fail", q, err)
    return []


def main():
    out = {"generated_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "orgs": {}}
    for org, qs in QUERIES.items():
        items, seen = [], set()
        for q in qs:
            for it in fetch(q):
                title = (it.findtext("title") or "").strip()
                src = (it.findtext("source") or "").strip()
                if src and title.endswith(" - " + src):
                    title = title[: -len(src) - 3]
                key = re.sub(r"\W", "", title)[:40]
                if not title or key in seen:
                    continue
                seen.add(key)
                try:
                    d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST).strftime("%Y-%m-%d")
                except Exception:  # noqa: BLE001
                    d = ""
                items.append({"title": title, "source": src, "date": d, "url": it.findtext("link") or ""})
            time.sleep(1)
        items.sort(key=lambda x: x["date"], reverse=True)
        out["orgs"][org] = items[:40]
        print(f"{org}: {len(items)}건")
    os.makedirs(os.path.join(ROOT, "site"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "site", "news.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
