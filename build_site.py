#!/usr/bin/env python3
"""無人機商機新聞網（web32.subsidyking.tw）靜態頁產生器。
讀 news_db.json，輸出 index.html、news.json、robots.txt、sitemap.xml、llms.txt、favicon.svg、CNAME、.nojekyll。"""
import json, os, html, datetime as dt, collections
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
HOST = "web32.subsidyking.tw"
BASE = f"https://{HOST}/"
SITE = "無人機商機新聞網"
GA = "G-7374EDFKBH"
NOW = dt.datetime.now(ZoneInfo("Asia/Taipei"))

CATS = [
    ("industry", "產業與市場商機", "廠商動態、融資併購、供應鏈、法規政策、軍用與商用市場"),
    ("application", "多元應用", "農業植保、物流配送、防災救災、巡檢、測繪與智慧城市"),
    ("education", "教育與培訓", "考照、校園課程、產學合作、競賽與人才培育"),
    ("global", "國際焦點與前瞻技術", "歐美日韓與全球動態、AI 自主飛行、反制系統、低空經濟"),
]
CATNAME = {k: n for k, n, _ in CATS}

db = json.load(open("news_db.json", encoding="utf-8"))
items = sorted(db.values(), key=lambda v: v["published"], reverse=True)
for v in items:
    v["category_name"] = CATNAME.get(v["category"], "產業與市場商機")
counts = collections.Counter(v["category"] for v in items)
langs = collections.Counter(v["lang"] for v in items)
sources = collections.Counter(v["source"] for v in items)
latest = items[0]["date"] if items else NOW.strftime("%Y-%m-%d")
updated = NOW.strftime("%Y/%m/%d %H:%M")

public = [{k: v.get(k) for k in ("id", "url", "title_zh", "title_orig", "summary_zh", "source", "lang", "region", "category", "category_name", "date", "published", "translated", "also")} for v in items]
json.dump({"site": SITE, "updated": NOW.isoformat(timespec="minutes"), "count": len(public), "items": public},
          open("news.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

def e(s):
    return html.escape(str(s or ""), quote=True)

def card(v, featured=False):
    orig = ""
    if v.get("translated") and v.get("title_orig"):
        orig = f'<p class="orig"><span>原文</span>{e(v["title_orig"])}</p>'
    also = ""
    if v.get("also"):
        links = "、".join(f'<a href="{e(a["url"])}" target="_blank" rel="noopener">{e(a["source"])}</a>' for a in v["also"][:4])
        also = f'<p class="also">其他報導：{links}</p>'
    lang = "外語譯中" if v.get("translated") else "中文"
    cls = "card featured" if featured else "card"
    return f'''<article class="{cls}" data-cat="{e(v["category"])}" data-lang="{e(v["lang"])}" data-source="{e(v["source"])}">
  <div class="meta"><span class="tag tag-{e(v["category"])}">{e(v["category_name"])}</span><span class="pill">{e(v["region"])}</span><span class="pill">{lang}</span><time datetime="{e(v["date"])}">{e(v["date"].replace("-", "/"))}</time></div>
  <h3><a href="{e(v["url"])}" target="_blank" rel="noopener">{e(v["title_zh"])}</a></h3>
  {orig}
  <p class="sum">{e(v["summary_zh"])}</p>
  {also}
  <div class="foot"><span class="src">來源：{e(v["source"])}</span><a class="read" href="{e(v["url"])}" target="_blank" rel="noopener">閱讀原文 ↗</a></div>
</article>'''

top = items[:1]
rest = items[1:]
side = items[1:4]
featured_html = ""
if top:
    featured_html = '<section class="hero-news" aria-label="精選頭條"><div class="lead">' + card(top[0], True) + '</div><div class="side">' + "".join(card(v) for v in side) + "</div></section>"
cards_html = "\n".join(card(v) for v in items)

cat_buttons = '<button class="chip active" data-filter="cat" data-value="all">全部 <b>' + str(len(items)) + "</b></button>" + "".join(
    f'<button class="chip" data-filter="cat" data-value="{k}">{n} <b>{counts.get(k, 0)}</b></button>' for k, n, _ in CATS)
source_opts = "".join(f'<option value="{e(s)}">{e(s)}（{n}）</option>' for s, n in sources.most_common())
cat_intro = "".join(f'<div class="catbox"><h3>{n}</h3><p>{d}</p><span>{counts.get(k, 0)} 則</span></div>' for k, n, d in CATS)

desc = f"每日彙整全球與台灣無人機產業商機、多元應用、教育培訓與前瞻技術新聞，外語新聞提供繁體中文標題與摘要，附原文連結。目前收錄 {len(items)} 則。"

ld = {
    "@context": "https://schema.org", "@type": "CollectionPage", "name": SITE, "url": BASE,
    "description": desc, "inLanguage": "zh-Hant", "dateModified": NOW.isoformat(timespec="minutes"),
    "publisher": {"@type": "Organization", "name": "仁禾資訊管理"},
    "mainEntity": {"@type": "ItemList", "numberOfItems": len(items), "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "url": v["url"], "name": v["title_zh"]} for i, v in enumerate(items[:30])]},
}

page = f'''<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{SITE}｜全球無人機產業、應用、教育與商機新聞</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{BASE}">
<meta property="og:type" content="website">
<meta property="og:title" content="{SITE}｜全球無人機產業、應用、教育與商機新聞">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{BASE}">
<meta property="og:locale" content="zh_TW">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{SITE}｜全球無人機產業、應用、教育與商機新聞">
<meta name="twitter:description" content="{e(desc)}">
<meta name="theme-color" content="#0b2545">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/json" href="news.json" title="{SITE} 新聞資料">
<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id={GA}"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag('js',new Date());gtag('config','{GA}');</script>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>
:root{{--navy:#0b2545;--blue:#1358a8;--sky:#e8f1fb;--ink:#1d2733;--muted:#5b6b7c;--line:#dde5ee;--bg:#f5f7fa;--card:#fff;--accent:#f0a500;
--c-industry:#1358a8;--c-application:#0f7b6c;--c-education:#b45309;--c-global:#6d28d9;}}
*{{box-sizing:border-box}}
html,body{{margin:0;padding:0;max-width:100%;overflow-x:hidden}}
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans TC","PingFang TC","Microsoft JhengHei",sans-serif;background:var(--bg);color:var(--ink);line-height:1.65}}
a{{color:var(--blue);text-decoration:none}}
a:hover{{text-decoration:underline}}
.wrap{{max-width:1180px;margin:0 auto;padding:0 18px}}
header.top{{background:linear-gradient(135deg,#0b2545 0%,#123f73 60%,#1358a8 100%);color:#fff}}
.topbar{{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:18px 0 10px;flex-wrap:wrap}}
.brand{{display:flex;align-items:center;gap:12px;color:#fff}}
.brand img{{width:44px;height:44px}}
.brand h1{{font-size:1.7rem;margin:0;letter-spacing:.04em}}
.brand p{{margin:0;font-size:.92rem;opacity:.85}}
.cross{{display:flex;gap:8px;flex-wrap:wrap}}
.cross a{{color:#fff;border:1px solid rgba(255,255,255,.45);border-radius:999px;padding:6px 14px;font-size:.9rem}}
.cross a:hover{{background:rgba(255,255,255,.14);text-decoration:none}}
.stats{{display:flex;gap:18px;flex-wrap:wrap;padding:6px 0 20px;font-size:.92rem;opacity:.95}}
.stats b{{font-size:1.15rem;margin-right:3px}}
main{{padding:22px 0 10px}}
h2.sec{{font-size:1.25rem;margin:26px 0 12px;display:flex;align-items:center;gap:8px}}
h2.sec::before{{content:"";width:5px;height:1.1em;background:var(--accent);border-radius:3px}}
.hero-news{{display:grid;grid-template-columns:1.35fr 1fr;gap:16px}}
.side{{display:grid;gap:12px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;box-shadow:0 1px 2px rgba(11,37,69,.04);min-width:0}}
.card.featured{{padding:22px 24px;border-top:4px solid var(--accent)}}
.card h3{{margin:8px 0 6px;font-size:1.08rem;line-height:1.45}}
.card.featured h3{{font-size:1.55rem}}
.card h3 a{{color:var(--ink)}}
.card h3 a:hover{{color:var(--blue)}}
.meta{{display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:.8rem;color:var(--muted)}}
.tag{{color:#fff;border-radius:6px;padding:1px 8px;font-weight:600}}
.tag-industry{{background:var(--c-industry)}}.tag-application{{background:var(--c-application)}}.tag-education{{background:var(--c-education)}}.tag-global{{background:var(--c-global)}}
.pill{{border:1px solid var(--line);border-radius:6px;padding:0 7px;background:#fafbfd}}
.orig{{margin:2px 0 6px;font-size:.86rem;color:var(--muted)}}
.orig span{{display:inline-block;border:1px solid var(--line);border-radius:4px;padding:0 5px;margin-right:6px;font-size:.75rem}}
.sum{{margin:6px 0;font-size:.96rem}}
.also{{margin:4px 0;font-size:.84rem;color:var(--muted)}}
.foot{{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-top:8px;font-size:.86rem;color:var(--muted)}}
.read{{font-weight:600;white-space:nowrap}}
.tools{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:8px 0 16px;position:sticky;top:0;z-index:5}}
.chips{{display:flex;gap:8px;flex-wrap:wrap}}
.chip{{border:1px solid var(--line);background:#f7f9fc;border-radius:999px;padding:6px 13px;font-size:.92rem;cursor:pointer;color:var(--ink)}}
.chip.active{{background:var(--navy);border-color:var(--navy);color:#fff}}
.chip b{{font-weight:600;opacity:.8;margin-left:2px}}
.row{{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px}}
.row input,.row select{{border:1px solid var(--line);border-radius:10px;padding:8px 12px;font-size:.95rem;background:#fff;color:var(--ink);min-width:0;max-width:100%}}
.row input{{flex:1 1 260px}}
.count{{margin:10px 0 0;font-size:.88rem;color:var(--muted)}}
.grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}}
.cats{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}}
.catbox{{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px}}
.catbox h3{{margin:0 0 4px;font-size:1rem}}
.catbox p{{margin:0;font-size:.86rem;color:var(--muted)}}
.catbox span{{font-size:.82rem;color:var(--blue);font-weight:600}}
.empty{{display:none;background:#fff;border:1px dashed var(--line);border-radius:12px;padding:24px;text-align:center;color:var(--muted)}}
.about{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-top:26px;font-size:.92rem;color:#33424f}}
.about h2{{font-size:1.05rem;margin:0 0 6px}}
footer{{margin-top:30px;background:var(--navy);color:#dbe6f3;padding:22px 0;font-size:.92rem}}
footer .ad{{line-height:1.7}}
footer .maint{{margin-top:8px;opacity:.85}}
footer a{{color:#fff}}
@media (max-width:900px){{.hero-news{{grid-template-columns:1fr}}.cats{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
@media (max-width:640px){{.grid{{grid-template-columns:1fr}}.brand h1{{font-size:1.4rem}}.card.featured h3{{font-size:1.25rem}}.cats{{grid-template-columns:1fr}}.tools{{position:static}}}}
</style>
</head>
<body>
<header class="top">
  <div class="wrap">
    <div class="topbar">
      <a class="brand" href="./"><img src="favicon.svg" alt=""><div><h1>{SITE}</h1><p>全球無人機產業・應用・教育・前瞻技術新聞，每日更新</p></div></a>
      <nav class="cross" aria-label="相關網站"><a href="https://web31.subsidyking.tw/">智機補助王：AI・無人機・機器人補助與標案</a><a href="https://web31.subsidyking.tw/companies.html">無人機公司分析</a><a href="https://home.subsidyking.tw/">網站總覽</a></nav>
    </div>
    <div class="stats"><span><b>{len(items)}</b>則新聞</span><span><b>{langs.get("zh", 0)}</b>則台灣與中文新聞</span><span><b>{langs.get("en", 0)}</b>則外語新聞（已譯為繁中）</span><span><b>{len(sources)}</b>個媒體來源</span><span>最後更新：{updated}（台北時間）</span></div>
  </div>
</header>
<main class="wrap">
  <h2 class="sec">精選頭條</h2>
  {featured_html}

  <h2 class="sec">四大主題</h2>
  <div class="cats">{cat_intro}</div>

  <h2 class="sec" id="latest">最新新聞</h2>
  <div class="tools">
    <div class="chips" role="group" aria-label="分類篩選">{cat_buttons}</div>
    <div class="row">
      <input id="q" type="search" placeholder="搜尋標題、摘要、來源或原文標題" aria-label="關鍵字搜尋">
      <select id="lang" aria-label="語言篩選"><option value="all">全部語言</option><option value="zh">中文新聞（台灣）</option><option value="en">外語新聞（已譯中文）</option></select>
      <select id="source" aria-label="來源篩選"><option value="all">全部來源</option>{source_opts}</select>
      <select id="sort" aria-label="排序"><option value="new">最新優先</option><option value="old">較早優先</option></select>
    </div>
    <p class="count" id="count" aria-live="polite"></p>
  </div>
  <div class="grid" id="list">
{cards_html}
  </div>
  <p class="empty" id="empty">找不到符合條件的新聞，請換個關鍵字或清除篩選。</p>

  <section class="about">
    <h2>關於本站</h2>
    <p>本站每日收集全球與台灣的無人機新聞，涵蓋產業與市場商機、多元應用、教育與培訓、國際焦點與前瞻技術四大主題。外語新聞的標題與摘要由系統整理翻譯為繁體中文，並保留原文標題與原文連結，內容以原始報導為準。同一事件的多家報導會合併為一則，並列出其他報導來源。想找無人機相關的政府補助與標案，請參考 <a href="https://web31.subsidyking.tw/">智機補助王</a>。</p>
  </section>
</main>
<footer>
  <div class="wrap">
    <div class="ad">仁禾資訊管理<br><a href="mailto:tommyliu2009@gmail.com">tommyliu2009@gmail.com</a><br>Line 帳號: tommyliu2009</div>
    <div class="maint">維護：仁禾資訊管理</div>
  </div>
</footer>
<script>
(function(){{
  var list=document.getElementById('list');
  var cards=[].slice.call(list.querySelectorAll('.card'));
  var state={{cat:'all',lang:'all',source:'all',q:'',sort:'new'}};
  var q=document.getElementById('q'), lang=document.getElementById('lang'), source=document.getElementById('source'), sort=document.getElementById('sort');
  function apply(){{
    var n=0;
    cards.forEach(function(c){{
      var ok=(state.cat==='all'||c.dataset.cat===state.cat)&&(state.lang==='all'||c.dataset.lang===state.lang)&&(state.source==='all'||c.dataset.source===state.source);
      if(ok&&state.q){{ok=c.textContent.toLowerCase().indexOf(state.q)!==-1;}}
      c.style.display=ok?'':'none';
      if(ok)n++;
    }});
    document.getElementById('count').textContent='顯示 '+n+' 則新聞';
    document.getElementById('empty').style.display=n?'none':'block';
  }}
  document.querySelectorAll('.chip').forEach(function(b){{
    b.addEventListener('click',function(){{
      document.querySelectorAll('.chip').forEach(function(x){{x.classList.remove('active');}});
      b.classList.add('active');state.cat=b.dataset.value;apply();
    }});
  }});
  q.addEventListener('input',function(){{state.q=q.value.trim().toLowerCase();apply();}});
  lang.addEventListener('change',function(){{state.lang=lang.value;apply();}});
  source.addEventListener('change',function(){{state.source=source.value;apply();}});
  sort.addEventListener('change',function(){{
    var arr=cards.slice();
    if(sort.value==='old')arr.reverse();
    arr.forEach(function(c){{list.appendChild(c);}});
  }});
  apply();
}})();
</script>
</body>
</html>
'''
open("index.html", "w", encoding="utf-8").write(page)

open("robots.txt", "w", encoding="utf-8").write(f"User-agent: *\nAllow: /\n\nSitemap: {BASE}sitemap.xml\n")
open("sitemap.xml", "w", encoding="utf-8").write(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    f'  <url><loc>{BASE}</loc><lastmod>{latest}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>\n'
    f'  <url><loc>{BASE}news.json</loc><lastmod>{latest}</lastmod><changefreq>daily</changefreq><priority>0.5</priority></url>\n'
    '</urlset>\n')

lines = [f"# {SITE}", "", f"> {desc}", "", f"- 網址：{BASE}", "- 維護：仁禾資訊管理", f"- 最後更新：{updated}（台北時間）", f"- 最新新聞日期：{latest}", "",
         "## 主題分類", ""]
for k, n, d in CATS:
    lines.append(f"- {n}（{counts.get(k, 0)} 則）：{d}")
lines += ["", "## 資料", "", f"- [新聞資料 news.json]({BASE}news.json)：全部收錄新聞的中文標題、中文摘要、原文標題、來源、日期、分類與原文連結。",
          "- 外語新聞的標題與摘要已整理翻譯為繁體中文，並保留原文標題。", "", "## 最新新聞", ""]
for v in items[:20]:
    lines.append(f"- {v['date']}｜{v['category_name']}｜{v['title_zh']}（{v['source']}）")
lines += ["", "## 相關網站", "", "- [智機補助王｜AI・無人機・機器人政府補助與標案網](https://web31.subsidyking.tw/)",
          "- [無人機公司分析（2020–2026）](https://web31.subsidyking.tw/companies.html)", "- [網站總覽](https://home.subsidyking.tw/)", ""]
open("llms.txt", "w", encoding="utf-8").write("\n".join(lines))

open("favicon.svg", "w", encoding="utf-8").write('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#0b2545"/><g stroke="#ffffff" stroke-width="3" stroke-linecap="round"><path d="M20 22 44 42M44 22 20 42"/><circle cx="16" cy="18" r="7" fill="#f0a500" stroke="#f0a500"/><circle cx="48" cy="18" r="7" fill="#f0a500" stroke="#f0a500"/><circle cx="16" cy="46" r="7" fill="#f0a500" stroke="#f0a500"/><circle cx="48" cy="46" r="7" fill="#f0a500" stroke="#f0a500"/></g><rect x="26" y="26" width="12" height="12" rx="3" fill="#ffffff"/></svg>''')
open("CNAME", "w", encoding="utf-8").write(HOST + "\n")
open(".nojekyll", "w").write("")
print(f"已產生網站：{len(items)} 則；分類 {dict(counts)}；語言 {dict(langs)}；來源 {len(sources)}")
