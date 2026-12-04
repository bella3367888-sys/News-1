"""출입처 19곳 공식 게시판에서 당일 신규 글을 직접 수집한다.

결과: data/YYYY-MM-DD.json  (기관별 상태 + 글 목록 + 본문 + 첨부 텍스트)
언론사 기사는 수집하지 않는다. 대상은 sources.json 의 관공서 공식 게시판뿐이다.
"""
import io
import json
import os
import re
import sys
import time
import urllib.parse
import zipfile
import zlib
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

requests.packages.urllib3.disable_warnings()
KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
TODAY = os.environ.get("TARGET_DATE") or NOW.strftime("%Y-%m-%d")
T = datetime.strptime(TODAY, "%Y-%m-%d")
YESTERDAY = (T - timedelta(days=1)).strftime("%Y-%m-%d")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})


def get(url, **kw):
    last = None
    for i in range(3):
        try:
            r = S.get(url, timeout=30, verify=False, **kw)
            if r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}")
            if r.encoding in (None, "ISO-8859-1") and "html" in r.headers.get("content-type", ""):
                r.encoding = r.apparent_encoding
            return r
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 + 3 * i)
    raise last


# ---------- 날짜 ----------
DATE_RES = [
    (re.compile(r"(20\d\d)\s*[-./]\s*(\d{1,2})\s*[-./]\s*(\d{1,2})"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(r"(?<!\d)(\d\d)\.(\d\d)\.(\d\d)(?!\d)"), lambda m: (2000 + int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(r"(?<!\d)(\d\d)-(\d\d) \d\d:\d\d"), lambda m: (T.year, int(m[1]), int(m[2]))),
]


def find_date(text):
    for rx, f in DATE_RES:
        for m in rx.finditer(text):
            try:
                y, mo, d = f(m)
                dt = datetime(y, mo, d)
                if abs((dt - T).days) < 4000:
                    return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue
    return None


def clean(t):
    return " ".join((t or "").split())


SKIP_CELL = re.compile(r"^(공지|새로운글|새글|new|top|파일|첨부|첨부파일|첨부파일 있음|빠른보기|\d[\d,]*|N|\[.*\])$", re.I)
DEPT_HINT = re.compile(r"(과|실|팀|국|소|센터|담당관|읍|면|동|계|원|사무소|본부|지청|운영자|관리자)$")


# ---------- 목록 파서 ----------
def rows_generic(html, base, board):
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for row in soup.find_all(["tr", "li"]):
        if row.find(["tr", "li"]):
            continue
        text = clean(row.get_text(" ", strip=True))
        if len(text) > 500:
            continue
        date = find_date(text)
        if not date:
            continue
        a = None
        for cand in row.find_all("a"):
            t = clean(cand.get_text(" ", strip=True))
            if len(t) >= 4:
                a = cand
                break
        if a is None:
            continue
        title = clean(a.get("title") or "") or clean(a.get_text(" ", strip=True))
        title = re.sub(r"\s*(에 대한 글내용 보기\.?|새로운글|새글|새창열림)\s*$", "", title)
        title = clean(re.sub(r"^\[(기타|공고|안내|공지사항)\]\s*", "", title))
        href = a.get("href") or ""
        onclick = a.get("onclick") or ""
        url = None
        if board.get("parser") == "spo" or "doBbsContentView" in href:
            m = re.search(r"doBbsContentView\('(\d+)'", href + onclick)
            if m and board.get("view"):
                url = board["view"].format(id=m[1])
        elif href and not href.startswith(("javascript", "#")):
            url = urllib.parse.urljoin(base, href)
        if not url:
            m = re.search(r"'(\d{6,})'", onclick + href)
            url = base if not m else urllib.parse.urljoin(base, f"view.do?bbs_seq={m[1]}")
        cells = [clean(c.get_text(" ", strip=True)) for c in row.find_all(["td", "dd", "span"], recursive=True)]
        dept = ""
        for c in cells:
            if not c or c == title or len(c) > 20 or find_date(c) or SKIP_CELL.match(c) or c in title:
                continue
            if DEPT_HINT.search(c):
                dept = c
                break
            if not dept and re.search(r"[가-힣]", c):
                dept = c
        out.append({"title": title, "dept": dept, "date": date, "url": url, "notice": text.startswith("공지")})
    return out


def rows_mokpo(html, base, board):
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for it in soup.select("div.item"):
        a = it.select_one("a.item_cont[href]")
        h = it.select_one("h3")
        dd = it.select("dd")
        d = it.select_one("dd.date")
        if not (a and h and d):
            continue
        title = clean(h.get_text(" ", strip=True)).replace("새로운글", "").strip()
        out.append({"title": title, "dept": clean(dd[0].get_text()) if dd else "",
                    "date": find_date(d.get_text()), "url": urllib.parse.urljoin(base, a["href"])})
    return out


def rows_edu(html, base, board):
    soup = BeautifulSoup(html, "html.parser")
    out, seen = [], set()
    for a in soup.find_all("a", href=re.compile(r"articleView\.html\?idxno=\d+")):
        url = urllib.parse.urljoin(base, a["href"])
        title = clean(a.get_text(" ", strip=True))
        if url in seen or len(title) < 5:
            continue
        box, text, date = a, "", None
        for _ in range(4):
            box = box.parent
            if box is None:
                break
            text = clean(box.get_text(" ", strip=True))
            if len(text) > 600:
                break
            date = find_date(text)
            if date:
                break
        if not date:
            continue
        seen.add(url)
        sec = ""
        m = re.search(re.escape(title) + r"\s+(\S+)", text)
        if m:
            sec = m[1]
        out.append({"title": title, "dept": sec, "date": date, "url": url})
    return out


PARSERS = {"mokpo": rows_mokpo, "edu": rows_edu}


# ---------- 본문 · 첨부 ----------
ATT_RX = re.compile(r"(download|filedown|fileDown|FileDown|atchFile|downFile|DownLoad|getFile|fileView|\.hwpx?\b|\.pdf\b)", re.I)
ATT_TXT = re.compile(r"\.(hwpx?|pdf|jpe?g|png|gif|zip|docx?|xlsx?)\b", re.I)


def hwp5_text(data):
    import olefile
    ole = olefile.OleFileIO(io.BytesIO(data))
    hdr = ole.openstream("FileHeader").read()
    flags = int.from_bytes(hdr[36:40], "little")
    if flags & 0x04:
        return "(배포용 암호 HWP — 원문 링크 확인)"
    compressed = flags & 1
    secs = sorted([e for e in ole.listdir() if e[0] == "BodyText"], key=lambda e: int(e[1][7:] or 0))
    out = []
    for e in secs:
        raw = ole.openstream(e).read()
        if compressed:
            raw = zlib.decompress(raw, -15)
        i = 0
        while i + 4 <= len(raw):
            h = int.from_bytes(raw[i:i + 4], "little")
            tag, size = h & 0x3FF, (h >> 20) & 0xFFF
            i += 4
            if size == 0xFFF:
                size = int.from_bytes(raw[i:i + 4], "little")
                i += 4
            if tag == 67:
                buf, j, s = raw[i:i + size], 0, []
                while j + 2 <= len(buf):
                    c = int.from_bytes(buf[j:j + 2], "little")
                    if c in (0, 10, 13) or 24 <= c <= 31:
                        if c in (10, 13):
                            s.append("\n")
                        j += 2
                    elif c < 32:
                        j += 16
                    else:
                        s.append(chr(c))
                        j += 2
                out.append("".join(s))
            i += size
    return "\n".join(out)


def hwpx_text(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    parts = sorted(n for n in z.namelist() if re.match(r"Contents/section\d+\.xml", n))
    out = []
    for n in parts:
        x = z.read(n).decode("utf-8", "ignore")
        x = re.sub(r"</hp:p>", "\n", x)
        out.append(re.sub(r"<[^>]+>", "", x))
    return "\n".join(out)


def pdf_text(data):
    from pdfminer.high_level import extract_text
    return extract_text(io.BytesIO(data))


def att_text(data):
    if data[:4] == b"\xd0\xcf\x11\xe0":
        return "hwp", hwp5_text(data)
    if data[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(data))
        if any(n.startswith("Contents/section") for n in z.namelist()):
            return "hwpx", hwpx_text(data)
        texts = []
        for n in z.namelist()[:8]:
            try:
                kind, t = att_text(z.read(n))
                if t:
                    texts.append(f"[{n.encode('cp437').decode('cp949', 'ignore') if not n.isascii() else n}]\n{t}")
            except Exception:  # noqa: BLE001
                continue
        return "zip", "\n\n".join(texts)
    if data[:4] == b"%PDF":
        return "pdf", pdf_text(data)
    if data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or data[:4] == b"GIF8":
        return "image", ""
    return "unknown", ""


def tidy(t, limit):
    t = re.sub(r"[ \t\u3000]+", " ", t or "")
    t = re.sub(r"\n\s*\n+", "\n", t).strip()
    return t[:limit]


BODY_SELECTORS = [".text_viewbox", "table.boardview", ".b_cont_description", ".b_content", ".BD_table table", ".board_view table",
                  ".brdView .bbsCont", ".brdView", "#article-view-content-div", ".view_cont", ".bbs_view", ".board_view",
                  ".view-content", ".viewCont", ".bd_view", ".tb_contents"]
SKIP_ATT = re.compile(r"(screen_print|/images/www/common/|print\.do|hwpViewer|docViewer)", re.I)


def detail(url):
    r = get(url)
    soup = BeautifulSoup(r.text, "html.parser")
    atts = []
    for a in soup.find_all("a"):
        href = a.get("href") or ""
        txt = clean(a.get_text(" ", strip=True))
        oc = a.get("onclick") or ""
        if not (ATT_RX.search(href) or ATT_TXT.search(txt)):
            continue
        m = re.match(r"javascript:download\('([^']+)','([^']+)'\)", href)
        if m and "scourt" in r.url:
            atts.append({"name": m[2], "url": "https://file.scourt.go.kr//AttachDownload",
                         "post": {"file": m[1], "path": "003", "downFile": m[2]}})
            continue
        if href.startswith("javascript") or href in ("", "#") or SKIP_ATT.search(href):
            continue
        u = urllib.parse.urljoin(r.url, href)
        if u not in [x["url"] for x in atts] and not re.search(r"(viewer|preview|미리보기|바로보기)", txt + href, re.I):
            atts.append({"name": txt[:120] or os.path.basename(urllib.parse.urlparse(u).path), "url": u})
    full = ""
    og = soup.find("meta", attrs={"property": "og:title"})
    if og and og.get("content"):
        full = clean(og["content"])
    elif soup.title:
        full = clean(re.split(r"\s[<|>-]\s", soup.title.get_text())[0])
    for s in soup(["script", "style", "noscript"]):
        s.decompose()
    body = ""
    for sel in BODY_SELECTORS:
        el = soup.select_one(sel)
        if el and len(el.get_text(strip=True)) > 40:
            body = el.get_text("\n", strip=True)
            break
    for s in soup(["header", "footer", "nav", "form"]):
        s.decompose()
    try:
        if body:
            raise StopIteration
        import trafilatura
        body = trafilatura.extract(str(soup), include_comments=False, include_tables=True, favor_recall=True) or ""
    except Exception:  # noqa: BLE001
        pass
    if len(body) < 80:
        best = max(soup.find_all(["div", "td", "article", "section"]),
                   key=lambda e: len(e.get_text(strip=True)) - 3 * sum(len(x.get_text(strip=True)) for x in e.find_all("a")),
                   default=None)
        body = best.get_text("\n", strip=True) if best else ""
    def rank(a):
        n = a["name"].lower()
        return 0 if re.search(r"\.(hwpx?|pdf)", n) else 1 if re.search(r"(zip|전체)", n) else 3 if re.search(r"\.(jpe?g|png|gif)", n) else 2
    atts.sort(key=rank)
    for att in atts[:4]:
        try:
            if att.get("post"):
                ar = S.post(att["url"], data=att.pop("post"), timeout=40, verify=False, headers={"Referer": r.url})
            else:
                ar = get(att["url"], headers={"Referer": r.url})
            data = ar.content
            if len(data) > 25_000_000:
                att["type"], att["text"] = "large", ""
                continue
            att["type"], txt = att_text(data)
            att["text"] = tidy(txt, 12000)
        except Exception as e:  # noqa: BLE001
            att["type"], att["text"], att["error"] = "error", "", f"{type(e).__name__}: {str(e)[:100]}"
    return tidy(body, 8000), atts[:6], full


# ---------- 메인 ----------
def previous_urls():
    p = os.path.join(DATA, f"{YESTERDAY}.json")
    if not os.path.exists(p):
        return None
    d = json.load(open(p, encoding="utf-8"))
    return {it["url"] for o in d["orgs"] for it in o["items"]}


def main():
    sources = json.load(open(os.path.join(ROOT, "collector", "sources.json"), encoding="utf-8"))
    prev = previous_urls()
    cache = {}
    result = {"date": TODAY, "generated_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "orgs": []}
    only_domestic = os.environ.get("ONLY_DOMESTIC") == "1"
    out_path = os.path.join(DATA, f"{TODAY}.json")
    kept = {}
    if os.path.exists(out_path):  # 국내 PC에서 먼저 받아 둔 화순·장성·강진 결과는 보존한다
        for o in json.load(open(out_path, encoding="utf-8")).get("orgs", []):
            if o.get("via") == "domestic":
                kept[o["name"]] = o
    for src in sources:
        if only_domestic and not src.get("domestic_only"):
            continue
        if src.get("domestic_only") and not only_domestic:
            if src["org"] in kept:
                result["orgs"].append(kept[src["org"]])
                print(f"보존  {src['org']}: 국내 PC 수집분 {len(kept[src['org']]['items'])}건")
            else:
                result["orgs"].append({"name": src["org"], "status": "국내 IP 필요", "items": [],
                                       "boards": [{"name": b["name"], "url": b["url"], "status": "skip",
                                                   "error": "클라우드 IP 차단(WAF) — 국내 PC 수집 또는 메일 수신 대상"} for b in src["boards"]]})
                print(f"건너뜀 {src['org']}: 국내 IP 필요")
            continue
        org = {"name": src["org"], "boards": [], "items": []}
        if src.get("domestic_only"):
            org["via"] = "domestic"
        for b in src["boards"]:
            binfo = {"name": b["name"], "url": b["url"]}
            try:
                if b["url"] not in cache:
                    r = get(b["url"])
                    cache[b["url"]] = (r.status_code, r.text, r.url)
                code, html, final = cache[b["url"]]
                if code >= 400:
                    raise requests.HTTPError(f"HTTP {code}")
                rows = PARSERS.get(b.get("parser"), rows_generic)(html, final, b)
                binfo["rows_seen"] = len(rows)
                binfo["latest"] = max((x["date"] for x in rows), default=None)
                binfo["status"] = "ok" if rows else "parse_empty"
            except Exception as e:  # noqa: BLE001
                binfo["status"], binfo["error"], rows = "fail", f"{type(e).__name__}: {str(e)[:150]}", []
            for x in rows:
                if b.get("include_title") and not re.search(b["include_title"], x["title"]):
                    continue
                if b.get("exclude_title") and re.search(b["exclude_title"], x["title"]):
                    continue
                if b.get("include_dept") and not re.fullmatch(b["include_dept"], x.get("dept", "")):
                    continue
                late = x["date"] == YESTERDAY and prev is not None and x["url"] not in prev
                if x["date"] != TODAY and not late:
                    continue
                if any(it["url"] == x["url"] for it in org["items"]):
                    continue
                x["board"] = b["name"]
                x["late"] = late
                org["items"].append(x)
            org["boards"].append(binfo)
        for it in org["items"]:
            try:
                it["body"], it["attachments"], full = detail(it["url"])
                short = re.sub(r"\s*(\.\.\.?|…)$", "", it["title"])
                if short != it["title"]:
                    cands = [full] + [ln.strip(" |") for ln in it["body"].split("\n")]
                    for c in cands:
                        if c.startswith(short[:12]) and len(c) > len(short) and len(c) < 200:
                            it["title"] = re.split(r"\.\.|[\"“]", c[len(short) - 2:], maxsplit=1)[0].join([c[:len(short) - 2], ""]).strip()
                            break
            except Exception as e:  # noqa: BLE001
                it["body"], it["attachments"], it["detail_error"] = "", [], f"{type(e).__name__}: {str(e)[:120]}"
            it.pop("notice", None)
        if not src["boards"]:
            org["status"] = "미설정"
        elif org["items"]:
            org["status"] = "신규"
        elif all(b["status"] == "fail" for b in org["boards"]):
            org["status"] = "접속 실패"
        else:
            org["status"] = "없음"
        result["orgs"].append(org)
        print(f"{org['status']:5} {org['name']}: {len(org['items'])}건 | " +
              ", ".join(f"{b['name']}={b['status']}({b.get('rows_seen', 0)}, 최신 {b.get('latest')})" for b in org["boards"]))
    os.makedirs(DATA, exist_ok=True)
    out = out_path
    if only_domestic and os.path.exists(out):  # 기존 결과에 국내 수집분만 바꿔 끼운다
        base = json.load(open(out, encoding="utf-8"))
        names = {o["name"] for o in result["orgs"]}
        base["orgs"] = [o for o in base["orgs"] if o["name"] not in names] + result["orgs"]
        result = base
    json.dump(result, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", out)


if __name__ == "__main__":
    main()
