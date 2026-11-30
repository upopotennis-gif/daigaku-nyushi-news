#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大学の入試お知らせページを巡回し、前回から増えたリンクを pending.json に出す。

使い方:
  python3 crawl.py            巡回して、新しく増えたものを state/pending.json に書く
  python3 crawl.py --only 立教  名前に「立教」を含む大学だけ（確かめ用。状態は書き換えない）
  python3 crawl.py --publish-auto  pending のうちキーワードに当たるものを、要約なしで data/items.json に載せる
                                   （AIが読めなかった夜の保険）

仕組み:
  ページの中のリンク（見出し＋URL）を全部集め、state/seen.json に無いものを「新着候補」とする。
  初めて見る情報源は、全部を「既に見た」ことにして候補にしない（メニューなどが大量に出るのを防ぐ）。
  ただし日付が読めて直近 SEED_DAYS 日以内のものだけは、最初の中身として候補に入れる。
標準ライブラリだけで動く（クラウドでもそのまま動かすため）。
"""
import sys, os, re, json, html, subprocess, hashlib, datetime, time
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")
JST = datetime.timezone(datetime.timedelta(hours=9))
TODAY = datetime.datetime.now(JST).date()
SEED_DAYS = 10
BULK = 25  # 1つの情報源から一度にこれより多く出たら、作り替えとみなして候補にしない

CATS = [
    ("緊急", r"緊急|重要|変更|訂正|お詫び|中止|延期|追試|振替|障害|不具合|悪天候|大雪|台風|地震|交通|感染|インフルエンザ|注意"),
    ("合格発表・手続", r"合格|合否|入学手続|手続|補欠|繰上|追加合格|入学金|学費|納入"),
    ("一般・共テ", r"一般選抜|一般入試|共通テスト|出願|志願|倍率|受験票|試験場|試験会場|入試日程|募集要項|入学試験要項|選抜要項|個別学力|前期|後期|全学部|統一|Web出願|インターネット出願|受験上|受験生の皆|試験当日|入学者選抜|入試"),
]
SKIP = r"大学院|研究科|博士|修士|編入|社会人|留学生|帰国|オープンキャンパス|進学相談|説明会|公開講座|採用|教員公募|同窓|卒業生|イベント|キャンパスツアー|資料請求|過去問|入試結果|2028|令和10"


def load(p, default):
    p = os.path.join(HERE, p)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def save(p, obj):
    p = os.path.join(HERE, p)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(p + ".tmp", p)


def fetch(url, extra=""):
    cmd = ["curl", "-sL", "--compressed", "--max-time", "30", "-A", UA,
           "-H", "Accept-Language: ja,en;q=0.5", "-w", "\n%{http_code}"]
    if extra:
        import shlex
        cmd += shlex.split(extra)
    cmd.append(url)
    for attempt in range(2):
        r = subprocess.run(cmd, capture_output=True)
        b = r.stdout
        i = b.rfind(b"\n")
        code = b[i + 1:].decode("ascii", "replace").strip()
        body = b[:i]
        if code == "200" and body:
            break
        time.sleep(2)
    m = re.search(rb'charset=["\']?([\w-]+)', body[:4000])
    enc = m.group(1).decode("ascii", "replace") if m else "utf-8"
    try:
        text = body.decode(enc, "replace")
    except LookupError:
        text = body.decode("utf-8", "replace")
    return code, text


def clean(s):
    s = re.sub(r"<(script|style)\b.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


DATE_RE = re.compile(r"(20\d\d)\s*[./年\-]\s*(\d{1,2})\s*[./月\-]\s*(\d{1,2})")
WAREKI_RE = re.compile(r"令和\s*(\d{1,2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})")


SHORT_RE = re.compile(r"(?<!\d)(2\d)\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})(?!\d)")  # 26 .11.12
MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
EN_RE = re.compile(r"\b([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:,?\s*(20\d\d))?\b")


def find_date(s):
    m = DATE_RE.search(s)
    if m:
        y, mo, d = map(int, m.groups())
    elif WAREKI_RE.search(s):
        m = WAREKI_RE.search(s)
        y, mo, d = int(m.group(1)) + 2018, int(m.group(2)), int(m.group(3))
    elif SHORT_RE.search(s):
        m = SHORT_RE.search(s)
        y, mo, d = 2000 + int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = EN_RE.search(s)
        if not m or m.group(1).lower() not in MON:
            return ""
        mo, d = MON[m.group(1).lower()], int(m.group(2))
        if m.group(3):
            y = int(m.group(3))
        else:  # 年なし（NOV 30）：今日より先になるなら前の年
            y = TODAY.year
            try:
                if (datetime.date(y, mo, d) - TODAY).days > 7:
                    y -= 1
            except ValueError:
                return ""
    try:
        return datetime.date(y, mo, d).isoformat()
    except ValueError:
        return ""


def items_html(text, base):
    out = []
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', text, re.S | re.I):
        h = re.search(r'href\s*=\s*["\']([^"\']+)["\']', m.group(1), re.I)
        if not h:
            continue
        href = html.unescape(h.group(1)).strip()
        if href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        title = clean(m.group(2))
        if len(title) < 8:
            continue
        # 日付：リンクの中 → 直前240字 → 直後120字 の順に探す
        date = find_date(title) or find_date(clean(text[max(0, m.start() - 240):m.start()])[-60:]) \
            or find_date(clean(text[m.end():m.end() + 160])[:40])
        out.append({"title": title[:160], "url": urljoin(base, href), "date": date})
    return out


def items_rss(text, base):
    out = []
    for m in re.finditer(r"<(item|entry)\b.*?</\1>", text, re.S | re.I):
        blk = m.group(0)
        t = re.search(r"<title[^>]*>(.*?)</title>", blk, re.S | re.I)
        l = re.search(r"<link[^>]*>(.*?)</link>", blk, re.S | re.I) or re.search(r'<link[^>]*href="([^"]+)"', blk, re.I)
        d = re.search(r"<(pubDate|dc:date|updated|published)[^>]*>(.*?)</\1>", blk, re.S | re.I)
        if not (t and l):
            continue
        title = clean(re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", t.group(1), flags=re.S))
        link = clean(re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", l.group(1), flags=re.S))
        date = ""
        if d:
            ds = d.group(2)
            date = find_date(ds)
            if not date:
                try:
                    from email.utils import parsedate_to_datetime
                    date = parsedate_to_datetime(ds.strip()).astimezone(JST).date().isoformat()
                except Exception:
                    date = ""
        out.append({"title": title[:160], "url": urljoin(base, link), "date": date})
    return out


WHERE = {}


def items_json(text, base, where=None):
    out = []
    WHERE.clear()
    WHERE.update(where or {})
    try:
        data = json.loads(text)
    except Exception:
        return out
    TK = ("title", "post_title", "subject", "headline", "ttl")
    UK = ("url", "link", "href", "permalink", "uri")
    DK = ("date", "display_date", "post_date", "published", "publish_date", "created", "modified", "pubDate", "time", "release_date", "open_date")

    def val(d, keys):
        for k in d:
            if k.lower() in [x.lower() for x in keys]:
                v = d[k]
                if isinstance(v, dict):
                    v = v.get("rendered") or v.get("value") or ""
                if isinstance(v, (str, int)):
                    return str(v)
        return ""

    def walk(o):
        if isinstance(o, dict):
            t, u = val(o, TK), val(o, UK)
            if t and not u and "cms_news_id" in o:
                # 同じCMS（専修・昭和女子・亜細亜）：記事番号からURLを組み立てる
                if str(o.get("link_type", "1")) == "1":
                    u = "/news/nid%08d.html" % int(o["cms_news_id"])
                else:
                    u = next((str(v) for k, v in o.items() if k.startswith("link_type") and isinstance(v, str)
                              and v.startswith(("http", "/"))), "") or ("#nid" + str(o["cms_news_id"]))
            if t and u and all(str(o.get(k)) == str(v) for k, v in WHERE.items()):
                out.append({"title": clean(t)[:160], "url": urljoin(base, u), "date": find_date(val(o, DK))})
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data)
    return out


def norm_url(u):
    p = urlparse(u)
    q = "&".join(x for x in p.query.split("&") if x and not x.startswith("utm_"))
    p = p._replace(query=q)
    return (p.netloc.lower().replace("www.", "") + p.path.rstrip("/") + ("?" + p.query if p.query else ""))


def key_of(it):
    return hashlib.sha1((norm_url(it["url"]) + "|" + re.sub(r"\s+", "", it["title"])).encode("utf-8")).hexdigest()[:16]


def categorize(title):
    if re.search(SKIP, title):
        return ""
    for name, pat in CATS:
        if re.search(pat, title):
            # 「緊急」は語が広いので、入試の文脈の語も要る
            if name == "緊急" and not re.search(r"入試|選抜|試験|出願|受験|合格|手続|要項", title):
                continue
            return name
    return ""


import threading
JLOCK = threading.Lock()


def crawl_one(u):
    res = {"name": u["name"], "ok": [], "ng": [], "items": []}
    for s in u["sources"]:
        fy = TODAY.year if TODAY.month >= 4 else TODAY.year - 1
        url, typ = s["url"].replace("{FY}", str(fy)).replace("{Y}", str(TODAY.year)), s.get("type", "html")
        if url in res["ok"]:
            continue
        try:
            code, text = fetch(url, s.get("curl_extra", ""))
        except Exception as e:
            res["ng"].append({"url": url, "why": str(e)[:80]})
            continue
        if code != "200":
            res["ng"].append({"url": url, "why": "HTTP " + code})
            continue
        if typ == "json":
            with JLOCK:
                its = items_json(text, url, s.get("where"))
        else:
            its = {"rss": items_rss}.get(typ, items_html)(text, url)
        for it in its:
            if it["url"].startswith(url + "#nid") or "#nid" in it["url"]:
                it["url"] = u.get("page", url)
        if len(its) < 3:
            res["ng"].append({"url": url, "why": "見出しが%d件しか読めない" % len(its)})
            continue
        for it in its:
            if "utm_" in it["url"]:
                it["url"] = re.sub(r"[?&]utm_[^#]*", "", it["url"])
            it["src"] = url
        res["ok"].append(url)
        res["items"] += its
    return res


def main():
    args = sys.argv[1:]
    unis = load("universities.json", [])
    if "--publish-auto" in args:
        return publish_auto()
    if "--apply" in args:
        return apply_decisions(args[args.index("--apply") + 1])
    only = args[args.index("--only") + 1] if "--only" in args else None
    if only:
        unis = [u for u in unis if only in u["name"]]
    seen = load("state/seen.json", {})
    pending = load("state/pending.json", [])
    pend_keys = {p["id"] for p in pending}
    pub_keys = {i["id"] for i in load("data/items.json", [])}
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(crawl_one, unis))
    new, failed, bulk = [], [], []
    for r in results:
        name = r["name"]
        st = seen.setdefault(name, {"keys": {}, "sources": []})
        for ng in r["ng"]:
            failed.append({"name": name, **ng})
        by_src = {}
        for it in r["items"]:
            by_src.setdefault(it["src"], []).append(it)
        for src, its in by_src.items():
            first = src not in st["sources"]
            fresh, dup = [], set()
            for it in its:
                k = key_of(it)
                if k in st["keys"] or k in dup:
                    continue
                dup.add(k)
                it["id"] = k
                fresh.append(it)
            if first:
                # 初回：直近の日付つき・入試の語に当たるものだけ最初の中身にする
                cand = [it for it in fresh if it["date"]
                        and (TODAY - datetime.date.fromisoformat(it["date"])).days <= SEED_DAYS
                        and (TODAY - datetime.date.fromisoformat(it["date"])).days >= 0
                        and categorize(it["title"])]
            elif len(fresh) > BULK:
                bulk.append({"name": name, "url": src, "n": len(fresh)})
                cand = []
            else:
                cand = fresh
            for it in fresh:
                st["keys"][it["id"]] = TODAY.isoformat()
            if first:
                st["sources"].append(src)
            for it in cand:
                if it["id"] in pend_keys or it["id"] in pub_keys:
                    continue
                new.append({"id": it["id"], "univ": name, "title": it["title"], "url": it["url"],
                            "date": it["date"], "found": TODAY.isoformat(),
                            "cat_guess": categorize(it["title"]), "src": src})
    print("巡回 %d大学 / 読めなかった情報源 %d / 新着候補 %d / 作り替えらしい %d"
          % (len(unis), len(failed), len(new), len(bulk)))
    for f in failed:
        print("  NG", f["name"], f["why"], f["url"])
    for b in bulk:
        print("  作り替え?", b["name"], b["n"], b["url"])
    for n in new:
        print("  +", n["univ"], n["date"] or "----", "[%s]" % (n["cat_guess"] or "?"), n["title"][:60])
    if only:
        print("（--only は確かめ用。状態は書き換えていません）")
        return
    save("state/seen.json", seen)
    save("state/pending.json", pending + new)
    runs = load("data/runs.json", [])
    by = os.environ.get("CRAWL_BY", "mac")
    runs = [r for r in runs if not (r["date"] == TODAY.isoformat() and r.get("by") == by)]
    runs.append({"date": TODAY.isoformat(), "by": by, "at": datetime.datetime.now(JST).strftime("%H:%M"),
                 "checked": len(unis) - len({f["name"] for f in failed if not any(r["name"] == f["name"] and r["ok"] for r in results)}),
                 "total": len(unis), "candidates": len(new),
                 "failed": sorted({f["name"] for f in failed if not any(r["name"] == f["name"] and r["ok"] for r in results)})})
    save("data/runs.json", runs[-120:])


def tidy(t):
    """見出しから、日付・区分・NEW などの飾りを取る（表示用）。"""
    t = DATE_RE.sub(" ", t)
    t = re.sub(r"\(\s*(?:MON|TUE|WED|THU|FRI|SAT|SUN|月|火|水|木|金|土|日)\s*\)|（[月火水木金土日]）", " ", t) if re.match(r"^\s*[\(（]", t.strip()) else t
    t = re.sub(r"^\s*(?:更新|公開|入試関連|入試情報|入試・入学|お知らせ|入試|重要|NEW|日)\s+", "", t.strip())
    t = re.sub(r"^\s*(?:更新|公開|入試関連|入試情報|入試・入学|お知らせ|入試|重要)\s+", "", t.strip())
    t = re.sub(r"\s+NEW\s*$", "", t)
    return re.sub(r"\s+", " ", t).strip()


def apply_decisions(path):
    """AIが読んで決めた結果を反映する。
    形: [{"id": "...", "keep": true, "cat": "一般・共テ|合格発表・手続|緊急", "title": "整えた見出し", "summary": "1〜2文"}]
    keep:false は載せずに捨てる。ここに無い id は pending に残る。"""
    with open(path, encoding="utf-8") as f:
        dec = {d["id"]: d for d in json.load(f)}
    pending = load("state/pending.json", [])
    items = load("data/items.json", [])
    have = {i["id"] for i in items}
    rest, n, drop = [], 0, 0
    for p in pending:
        d = dec.get(p["id"])
        if not d:
            rest.append(p)
            continue
        if not d.get("keep"):
            drop += 1
            continue
        if d.get("cat") not in ("一般・共テ", "合格発表・手続", "緊急"):
            print("区分が違います:", p["id"], d.get("cat"))
            rest.append(p)
            continue
        if p["id"] not in have:
            items.append({"id": p["id"], "univ": p["univ"], "title": (d.get("title") or tidy(p["title"]))[:120],
                          "url": d.get("url") or p["url"], "date": d.get("date") or p["date"], "found": p["found"],
                          "cat": d["cat"], "summary": (d.get("summary") or "")[:200]})
            n += 1
    save("data/items.json", items)
    save("state/pending.json", rest)
    print("載せた %d 件 / 捨てた %d 件 / 残り %d 件" % (n, drop, len(rest)))


def publish_auto():
    pending = load("state/pending.json", [])
    items = load("data/items.json", [])
    have = {i["id"] for i in items}
    rest = []
    n = 0
    for p in pending:
        if p["cat_guess"] and p["id"] not in have:
            items.append({"id": p["id"], "univ": p["univ"], "title": tidy(p["title"]), "url": p["url"],
                          "date": p["date"], "found": p["found"], "cat": p["cat_guess"], "summary": ""})
            n += 1
        elif not p["cat_guess"]:
            rest.append(p)  # 判断のつかないものは残す
    save("data/items.json", items)
    save("state/pending.json", rest)
    print("要約なしで %d 件を載せました（残り %d 件）" % (n, len(rest)))


if __name__ == "__main__":
    main()
