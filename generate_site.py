#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""data/items.json・data/runs.json・universities.json から index.html を作る。
index.html は手で直さない（このスクリプトを直して作り直す）。"""
import os, json, html, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
JST = datetime.timezone(datetime.timedelta(hours=9))


def load(p, default):
    p = os.path.join(HERE, p)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def main():
    unis = load("universities.json", [])
    items = load("data/items.json", [])
    runs = load("data/runs.json", [])
    hidden = set(load("hidden.json", []))
    items = [i for i in items if i["id"] not in hidden]
    items.sort(key=lambda i: (i["found"], i.get("date") or "", i["univ"]), reverse=True)
    last = runs[-1] if runs else None
    data = {
        "items": [{k: i.get(k, "") for k in ("id", "univ", "title", "url", "date", "found", "cat", "summary")} for i in items],
        "unis": [{"name": u["name"], "kind": u["kind"], "page": u.get("page") or u["sources"][0]["url"]} for u in unis],
        "last": last,
    }
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = TEMPLATE.replace("/*DATA*/", blob)
    with open(os.path.join(HERE, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print("index.html を作りました（%d件・%d大学）" % (len(items), len(unis)))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>大学入試 新着情報（2027年度入学）</title>
<style>
:root{
  --bg:#fff; --ink:#2a2a2a; --sub:#5f6368; --line:#dcdfe3; --soft:#f3f5f7;
  --main:#1f4e79; --main-soft:#e6eef6; --accent:#b4441c; --accent-soft:#fbeee8;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:"Helvetica Neue","Segoe UI","Hiragino Sans","Yu Gothic",Meiryo,sans-serif;
  font-size:17px;line-height:1.7}
.wrap{max-width:760px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:26px;line-height:1.35;margin:0 0 4px;color:var(--main);font-weight:700}
.lead{margin:0;color:var(--sub);font-size:15px}
.status{margin:16px 0 0;padding:12px 16px;background:var(--soft);border-radius:6px;font-size:15px}
.status b{font-weight:700}
.filters{margin:24px 0 8px;display:grid;gap:12px}
.cats{display:flex;flex-wrap:wrap;gap:8px}
.cats button{font:inherit;font-size:15px;min-height:44px;padding:0 14px;border:1px solid var(--line);
  background:var(--bg);color:var(--ink);border-radius:6px;cursor:pointer}
.cats button[aria-pressed=true]{background:var(--main);border-color:var(--main);color:#fff;font-weight:700}
select{font:inherit;font-size:16px;min-height:44px;width:100%;padding:0 12px;border:1px solid var(--line);
  border-radius:6px;background:var(--bg);color:var(--ink)}
h2{font-size:20px;margin:40px 0 12px;padding-bottom:6px;border-bottom:2px solid var(--main);color:var(--main)}
h3.day{font-size:16px;margin:28px 0 4px;color:var(--sub);font-weight:700}
h3.day .n{font-weight:400;margin-left:8px}
ul.list{list-style:none;margin:0;padding:0}
ul.list li{padding:14px 0;border-bottom:1px solid var(--line)}
.meta{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:15px}
.univ{font-weight:700}
.tag{font-size:14px;padding:1px 8px;border-radius:4px;background:var(--main-soft);color:var(--main);white-space:nowrap}
.tag.kinkyu{background:var(--accent);color:#fff;font-weight:700}
.tag.gokaku{background:var(--accent-soft);color:var(--accent)}
.pub{color:var(--sub);font-size:14px}
a{color:var(--main)}
a.ttl{display:block;margin-top:4px;font-size:17px;line-height:1.55;text-decoration:underline;text-underline-offset:3px;padding:8px 0;min-height:44px}
.sum{margin:4px 0 0;font-size:15.5px;line-height:1.7}
.empty{padding:20px 0;color:var(--sub)}
.more{font:inherit;font-size:16px;min-height:44px;margin:20px 0 0;padding:0 16px;width:100%;
  border:1px solid var(--line);background:var(--soft);border-radius:6px;color:var(--ink);cursor:pointer}
.unis{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:0 16px;list-style:none;margin:0;padding:0}
.unis a{display:flex;align-items:center;min-height:44px;font-size:16px}
.kind{font-size:15px;font-weight:700;margin:16px 0 0;color:var(--sub)}
.note{margin-top:40px;padding:16px;background:var(--soft);border-radius:6px;font-size:15px}
.note p{margin:0 0 8px}.note p:last-child{margin:0}
</style>
</head>
<body>
<div class="wrap">
  <h1>大学入試 新着情報</h1>
  <p class="lead">2027年度入学（2026年度実施）の入試について、大学の公式サイトに出たお知らせを毎晩まとめています。</p>
  <div class="status" id="status"></div>

  <div class="filters">
    <div class="cats" id="cats" role="group" aria-label="種類でしぼる"></div>
    <select id="univ" aria-label="大学でしぼる"></select>
  </div>

  <div id="list"></div>

  <h2>大学ごとの入試ページ</h2>
  <div id="unis"></div>

  <div class="note">
    <p><b>出願や手続の前に、必ず大学の公式ページと募集要項で確かめてください。</b></p>
    <p>機械で集めているため、見落としや遅れがあります。見出しをタップすると大学の公式ページが開きます。</p>
  </div>
</div>
<script>
const D = /*DATA*/;
const CATS = ["すべて","一般・共テ","合格発表・手続","緊急"];
const TAGCLS = {"緊急":"kinkyu","合格発表・手続":"gokaku"};
let cat = "すべて", univ = "", showAll = false;
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const wd = "日月火水木金土";
function dlabel(s){ const d = new Date(s + "T00:00:00+09:00"); return (d.getMonth()+1) + "月" + d.getDate() + "日（" + wd[d.getDay()] + "）"; }
function short(s){ if(!s) return ""; const p = s.split("-"); return (+p[1]) + "/" + (+p[2]); }

(function status(){
  const el = document.getElementById("status"), L = D.last;
  if(!L){ el.textContent = "まだ巡回していません。"; return; }
  let t = "最終確認 <b>" + dlabel(L.date) + " " + esc(L.at || "") + "</b>　<span style=\"white-space:nowrap\">" + L.checked + "／" + L.total + " 大学を確認</span>";
  if(L.failed && L.failed.length) t += "<br>今回読めなかった大学：" + L.failed.map(esc).join("、") + "（公式ページを直接見てください）";
  el.innerHTML = t;
})();

(function filters(){
  const c = document.getElementById("cats");
  CATS.forEach(n => { const b = document.createElement("button"); b.type = "button"; b.textContent = n;
    b.setAttribute("aria-pressed", n === cat); b.onclick = () => { cat = n; showAll = false;
      c.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x.textContent === cat)); render(); };
    c.appendChild(b); });
  const s = document.getElementById("univ");
  const cnt = {}; D.items.forEach(i => cnt[i.univ] = (cnt[i.univ]||0) + 1);
  s.innerHTML = '<option value="">すべての大学</option>' + D.unis.map(u =>
    '<option value="' + esc(u.name) + '">' + esc(u.name) + (cnt[u.name] ? "（" + cnt[u.name] + "）" : "") + "</option>").join("");
  s.onchange = () => { univ = s.value; showAll = false; render(); };
})();

function render(){
  const el = document.getElementById("list");
  let its = D.items.filter(i => (cat === "すべて" || i.cat === cat) && (!univ || i.univ === univ));
  if(!its.length){ el.innerHTML = '<p class="empty">この条件のお知らせは、まだありません。</p>'; return; }
  const days = [...new Set(its.map(i => i.found))];
  const LIMIT = 7, shown = showAll ? days : days.slice(0, LIMIT);
  let h = "";
  shown.forEach(d => {
    const g = its.filter(i => i.found === d);
    h += '<h3 class="day">' + dlabel(d) + ' に見つけたお知らせ<span class="n">' + g.length + '件</span></h3><ul class="list">';
    g.forEach(i => {
      h += '<li><div class="meta"><span class="univ">' + esc(i.univ) + '</span><span class="tag ' + (TAGCLS[i.cat]||"") + '">' + esc(i.cat) + '</span>'
        + (i.date ? '<span class="pub">大学の掲載日 ' + short(i.date) + '</span>' : '') + '</div>'
        + '<a class="ttl" href="' + esc(i.url) + '" target="_blank" rel="noopener">' + esc(i.title) + '</a>'
        + (i.summary ? '<p class="sum">' + esc(i.summary) + '</p>' : '') + '</li>';
    });
    h += "</ul>";
  });
  if(!showAll && days.length > LIMIT) h += '<button class="more" type="button" id="more">それより前のお知らせも見る</button>';
  el.innerHTML = h;
  const m = document.getElementById("more"); if(m) m.onclick = () => { showAll = true; render(); };
}
render();

(function unis(){
  const el = document.getElementById("unis"); let h = "";
  ["国立","公立","私立"].forEach(k => { const g = D.unis.filter(u => u.kind === k); if(!g.length) return;
    h += '<p class="kind">' + k + '</p><ul class="unis">' + g.map(u =>
      '<li><a href="' + esc(u.page) + '" target="_blank" rel="noopener">' + esc(u.name) + '</a></li>').join("") + "</ul>"; });
  el.innerHTML = h;
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
