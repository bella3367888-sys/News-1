"""기사도우미 앱(claude.ai 아티팩트 f4237206-…)에 올릴 보도자료·사진 묶음을 만든다.

평일 17:05 보완·마감 회차가 끝날 때 돈다. 관공서 사이트에는 접속하지 않고,
이미 저장소에 있는 data/D.json(보도자료 글) · data/D.images.json(사진 짝) · paper/img/ 만 쓴다.

결과 (/home/claude/helper/ 아래, 앱에 올라가는 경로 그대로):
  data/days.json        앱 날짜 목록 (최근 KEEP_DAYS일 중 글이 있는 날, 최신순)
  data/YYYY-MM-DD.json  그날 기관별 글 {orgs:[{name, order, items:[{title, body, date, url, photos}]}]}
  img/YYYYMMDD/*.jpg    사진 (사진 날짜로 준 날만)
  files.json            publish_files 에 그대로 넘길 [{as, path}] 목록 (256개 이하)

사용: python3 collector/helper_feed.py D [사진도 다시 올릴 날짜 ...]
"""
import glob
import json
import os
import re
import shutil
import sys
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "/home/claude/helper"
KEEP_DAYS = 14
MAX_PHOTOS = 3
MAX_FILES = 256
PATH_OK = re.compile(r"^img/\d{8}/[\w.-]+\.(jpe?g|png|webp)$", re.I)


def load(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def day_bundle(d):
    src = load(os.path.join(ROOT, "data", f"{d}.json"), None)
    if not src:
        return None, []
    photo_map = load(os.path.join(ROOT, "data", f"{d}.images.json"), {})
    orgs, used = [], []
    for i, o in enumerate(src.get("orgs", [])):
        items = []
        for it in o.get("items", []):
            if not it.get("title") or not it.get("url"):
                continue
            photos = [p for p in photo_map.get(it["url"], [])
                      if PATH_OK.match(p) and os.path.exists(os.path.join(ROOT, "paper", p))][:MAX_PHOTOS]
            used += photos
            items.append({"title": it["title"], "body": it.get("body") or "", "date": it.get("date") or d,
                          "url": it["url"], "photos": photos})
        if items:
            orgs.append({"name": o.get("name", ""), "order": i, "items": items})
    if not orgs:
        return None, []
    return {"date": d, "orgs": orgs}, used


def main():
    if len(sys.argv) < 2 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", sys.argv[1]):
        sys.exit("사용: python3 collector/helper_feed.py YYYY-MM-DD [사진도 올릴 날짜 ...]")
    today = sys.argv[1]
    photo_days = {today, *[a for a in sys.argv[2:] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", a)]}
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(os.path.join(OUT, "data"))

    start = date.fromisoformat(today) - timedelta(days=KEEP_DAYS - 1)
    candidates = sorted({os.path.basename(p)[:10] for p in glob.glob(os.path.join(ROOT, "data", "????-??-??.json"))})
    days, files, photos = [], [], []
    for d in candidates:
        if not (start.isoformat() <= d <= today):
            continue
        bundle, used = day_bundle(d)
        if not bundle:
            continue
        days.append(d)
        rel = f"data/{d}.json"
        with open(os.path.join(OUT, rel), "w", encoding="utf-8") as f:
            json.dump(bundle, f, ensure_ascii=False)
        files.append({"as": rel, "path": os.path.join(OUT, rel)})
        if d in photo_days:
            photos += used

    days.sort(reverse=True)
    with open(os.path.join(OUT, "data", "days.json"), "w", encoding="utf-8") as f:
        json.dump(days, f)
    files.insert(0, {"as": "data/days.json", "path": os.path.join(OUT, "data", "days.json")})

    for p in dict.fromkeys(photos):
        if len(files) >= MAX_FILES:
            print(f"helper_feed: 파일이 {MAX_FILES}개를 넘어 사진 일부를 뺐습니다. 다음 회차에 날짜를 줘서 다시 올리세요.")
            break
        dst = os.path.join(OUT, p)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(os.path.join(ROOT, "paper", p), dst)
        files.append({"as": p, "path": dst})

    with open(os.path.join(OUT, "files.json"), "w", encoding="utf-8") as f:
        json.dump(files, f, ensure_ascii=False)
    n_items = sum(len(o["items"]) for o in (day_bundle(today)[0] or {"orgs": []})["orgs"])
    print(f"helper_feed: 날짜 {len(days)}일 · 오늘({today}) 글 {n_items}건 · 사진 {len(files) - len(days) - 1}장 · 파일 {len(files)}개 → {OUT}/files.json")


if __name__ == "__main__":
    main()
