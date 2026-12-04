"""보도자료 사진을 내려받아 신문 사이트(paper/img/)에 저장한다. 깃허브 Actions 에서 돈다.

1순위: 첨부 이미지(jpg·png)   2순위: 첨부 한글파일(hwpx·hwp) 안에 든 사진
결과: paper/img/YYYYMMDD/<해시>.jpg  +  data/YYYY-MM-DD.images.json  {원문URL: [이미지 경로, ...]}

사용: python collector/images.py [YYYY-MM-DD ...]   (비우면 최근 3일)
"""
import glob
import hashlib
import io
import json
import os
import re
import sys
import zipfile
import zlib

import requests
from PIL import Image, ImageStat

requests.packages.urllib3.disable_warnings()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})

IMG_NAME = re.compile(r"\.(jpe?g|png|gif|bmp)\b", re.I)
HWP_NAME = re.compile(r"\.hwpx?\b", re.I)
SKIP_NAME = re.compile(r"청사\s*전경|로고|logo", re.I)  # 기사와 상관없는 일반 사진
MAX_PER_ARTICLE = 3
MIN_BYTES = 25_000   # 아이콘·도장 같은 작은 그림은 버린다
MAX_W = 1000


def fetch(url, referer):
    r = S.get(url, timeout=40, verify=False, headers={"Referer": referer})
    r.raise_for_status()
    return r.content


def images_in_hwpx(blob):
    out = []
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for n in z.namelist():
            if n.lower().startswith("bindata/") and IMG_NAME.search(n):
                out.append(z.read(n))
    return out


def images_in_hwp(blob):
    import olefile
    out = []
    ole = olefile.OleFileIO(io.BytesIO(blob))
    for entry in ole.listdir():
        if entry and entry[0] == "BinData":
            data = ole.openstream(entry).read()
            try:
                data = zlib.decompress(data, -15)
            except zlib.error:
                pass
            out.append(data)
    return out


def save(data, ymd):
    if len(data) < MIN_BYTES:
        return None
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return None
    w, h = im.size
    if w < 400 or h < 250 or w / h > 3 or h / w > 2.2:  # 너무 작거나 띠 모양이면 사진이 아니다
        return None
    im = im.convert("RGB")
    st = ImageStat.Stat(im.convert("L").resize((64, 40)))
    if st.mean[0] > 225 and st.stddev[0] < 60:  # 흰 바탕 글자·로고(슬로건 그림 등)
        return None
    if w > MAX_W:
        im = im.resize((MAX_W, round(h * MAX_W / w)), Image.LANCZOS)
    name = hashlib.sha1(data).hexdigest()[:12] + ".jpg"
    rel = f"img/{ymd}/{name}"
    path = os.path.join(ROOT, "paper", rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        im.save(path, "JPEG", quality=80, optimize=True, progressive=True)
    return rel


def for_item(it, ymd):
    atts = [a for a in it.get("attachments", []) if a.get("url") and not a.get("post")]
    got = []
    for a in atts:
        if IMG_NAME.search(a["name"]) and not SKIP_NAME.search(a["name"]) and len(got) < MAX_PER_ARTICLE:
            try:
                rel = save(fetch(a["url"], it["url"]), ymd)
                if rel and rel not in got:
                    got.append(rel)
            except Exception as e:
                print("  사진 실패:", a["name"][:40], type(e).__name__)
    if got:
        return got
    for a in atts:  # 한글파일 안 사진
        if HWP_NAME.search(a["name"]):
            try:
                blob = fetch(a["url"], it["url"])
                imgs = images_in_hwpx(blob) if blob[:2] == b"PK" else images_in_hwp(blob)
                for data in sorted(imgs, key=len, reverse=True):
                    rel = save(data, ymd)
                    if rel and rel not in got:
                        got.append(rel)
                    if len(got) >= MAX_PER_ARTICLE:
                        break
            except Exception as e:
                print("  한글파일 사진 실패:", a["name"][:40], type(e).__name__)
            if got:
                break
    if got:
        return got
    # 3순위: 원문 게시글 화면에 직접 붙은 사진(<img>)
    try:
        from bs4 import BeautifulSoup
        from urllib.parse import urljoin
        html = S.get(it["url"], timeout=40, verify=False).text
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup.find_all("img"):
            src = tag.get("src") or tag.get("data-src") or ""
            if not src or re.search(r"logo|icon|btn|banner|common|layout|bullet|blank|/images/www/", src, re.I):
                continue
            try:
                rel = save(fetch(urljoin(it["url"], src), it["url"]), ymd)
            except Exception:
                continue
            if rel and rel not in got:
                got.append(rel)
            if len(got) >= MAX_PER_ARTICLE:
                break
    except Exception as e:
        print("  게시글 사진 실패:", type(e).__name__)
    return got


def run(date):
    p = os.path.join(ROOT, "data", f"{date}.json")
    if not os.path.exists(p):
        return
    d = json.load(open(p, encoding="utf-8"))
    mp = os.path.join(ROOT, "data", f"{date}.images.json")
    m = json.load(open(mp, encoding="utf-8")) if os.path.exists(mp) else {}
    ymd = date.replace("-", "")
    n = 0
    for o in d["orgs"]:
        for it in o["items"]:
            if it["url"] in m and all(os.path.exists(os.path.join(ROOT, "paper", r)) for r in m[it["url"]]):
                continue
            if "공고" in it["title"] and len(it.get("body") or "") < 200:
                continue  # 본문 없는 공고
            got = for_item(it, ymd)
            m[it["url"]] = got
            n += bool(got)
            print(f"{o['name'][:10]} | {it['title'][:30]} → {len(got)}장")
    # 여러 기사에 똑같이 들어간 그림은 기관 로고·슬로건이므로 뺀다
    from collections import Counter
    cnt = Counter(r for v in m.values() for r in set(v))
    for k in m:
        m[k] = [r for r in m[k] if cnt[r] < 2]
    json.dump(m, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"{date}: 사진 확보 {sum(1 for v in m.values() if v)}/{len(m)}건 (이번 {n}건)")


if __name__ == "__main__":
    dates = sys.argv[1:] or sorted((os.path.basename(f)[:10] for f in glob.glob(os.path.join(ROOT, "data", "????-??-??.json"))), reverse=True)[:3]
    for dt in dates:
        run(dt)
