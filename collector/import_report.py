"""자반이가 올린 reports/D-전남전체-보도자료-모음.md 를 data/D.json(수집기와 같은 형식)으로 바꾼다.

깃허브 수집기를 끈 뒤(2026-12-05) 신문 '기사화 대기' 목록, 데스크 웹앱(/desk), 마감 보고는
모두 이 파일에서 만든 data/D.json 을 쓴다.

사용: python collector/import_report.py [D ...]   (날짜를 안 주면 최근 7일치 모음 파일 전부)
"""
import glob
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
URL_RX = re.compile(r"https?://[^\s)|>\]]+")
HEAD_RX = re.compile(r"^(#{1,4})\s+(.*)$")


def report_path(date):
    return os.path.join(ROOT, "reports", f"{date}-전남전체-보도자료-모음.md")


def clean_url(u):
    return u.rstrip(".,;'\"")


def sections(lines):
    """제목(#~####) 단위로 자른다: [(level, heading, part, body_lines)]"""
    out, cur, part = [], None, ""
    for ln in lines:
        m = HEAD_RX.match(ln)
        if m:
            level, head = len(m.group(1)), m.group(2).strip()
            if level == 1:
                part = head
            cur = [level, head, part, []]
            out.append(cur)
        elif cur is not None:
            cur[3].append(ln)
    return out


def org_name(head):
    # "여수시 (5건)" → "여수시"
    # "영광군 (7건) — 모두 홍보소통담당관" → "영광군"
    return re.split(r"\s*[(（]|\s+[—–-]\s+", head, maxsplit=1)[0].strip()


def parse_table(body_lines):
    rows, header = [], None
    for ln in body_lines:
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        if header is None:
            header = cells
            continue
        rows.append(dict(zip(header, cells)))
    return rows


def body_text(level_head, lines):
    keep = []
    for ln in lines:
        s = ln.strip()
        if not s or s == "---":
            keep.append("")
            continue
        if re.match(r"^(※\s*)?(원문|출처|URL)\s*[:：]", s):
            continue
        if s.startswith("|"):
            continue
        keep.append(re.sub(r"^\*\*(.*)\*\*$", r"\1", s))
    txt = "\n".join(keep)
    return re.sub(r"\n{3,}", "\n\n", txt).strip()


def convert(date):
    path = report_path(date)
    text = open(path, encoding="utf-8").read()
    lines = text.splitlines()
    secs = sections(lines)
    y = date[:4]

    gen = ""
    m = re.search(r"수집 시각\s*[:：]\s*(.+)", text)
    if m:
        gen = m.group(1).strip()

    orgs, order = {}, []

    def org(name):
        if name not in orgs:
            orgs[name] = {"name": name, "status": "신규", "items": [],
                          "boards": [{"name": "보도자료", "url": "", "status": "ok", "latest": ""}]}
            order.append(name)
        return orgs[name]

    # 2부: 기관별 표 → 글 목록
    for level, head, part, body in secs:
        if "2부" not in part or level < 3:
            continue
        rows = parse_table(body)
        if not rows:
            continue
        o = org(org_name(head))
        for r in rows:
            title = r.get("제목", "").strip()
            urls = URL_RX.findall(" ".join(r.values()))
            if not title or not urls:
                continue
            raw_date = r.get("등록일", "").strip()
            md = re.match(r"(\d{1,2})-(\d{1,2})", raw_date)
            d = f"{y}-{int(md.group(1)):02d}-{int(md.group(2)):02d}" if md else date
            o["items"].append({"title": title, "dept": r.get("부서", ""), "date": d,
                               "time": raw_date[len(md.group(0)):].strip() if md else raw_date,
                               "url": clean_url(urls[0]), "board": "보도자료", "late": d < date,
                               "body": "", "body_from": "", "attachments": []})

    by_url = {it["url"]: it for o in orgs.values() for it in o["items"]}

    # 본문: 원문 주소가 하나만 들어 있는 글 단락을 그 글의 본문으로 본다.
    # 1부(자반이 초안)보다 본문 전문 단락을 우선한다.
    for level, head, part, body in secs:
        if level < 2 or any(l.strip().startswith("|---") for l in body):
            continue
        urls = {clean_url(u) for u in URL_RX.findall("\n".join(body))}
        hit = [u for u in urls if u in by_url]
        if len(hit) != 1:
            continue
        it = by_url[hit[0]]
        txt = body_text(head, body)
        if len(txt) < 80:
            continue
        src = "draft" if "1부" in part else "full"
        if it["body_from"] == "full" and src == "draft":
            continue
        if src == it["body_from"] and len(txt) <= len(it["body"]):
            continue
        it["body"], it["body_from"] = txt, src

    # 3부: 신규 없음 / 접속 제한
    for level, head, part, body in secs:
        if "3부" not in part:
            continue
        for r in parse_table(body):
            name, st = r.get("기관", "").strip(), r.get("상태", "")
            if not name or name in orgs and orgs[name]["items"]:
                continue
            if "신규 없음" in st or st.strip() == "없음":
                status = "없음"
            elif re.search(r"접속|차단|제한|실패", st):
                status = "접속 실패"
            else:
                continue
            o = org(name)
            o["status"] = status
            board = URL_RX.findall(r.get("확인한 게시판", ""))
            o["boards"] = [{"name": "보도자료", "url": clean_url(board[0]) if board else "",
                            "status": "ok" if status == "없음" else "fail",
                            "error": r.get("근거·사유", "") if status != "없음" else "",
                            "latest": ""}]

    out = {"date": date, "generated_at": gen or datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
           "source": os.path.relpath(path, ROOT), "orgs": [orgs[n] for n in order]}
    dst = os.path.join(ROOT, "data", f"{date}.json")
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n = sum(len(o["items"]) for o in out["orgs"])
    nb = sum(1 for o in out["orgs"] for it in o["items"] if it["body"])
    print(f"import_report: {date} 기관 {len(out['orgs'])}곳 · 글 {n}건 · 본문 있는 글 {nb}건 → data/{date}.json")
    return out


def recent_dates(days=7):
    today = datetime.now(KST).date()
    found = []
    for p in glob.glob(os.path.join(ROOT, "reports", "????-??-??-전남전체-보도자료-모음.md")):
        d = os.path.basename(p)[:10]
        if (today - datetime.strptime(d, "%Y-%m-%d").date()).days <= days:
            found.append(d)
    return sorted(found)


def collector_made(date):
    """예전 깃허브 수집기가 만든 data/D.json 은 덮어쓰지 않는다(본문·첨부가 더 풍부하다)."""
    p = os.path.join(ROOT, "data", f"{date}.json")
    if not os.path.exists(p):
        return False
    return "source" not in json.load(open(p, encoding="utf-8"))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    force = "--force" in sys.argv
    for d in (args or recent_dates()):
        if not os.path.exists(report_path(d)):
            print(f"import_report: {d} 모음 파일 없음")
        elif collector_made(d) and not force:
            print(f"import_report: {d} 수집기 자료가 있어 건너뜀(--force 로 덮어쓰기)")
        else:
            convert(d)
