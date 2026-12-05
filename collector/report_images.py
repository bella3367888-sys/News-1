"""자반이가 올린 사진(reports/images/D/)을 기사에 붙인다.

짝짓는 순서 (먼저 맞는 것이 이긴다)
 1) data/D.paper.json 기사의 "photos": ["파일명", ...]  — 기사를 쓰는 Claude가 직접 지정
 2) 모음 파일(md)에서 사진 파일명이 적힌 단락에 원문 주소가 하나 있으면 그 글
 3) 파일명에 원문 주소의 글 번호(idx·seq·nttId 등, 4자리 이상)가 들어 있으면 그 글
 4) 파일명이 "1-3_..." 처럼 1부 번호로 시작하면 1부 그 단락의 원문
 5) 파일명과 기사 제목에 겹치는 낱말이 2개 이상이면 가장 많이 겹치는 글

결과: paper/img/YYYYMMDD/<해시>.jpg (가로 1000px 이하) + data/D.images.json {원문주소: [경로...]}
사용: python collector/report_images.py [D ...]   (날짜를 안 주면 사진 폴더가 있는 최근 7일)
"""
import glob
import hashlib
import io
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
URL_RX = re.compile(r"https?://[^\s)|>\]]+")
MAX_PER_ARTICLE = 3


def words(t):
    return {w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", t)
            if w not in {"jpg", "jpeg", "png", "사진", "보도자료", "image", "img"}}


def url_numbers(u):
    return {v for v in re.findall(r"[=/](\d{4,})", u)}


def load(p, default):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def save_photo(src, ymd):
    raw = open(src, "rb").read()
    im = Image.open(io.BytesIO(raw))
    if im.width < 300 or im.height < 200:
        return None
    im = im.convert("RGB")
    if im.width > 1000:
        im = im.resize((1000, round(im.height * 1000 / im.width)), Image.LANCZOS)
    rel = f"img/{ymd}/{hashlib.sha1(raw).hexdigest()[:12]}.jpg"
    dst = os.path.join(ROOT, "paper", rel)
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        im.save(dst, "JPEG", quality=80, optimize=True)
    return rel


def run(date):
    folder = os.path.join(ROOT, "reports", "images", date)
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(EXT)) if os.path.isdir(folder) else []
    if not files:
        print(f"report_images: {date} 사진 없음")
        return
    paper = load(os.path.join(ROOT, "data", f"{date}.paper.json"), {}).get("articles", [])
    d = load(os.path.join(ROOT, "data", f"{date}.json"), {"orgs": []})
    items = {it["url"]: it["title"] for o in d["orgs"] for it in o["items"]}
    for a in paper:
        if a.get("source_url"):
            items.setdefault(a["source_url"], a.get("title", ""))

    md_path = os.path.join(ROOT, "reports", f"{date}-전남전체-보도자료-모음.md")
    md = open(md_path, encoding="utf-8").read() if os.path.exists(md_path) else ""
    blocks = re.split(r"\n(?=#{1,4}\s)", md)

    match = {}  # 파일명 → 원문주소

    # 1) 기사에 직접 지정한 사진
    for a in paper:
        for f in a.get("photos", []):
            f = os.path.basename(f)
            if f in files and a.get("source_url"):
                match[f] = a["source_url"]

    for f in files:
        if f in match:
            continue
        stem = os.path.splitext(f)[0]
        # 2) md 단락에 파일명이 적혀 있으면
        for b in blocks:
            if f in b or (len(stem) >= 6 and stem in b):
                hit = {u.rstrip(".,;") for u in URL_RX.findall(b)} & set(items)
                if len(hit) == 1:
                    match[f] = hit.pop()
                    break
        if f in match:
            continue
        # 3) 글 번호
        nums = set(re.findall(r"\d{4,}", stem))
        hit = [u for u in items if nums & url_numbers(u)]
        if len(hit) == 1:
            match[f] = hit[0]
            continue
        # 4) 1부 번호
        m = re.match(r"^(\d+-\d+)[\s_.-]", stem + "_")
        if m:
            for b in blocks:
                if re.match(rf"#{{1,4}}\s+{re.escape(m.group(1))}\.", b):
                    hit = {u.rstrip(".,;") for u in URL_RX.findall(b)} & set(items)
                    if len(hit) == 1:
                        match[f] = hit.pop()
                    break
        if f in match:
            continue
        # 5) 제목 낱말
        fw = words(stem.replace("_", " "))
        best = sorted(((len(fw & words(t)), u) for u, t in items.items()), reverse=True)
        if best and best[0][0] >= 2 and (len(best) == 1 or best[0][0] > best[1][0]):
            match[f] = best[0][1]

    ymd = date.replace("-", "")
    ip = os.path.join(ROOT, "data", f"{date}.images.json")
    imgs = load(ip, {})
    added = 0
    explicit = {a["source_url"] for a in paper if a.get("photos") and a.get("source_url")}
    for u in explicit:
        imgs[u] = []  # 직접 지정한 기사는 지정한 사진만 쓴다
    for f, u in match.items():
        if u in explicit and f not in {os.path.basename(x) for a in paper if a.get("source_url") == u for x in a.get("photos", [])}:
            continue
        rel = save_photo(os.path.join(folder, f), ymd)
        if not rel:
            continue
        lst = imgs.setdefault(u, [])
        if rel not in lst and len(lst) < MAX_PER_ARTICLE:
            lst.append(rel)
            added += 1
    json.dump(imgs, open(ip, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    left = [f for f in files if f not in match]
    json.dump(left, open(os.path.join(ROOT, "data", f"{date}.images_unmatched.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"report_images: {date} 사진 {len(files)}장 중 {len(match)}장 짝지음(새로 붙임 {added}) · 못 짝지은 사진 {len(left)}장")


def recent_dates(days=7):
    today = datetime.now(KST).date()
    out = []
    for p in glob.glob(os.path.join(ROOT, "reports", "images", "????-??-??")):
        d = os.path.basename(p)
        if (today - datetime.strptime(d, "%Y-%m-%d").date()).days <= days:
            out.append(d)
    return sorted(out)


if __name__ == "__main__":
    for d in (sys.argv[1:] or recent_dates()):
        run(d)
