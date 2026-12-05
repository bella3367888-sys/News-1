"""data/DATE.json (+ data/DATE.drafts.json) → reports/DATE-출입처-보도자료-모음.md 와 웹앱용 site/ 데이터.

사용: python collector/report.py [YYYY-MM-DD]
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
DATE = sys.argv[1] if len(sys.argv) > 1 else datetime.now(KST).strftime("%Y-%m-%d")


def esc(t):
    return (t or "").replace("|", "／").replace("\n", " ").strip()


def load(date):
    d = json.load(open(os.path.join(ROOT, "data", f"{date}.json"), encoding="utf-8"))
    dp = os.path.join(ROOT, "data", f"{date}.drafts.json")
    drafts = json.load(open(dp, encoding="utf-8")) if os.path.exists(dp) else None
    return d, drafts


def markdown(d, drafts):
    orgs = d["orgs"]
    new = [o for o in orgs if o["items"]]
    total = sum(len(o["items"]) for o in orgs)
    none = [o for o in orgs if not o["items"]]
    L = [f"# {d['date']} 출입처 보도자료 모음", "",
         (f"- 원자료: {d['source']} (자반이 수집 · {d['generated_at']})" if d.get("source") else f"- 수집 시각: {d['generated_at']} (공식 게시판 직접 확인, 언론 기사 미사용)"),
         f"- 신규 {len(new)}곳 {total}건 · 신규 없음 {len([o for o in none if o['status'] == '없음'])}곳 · "
         f"접속 실패 {len([o for o in none if o['status'] == '접속 실패'])}곳", ""]

    L += ["## 1부 — 주요 기사 초안", ""]
    if drafts is None:
        L += ["_(기사 초안 작성 대기 중 — 오후 3시 작업에서 채워집니다)_", ""]
    elif not drafts.get("articles"):
        L += ["_오늘은 사건·사고나 시민 실질 도움 정보로 분류할 건이 없습니다._", ""]
    else:
        for i, a in enumerate(drafts["articles"], 1):
            L += [f"### {i}. {a['title']}", ""]
            for sub in a.get("subtitles", []):
                L.append(f"- {sub}")
            L += [""]
            for para in [a.get("lead", "")] + a.get("paragraphs", []):
                if para:
                    L += [para, ""]
            if a.get("quote"):
                L += [a["quote"], ""]
            L += [f"> 출처: {a.get('org', '')} 「{a.get('source_title', '')}」 · 원문 {a.get('source_url', '')}", ""]

    L += ["## 2부 — 당일 신규 전체 목록", ""]
    if not new:
        L += ["_당일 신규 글이 없습니다._", ""]
    for o in new:
        L += [f"### {o['name']} ({len(o['items'])}건)", "", "| 제목 | 부서 | 등록일 | 원문 |", "|---|---|---|---|"]
        for it in o["items"]:
            late = " (전날 오후 등록)" if it.get("late") else ""
            L.append(f"| {esc(it['title'])} | {esc(it.get('dept'))} | {it['date']}{late} | [열기]({it['url']}) |")
        L += [""]

    L += ["## 3부 — 신규 없음 / 확인 불가", "", "| 기관 | 상태 | 게시판 최신 글 날짜 |", "|---|---|---|"]
    for o in none:
        latest = max((b.get("latest") or "" for b in o["boards"]), default="") or "-"
        note = o["status"]
        errs = [b.get("error") for b in o["boards"] if b.get("error")]
        if errs:
            note += f" ({esc(errs[0])[:60]})"
        L.append(f"| {o['name']} | {note} | {latest} |")
    L += ["", "※ champ8@naver.com 수신 메일은 아직 연결 전이라 포함되지 않았습니다." if not d.get("mail") else ""]
    return "\n".join(L).rstrip() + "\n"


def web(d, drafts):
    slim = {"date": d["date"], "generated_at": d["generated_at"], "drafts": (drafts or {}).get("articles"),
            "drafted": drafts is not None, "orgs": []}
    for o in d["orgs"]:
        slim["orgs"].append({
            "name": o["name"], "status": o["status"],
            "latest": max((b.get("latest") or "" for b in o["boards"]), default=""),
            "boards": [{"name": b["name"], "url": b["url"], "status": b["status"]} for b in o["boards"]],
            "items": [{"title": it["title"], "dept": it.get("dept", ""), "date": it["date"], "url": it["url"],
                       "board": it.get("board", ""), "late": it.get("late", False),
                       "body": (it.get("body") or "")[:1500],
                       "files": [{"name": a["name"], "url": a["url"]} for a in it.get("attachments", [])
                                 if not a["url"].endswith("AttachDownload")]}
                      for it in o["items"]]})
    return slim


def main():
    d, drafts = load(DATE)
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    md = os.path.join(ROOT, "reports", f"{DATE}-출입처-보도자료-모음.md")
    open(md, "w", encoding="utf-8").write(markdown(d, drafts))
    sd = os.path.join(ROOT, "site", "d")
    os.makedirs(sd, exist_ok=True)
    json.dump(web(d, drafts), open(os.path.join(sd, f"{DATE}.json"), "w", encoding="utf-8"), ensure_ascii=False)
    days = sorted((f[:-5] for f in os.listdir(sd) if f.endswith(".json")), reverse=True)
    json.dump(days, open(os.path.join(ROOT, "site", "days.json"), "w", encoding="utf-8"))
    print("wrote", md)
    # 신문 사이트(paper/) 데이터도 함께 갱신
    import paper
    paper.main()


if __name__ == "__main__":
    main()
