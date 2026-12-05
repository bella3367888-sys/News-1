"""paper/ 사이트를 한 파일짜리 미리보기(/home/claude/preview/index.html)로 묶는다.
데이터와 사진(작게 줄여 data: URI)을 모두 안에 넣어, 외부 파일 없이 열리게 한다.

사용: python3 collector/preview.py [출력경로]
"""
import base64
import io
import json
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/preview/index.html"

data = json.load(open(os.path.join(ROOT, "paper", "data", "paper.json"), encoding="utf-8"))
# 미리보기 페이지는 한 파일 16MB 한도가 있어 최근 2일치 기사만 싣는다(공개 사이트는 30일치)
_days = sorted({a["date"] for a in data["articles"]}, reverse=True)[:2]
data["articles"] = [a for a in data["articles"] if a["date"] in _days]
cache = {}
for a in data["articles"]:
    uris = []
    for rel in a.get("images", [])[:1 if a is not data["articles"][0] else 2]:
        if rel not in cache:
            im = Image.open(os.path.join(ROOT, "paper", rel)).convert("RGB")
            w, h = im.size
            if w > 720:
                im = im.resize((720, round(h * 720 / w)), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=68, optimize=True)
            cache[rel] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        uris.append(cache[rel])
    a["images"] = uris
html = open(os.path.join(ROOT, "paper", "index.html"), encoding="utf-8").read()
blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
html = html.replace("<!--DATA-->", "<script>window.PAPER_DATA=" + blob + ";</script>", 1)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w", encoding="utf-8").write(html)
print("preview:", OUT, f"{len(html)//1024}KB, 사진 {len(cache)}장")
