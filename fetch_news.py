#!/usr/bin/env python3
"""無人機商機新聞網：抓取全球與台灣無人機新聞 → 過濾去重 → 外語新聞翻譯成繁體中文 → 寫入 news_db.json。

來源：Bing News RSS（台灣繁中與國際英文多組關鍵字）、DroneDJ、DroneLife、sUAS News、Unmanned Airspace、DroneXL 的 RSS，
      Google News RSS（目前若回 503 會記錄並略過，恢復後自動納入）。
翻譯：共用免費模型調度 /workspace/shared-data/multi_ai/router.py（Groq / NVIDIA / Cerebras 免費額度；OpenRouter 僅 :free）。
      已翻譯結果存在 translation_cache.json，同一網址不重翻。
用法：python3 fetch_news.py [--days 45] [--max-translate 80]
"""
import sys, os, re, json, html, time, hashlib, datetime as dt, urllib.parse, email.utils, argparse
from concurrent.futures import ThreadPoolExecutor
import requests, feedparser, trafilatura
from opencc import OpenCC

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
DB = "news_db.json"
CACHE = "translation_cache.json"
STATUS = "source_status.json"
REJECT = "rejected_urls.json"
TZ = dt.timezone(dt.timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"}
CC = OpenCC("s2twp")

ap = argparse.ArgumentParser()
ap.add_argument("--days", type=int, default=45)
ap.add_argument("--max-translate", type=int, default=90)
args = ap.parse_args()
NOW = dt.datetime.now(TZ)
CUTOFF = NOW - dt.timedelta(days=args.days)

def load(p, default):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default

db = load(DB, {})
cache = load(CACHE, {})
rejected = set(load(REJECT, []))
status = {}

# ---------------- 來源 ----------------
ZH_Q = ["無人機", "無人機 產業", "無人機 補助", "無人機 標案", "無人機 農業", "無人機 物流", "無人機 巡檢", "無人機 救災",
        "無人機 課程", "無人機 考照", "無人機 競賽", "無人機 培訓", "無人機 學校", "無人機 法規", "無人機 國防", "無人載具",
        "低空經濟", "反無人機", "無人機 測繪", "無人機 供應鏈", "無人機 商機", "無人機 產學"]
EN_Q = ["drone industry", "commercial drone", "drone delivery", "agricultural drone", "drone inspection", "drone education",
        "drone training", "drone competition students", "counter-drone", "drone regulation FAA", "drone startup funding",
        "drone mapping", "drone rescue", "low altitude economy drone", "autonomous drone AI", "drone Japan", "drone Korea", "drone Europe"]
RSS = {
    "DroneDJ": "https://dronedj.com/feed/",
    "DroneLife": "https://dronelife.com/feed/",
    "sUAS News": "https://www.suasnews.com/feed/",
    "Unmanned Airspace": "https://www.unmannedairspace.info/feed/",
    "DroneXL": "https://dronexl.co/feed/",
}

def get(url, timeout=25):
    return requests.get(url, headers=UA, timeout=timeout)

def pdate(s):
    try:
        d = email.utils.parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d
    except Exception:
        return None

def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return " ".join(html.unescape(s).split())

candidates = []

def add(title, url, published, summary, source, feed, lang_hint=None):
    if not title or not url:
        return
    candidates.append(dict(title=html.unescape(title).strip(), url=url.strip(), published=published,
                           summary=strip_html(summary), source=(source or feed).strip(), feed=feed))

for q in ZH_Q + EN_Q:
    mkt = "zh-TW" if q in ZH_Q else "en-US"
    name = f"Bing News（{'台灣' if mkt == 'zh-TW' else '國際'}）：{q}"
    url = "https://www.bing.com/news/search?q=" + urllib.parse.quote(q) + "&format=rss&setmkt=" + mkt
    try:
        r = get(url)
        f = feedparser.parse(r.content)
        for e in f.entries:
            link = e.get("link", "")
            real = urllib.parse.parse_qs(urllib.parse.urlparse(link).query).get("url", [link])[0]
            add(e.get("title"), real, e.get("published"), e.get("summary"), e.get("news_source"), "Bing News")
        status[name] = {"http": r.status_code, "items": len(f.entries), "ok": r.status_code == 200 and len(f.entries) > 0}
    except Exception as ex:
        status[name] = {"ok": False, "error": type(ex).__name__}

for q, lang in [("無人機", "zh"), ("無人機 課程 OR 無人機 競賽 OR 無人機 培訓", "zh"), ("drone industry", "en"), ("drone delivery OR agricultural drone", "en")]:
    name = f"Google News：{q}"
    loc = "hl=zh-TW&gl=TW&ceid=TW:zh-Hant" if lang == "zh" else "hl=en-US&gl=US&ceid=US:en"
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:14d") + "&" + loc
    try:
        r = get(url)
        f = feedparser.parse(r.content) if r.status_code == 200 else None
        n = 0
        if f:
            for e in f.entries:
                src = (e.get("source") or {}).get("title", "") if isinstance(e.get("source"), dict) else ""
                title = e.get("title", "")
                if src and title.endswith(" - " + src):
                    title = title[: -len(src) - 3]
                link = e.get("link", "")
                if "news.google.com" in link:
                    try:
                        from googlenewsdecoder import gnewsdecoder
                        d = gnewsdecoder(link, interval=1)
                        if d.get("status"):
                            link = d["decoded_url"]
                        else:
                            continue
                    except Exception:
                        continue
                add(title, link, e.get("published"), e.get("summary"), src, "Google News")
                n += 1
        status[name] = {"http": r.status_code, "items": n, "ok": r.status_code == 200}
    except Exception as ex:
        status[name] = {"ok": False, "error": type(ex).__name__}

for name, url in RSS.items():
    try:
        r = get(url)
        f = feedparser.parse(r.content)
        for e in f.entries:
            summ = e.get("summary", "")
            if e.get("content") and len(strip_html(e.content[0].value)) > len(strip_html(summ)):
                summ = e.content[0].value
            add(e.get("title"), e.get("link"), e.get("published"), summ, name, name)
        status[name] = {"http": r.status_code, "items": len(f.entries), "ok": r.status_code == 200 and len(f.entries) > 0}
    except Exception as ex:
        status[name] = {"ok": False, "error": type(ex).__name__}

print("候選", len(candidates), "則；來源成功", sum(1 for v in status.values() if v.get("ok")), "/", len(status))

# ---------------- 過濾 ----------------
DRONE = re.compile(r"無人機|無人飛行|無人航空|無人直升機|無人直昇機|空拍機|drone|\bUAVs?\b|\bUAS\b|unmanned aerial|uncrewed aerial|quadcopter|eVTOL|低空經濟", re.I)
UNDERWATER = re.compile(r"水下|水面無人|無人船|潛艦|潛航|underwater|submarine|drone boat|無人艇|地面無人|無人車|ground drone|ground robot|水面無人機", re.I)
NOISE_TITLE = re.compile(r"送達公告|徵才|招募|職缺|hiring|is hiring|job opening|開箱|評測|推薦\s*\d|\d+\s*款|優惠|折扣|特價|團購|抽獎|deal|\bsale\b|discount|coupon|best drones|gift guide|buying guide|black friday|cyber monday|prime day|stock|stocks|shares|股價|目標價|買進|飆|漲停|存股|ETF|概念股|財報|營收|法說|除息|殖利率|price target|earnings|valuation to|Market (Forecast|Research|Size|Outlook|Analysis)|Research Report|產業研究報告|市場規模報告|crossword|horoscope|天氣|運勢", re.I)
NOISE_ANY = re.compile(r"\.pdf\b|\bpdf\b", re.I)
BAD_URL = re.compile(r"\.pdf(\?|$)|/tag/|/tags/|/category/|/search", re.I)
FILELIKE = re.compile(r"\.(html?|aspx?|php|pdf)$|^https?://|[_/]{2,}", re.I)

def norm_title(t):
    t = CC.convert(t or "").lower()
    t = re.sub(r"[\W_]+", "", t)
    return t

def is_zh(text):
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
    lat = len(re.findall(r"[A-Za-z]", text or ""))
    return cjk >= 2 and cjk * 2 >= lat

def canon_url(u):
    p = urllib.parse.urlparse(u)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith("utm") and k.lower() not in ("oc", "fbclid", "gclid")]
    return urllib.parse.urlunparse((p.scheme.lower() or "https", p.netloc.lower(), p.path.rstrip("/"), "", urllib.parse.urlencode(q), ""))

def reject_reason(c):
    t, s, u = c["title"], c["summary"], c["url"]
    if BAD_URL.search(u):
        return "非新聞頁或檔案連結"
    if FILELIKE.search(t):
        return "檔名式標題"
    if NOISE_ANY.search(t + " " + s):
        return "含 pdf 字樣"
    if "送達公告" in t:
        return "送達公告"
    if NOISE_TITLE.search(t):
        return "股市、促銷、報告或無新聞價值"
    blob = t + " " + s
    if not DRONE.search(blob):
        return "與無人機無直接關聯"
    if UNDERWATER.search(t) and not re.search(r"無人機|drone|UAV|UAS", t, re.I):
        return "水下或水面載具，非航空無人機"
    if len(t) < 6:
        return "標題過短"
    d = pdate(c["published"])
    if not d:
        return "無發布日期"
    if d < CUTOFF or d > NOW + dt.timedelta(days=1):
        return "超出收錄期間"
    return None

fresh = {}
reasons = {}
for c in candidates:
    u = canon_url(c["url"])
    c["url"] = u
    if u in rejected:
        continue
    why = reject_reason(c)
    if why:
        reasons[why] = reasons.get(why, 0) + 1
        continue
    if u not in fresh:
        fresh[u] = c
print("通過初篩", len(fresh), "；排除", reasons)

# 標題去重（跨來源轉載）
by_title = {}
for u, c in sorted(fresh.items(), key=lambda kv: ("msn.com" in kv[0], "yahoo.com" in kv[0])):
    k = norm_title(re.sub(r"\s*[-|｜]\s*[^-|｜]{2,20}$", "", c["title"]))
    if k in by_title:
        continue
    by_title[k] = c
fresh = {c["url"]: c for c in by_title.values()}
existing_titles = {norm_title(v.get("title_orig", "")) for v in db.values()}
print("標題去重後", len(fresh))

# ---------------- 內文 ----------------
def fetch_text(u):
    try:
        r = get(u, timeout=18)
        if r.status_code != 200 or "pdf" in (r.headers.get("content-type") or "").lower():
            return ""
        return trafilatura.extract(r.text, include_comments=False, favor_recall=True) or ""
    except Exception:
        return ""

todo = [c for u, c in fresh.items() if u not in db]
with ThreadPoolExecutor(8) as ex:
    texts = list(ex.map(lambda c: fetch_text(c["url"]), todo))
for c, t in zip(todo, texts):
    c["text"] = t
print("新候選", len(todo), "；取得內文", sum(1 for t in texts if len(t) > 200))

# ---------------- 分類 ----------------
CATS = {
    "education": "教育與培訓",
    "application": "多元應用",
    "industry": "產業與市場商機",
    "global": "國際焦點與前瞻技術",
}
EDU = re.compile(r"課程|考照|證照|操作證|培訓|訓練營|競賽|比賽|大賽|校園|學生|大學|高中|高工|國中|小學|人才|產學|教育|學院|系所|選手|營隊|社團|科普|education|training|students?|school|universit|college|competition|curriculum|academy|licen[cs]e|certif|\bSTEM\b|camp\b|workforce", re.I)
APP = re.compile(r"農業|植保|噴藥|噴灑|施肥|農藥|物流|配送|外送|送貨|運送|運輸|救災|防災|搜救|消防|巡檢|巡查|檢測|橋梁|橋樑|電力|電塔|太陽能|風機|測繪|測量|空拍|遙測|勘災|監測|智慧城市|醫療|運補|山林|森林|巡守|污染|空污|環境|delivery|deliver|logistic|agricultur|farm|crop|spray|inspection|inspect|mapping|survey|rescue|disaster|emergency|firefight|power line|bridge|solar|wind turbine|medical|monitor|smart cit|wildlife|conservation|forest", re.I)
IND = re.compile(r"產業|市場|商機|供應鏈|訂單|採購|標案|決標|流標|預算|補助|投資|融資|募資|併購|收購|合作|法規|政策|法案|禁令|出口|產值|量產|工廠|園區|上市|合約|軍購|國防|部會|經濟部|行政院|立法院|industry|market|supply chain|funding|raises|investment|acqui|merger|contract|deal|procurement|regulat|policy|rule|law|ban\b|FAA|order|partner|factory|manufactur|production|export|budget|startup|commercial", re.I)
TECH = re.compile(r"技術|研發|AI|人工智慧|自主|反制|反無人機|雷射|電池|續航|晶片|低空經濟|飛行計程車|eVTOL|原型|測試|突破|紀錄|technology|autonom|counter|laser|battery|endurance|chip|low.altitude|air taxi|eVTOL|prototype|test|breakthrough|record|swarm|detect", re.I)

def classify(title, body, lang):
    t = title
    b = (body or "")[:400]
    if EDU.search(t):
        return "education"
    if APP.search(t):
        return "application"
    if lang != "zh" and TECH.search(t) and not IND.search(t):
        return "global"
    if IND.search(t):
        return "industry"
    if lang != "zh":
        return "global"
    if EDU.search(b):
        return "education"
    if APP.search(b):
        return "application"
    if TECH.search(t + b):
        return "global"
    return "industry"


# ---------------- 後處理：用語修正、分類校正、同事件去重 ----------------
FIX = [("幹擾", "干擾"), ("擴充套件", "擴充"), ("分割槽", "區劃"), ("檯灣", "台灣"), ("部分割槽域", "部分區域"), ("部分割槽", "部分區"), ("計劃", "計畫"), ("信息", "資訊"), ("軟件", "軟體"), ("網絡", "網路"), ("視頻", "影片")]
WAR = re.compile(r"俄軍|俄羅斯|烏克蘭|襲擊|攻擊|空域|領空|戰爭|開戰|飛彈|導彈|戰場|基輔|波蘭|北約|伊朗|古巴|停火|strike|attack|war\b|airspace", re.I)
GROUND = re.compile(r"地面無人|無人車|ground drone|ground robot", re.I)

def fix_text(s):
    for a, b in FIX:
        s = s.replace(a, b)
    s = s.strip()
    if s.count("「") == s.count("」") + 1:
        s += "」"
    return s

def cjk_n(s):
    return len(re.findall(r"[\u4e00-\u9fff]", s or ""))

def trim_summary(s, limit=220):
    if cjk_n(s) <= limit:
        return s
    parts = re.split(r"(?<=[。！？])", s)
    out = ""
    for p in parts:
        if not p:
            continue
        if cjk_n(out + p) > limit:
            break
        out += p
    if cjk_n(out) < 80:
        out = s[:limit] + "。"
    return out.strip()

def grams(s):
    s = re.sub(r"[^\w\u4e00-\u9fff]", "", (s or "").lower())
    return {s[i:i + 2] for i in range(len(s) - 1)}

def jac(a, b):
    return len(a & b) / max(1, len(a | b))

PREF_SOURCE = ["中央社", "聯合新聞網", "經濟日報", "工商時報", "自由時報", "公視", "華視", "ETtoday", "風傳媒", "DroneLife", "Dronelife", "sUAS News", "DroneXL", "DroneDJ"]

def quality(v):
    pref = next((len(PREF_SOURCE) - i for i, p in enumerate(PREF_SOURCE) if p.lower() in v["source"].lower()), 0)
    return (pref, min(cjk_n(v["summary_zh"]), 200), v["published"])

def postprocess(db):
    drop = []
    for u, v in db.items():
        v["title_zh"] = fix_text(v["title_zh"])
        v["summary_zh"] = trim_summary(fix_text(v["summary_zh"]))
        blob = v["title_zh"] + " " + v["title_orig"]
        if GROUND.search(blob) or re.search(r"水面無人機|水面無人", blob):
            drop.append(u); continue
        if re.search(r"徵才|hiring", blob, re.I):
            drop.append(u); continue
        t = v["title_zh"]
        if EDU.search(t):
            v["category"] = "education"
        elif v["category"] == "education" and not EDU.search(t + " " + v["summary_zh"][:160]):
            v["category"] = "industry" if IND.search(t) else "global"
        elif WAR.search(t) and v["category"] in ("application", "industry") and not APP.search(t):
            v["category"] = "global"
        elif APP.search(t) and v["category"] != "education":
            v["category"] = "application"
    for u in drop:
        rejected.add(u)
        db.pop(u, None)
    urls = sorted(db, key=lambda u: quality(db[u]), reverse=True)
    keep = []
    merged = 0
    for u in urls:
        v = db[u]
        tv, gv = grams(v["title_zh"]), grams(v["title_zh"] + v["summary_zh"][:120])
        dup = None
        for k in keep:
            w = db[k]
            if abs((dt.date.fromisoformat(v["date"]) - dt.date.fromisoformat(w["date"])).days) > 4:
                continue
            if jac(tv, grams(w["title_zh"])) >= 0.26 or jac(gv, grams(w["title_zh"] + w["summary_zh"][:120])) >= 0.27:
                dup = k; break
        if dup:
            db[dup].setdefault("also", [])
            if v["source"] != db[dup]["source"] and all(a["url"] != u for a in db[dup]["also"]):
                db[dup]["also"].append({"source": v["source"], "url": u})
            merged += 1
            rejected.add(u)
            continue
        keep.append(u)
    # 同一事件的不同角度報導：以事件關鍵詞分群，每群最多保留 2 則
    EVENTS = [r"桃園機場|桃機", r"無人機預算|73\s*億|教育預算|教育經費", r"總統盃", r"尖炮城", r"波蘭", r"X.?BAT", r"日本.{0,12}(防衛|國防)預算|MQ-9B"]
    kept2 = []
    for u in keep:
        v = db[u]
        sig = next((i for i, p in enumerate(EVENTS) if re.search(p, v["title_zh"] + v["title_orig"], re.I)), None)
        if sig is not None:
            same = [k for k in kept2 if next((i for i, p in enumerate(EVENTS) if re.search(p, db[k]["title_zh"] + db[k]["title_orig"], re.I)), None) == sig
                    and abs((dt.date.fromisoformat(v["date"]) - dt.date.fromisoformat(db[k]["date"])).days) <= 4]
            if len(same) >= 2:
                db[same[0]].setdefault("also", []).append({"source": v["source"], "url": u})
                merged += 1
                rejected.add(u)
                continue
        kept2.append(u)
    keep = kept2
    out = {u: db[u] for u in keep}
    if drop or merged:
        print("後處理：剔除", len(drop), "則；合併同事件報導", merged, "則")
    return out


# ---------------- 翻譯與摘要 ----------------
sys.path.insert(0, "/workspace/shared-data/multi_ai")
_router = None
models_used = {}

def router():
    global _router
    if _router is None:
        import router as R
        _router = R.Router(site="drone-news")
    return _router

def cjk_len(s):
    return len(re.findall(r"[\u4e00-\u9fff]", s or ""))

def clean_zh(s):
    s = CC.convert(" ".join((s or "").split()))
    s = s.replace("臺", "台") if False else s
    return s

PROMPT_HEAD = """你是台灣的科技新聞編譯。以下是無人機相關新聞，請逐則處理並只輸出 JSON。
規則：
1. title_zh：繁體中文新聞標題，自然、像台灣新聞媒體的標題，不加引號以外的符號堆疊；原文若已是中文，請整理為通順的繁體中文標題（可沿用原標題）。
2. summary_zh：100 到 200 字的繁體中文摘要，台灣用語與口吻，重點清楚（誰、做了什麼、時間、地點、金額或影響），只能根據提供的內容，不可加入內容沒有的事實，不要寫「本文」「報導指出本文」之類贅詞，不要出現網址。
3. relevant：內容是否以無人機（drone／UAV／UAS，含反無人機、低空經濟）的產業、應用、教育或技術為主題，yes 或 no。股票漲跌、產品促銷、與無人機無關者填 no。
4. category：四選一：industry（產業與市場商機：廠商動態、融資併購、供應鏈、法規政策、軍用與商用市場、政府預算採購）、application（多元應用：農業、物流配送、防災救災、巡檢、測繪、智慧城市等實際應用）、education（教育與培訓：考照、課程、競賽、產學、人才培育）、global（國際焦點與前瞻技術：國際情勢、AI 自主飛行、反制系統、低空經濟、新技術）。
輸出格式：{"items":[{"id":"...","title_zh":"...","summary_zh":"...","relevant":"yes","category":"industry"}]}

"""

def build_prompt(batch):
    parts = [PROMPT_HEAD]
    for c in batch:
        body = c.get("text") or ""
        body = " ".join(body.split())[:1800]
        src = body if len(body) > len(c["summary"]) else c["summary"]
        parts.append(f"### id: {c['id']}\n原文標題：{c['title']}\n內容：{src or c['title']}\n")
    return "\n".join(parts)

def summarize_batch(batch):
    prompt = build_prompt(batch)
    for attempt in range(2):
        out, mk, err = router().call("draft", prompt, max_tokens=3500)
        if out and isinstance(out.get("items"), list):
            models_used[mk] = models_used.get(mk, 0) + 1
            return {str(x.get("id")): x for x in out["items"] if isinstance(x, dict)}, mk
        print("  模型回應失敗：", err)
        time.sleep(3)
    return {}, None

def valid_summary(s):
    n = cjk_len(s)
    return 70 <= n <= 260 and not re.search(r"https?://|pdf|line\.me", s, re.I)

new_items = []
pending = []
for c in todo:
    c["id"] = hashlib.sha1(c["url"].encode()).hexdigest()[:12]
    c["lang"] = "zh" if is_zh(c["title"]) else "en"
    if c["id"] in cache:
        c["ai"] = cache[c["id"]]
    else:
        pending.append(c)

# 同一標題已在資料庫則略過
pending = [c for c in pending if norm_title(c["title"]) not in existing_titles]
cached = [c for c in todo if "ai" in c]
if len(pending) > args.max_translate:
    pending.sort(key=lambda c: pdate(c["published"]), reverse=True)
    pending = pending[: args.max_translate]
print("待翻譯／摘要", len(pending), "；快取命中", len(cached))

BATCH = 4
for i in range(0, len(pending), BATCH):
    batch = pending[i:i + BATCH]
    res, mk = summarize_batch(batch)
    for c in batch:
        x = res.get(c["id"])
        if not x and len(batch) == 1:
            x = next(iter(res.values()), None)
        if not x:
            continue
        rec = {k: clean_zh(str(x.get(k, ""))) if k in ("title_zh", "summary_zh") else str(x.get(k, "")) for k in ("title_zh", "summary_zh", "relevant", "category")}
        rec["model"] = mk
        rec["at"] = NOW.strftime("%Y-%m-%d %H:%M")
        c["ai"] = rec
        if valid_summary(rec["summary_zh"]) and cjk_len(rec["title_zh"]) >= 4:
            cache[c["id"]] = rec
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"  批次 {i // BATCH + 1}: 完成 {sum(1 for c in batch if 'ai' in c)}/{len(batch)} ({mk})")

added = 0
dropped = 0
for c in todo + []:
    ai = c.get("ai")
    if not ai:
        continue
    if ai.get("relevant", "yes").lower().startswith("n"):
        rejected.add(c["url"]); dropped += 1; continue
    title_zh = ai.get("title_zh", "").strip(" 　「」")
    summ = ai.get("summary_zh", "")
    if not valid_summary(summ) or cjk_len(title_zh) < 4:
        dropped += 1; continue
    if re.search(r"pdf|line\.me|送達公告", title_zh + summ, re.I):
        rejected.add(c["url"]); dropped += 1; continue
    if norm_title(c["title"]) in existing_titles or norm_title(title_zh) in {norm_title(v["title_zh"]) for v in db.values()}:
        continue
    d = pdate(c["published"]).astimezone(TZ)
    cat = ai.get("category") if ai.get("category") in CATS else classify(c["title"], c["summary"] + " " + (c.get("text") or ""), c["lang"])
    src = c["source"] or urllib.parse.urlparse(c["url"]).netloc
    src = re.sub(r"\s+on MSN$", "", src).strip()
    db[c["url"]] = dict(
        id=c["id"], url=c["url"], title_orig=c["title"], title_zh=title_zh, summary_zh=summ,
        source=src, feed=c["feed"], lang=c["lang"], region="台灣" if c["lang"] == "zh" else "國際",
        category=cat, date=d.strftime("%Y-%m-%d"), published=d.isoformat(timespec="minutes"),
        translated=c["lang"] != "zh", model=ai.get("model") or "",
    )
    existing_titles.add(norm_title(c["title"]))
    added += 1

db = postprocess(db)

# 移除過舊資料（保留 120 天）
old = [u for u, v in db.items() if v["date"] < (NOW - dt.timedelta(days=120)).strftime("%Y-%m-%d")]
for u in old:
    db.pop(u)

json.dump(db, open(DB, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(sorted(rejected), open(REJECT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
status["_run"] = {"at": NOW.strftime("%Y-%m-%d %H:%M"), "candidates": len(candidates), "new_candidates": len(todo),
                  "added": added, "dropped": dropped, "total": len(db), "models": models_used, "removed_old": len(old)}
json.dump(status, open(STATUS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
import collections
print("新增", added, "；剔除", dropped, "；資料庫共", len(db), "；模型", models_used)
print("分類", dict(collections.Counter(v["category"] for v in db.values())))
print("語言", dict(collections.Counter(v["lang"] for v in db.values())))
