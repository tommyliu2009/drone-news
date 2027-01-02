#!/usr/bin/env python3
"""無人機商機新聞網合規自檢：違規即結束碼 1，不可部署。"""
import json, os, re, sys, glob
os.chdir(os.path.dirname(os.path.abspath(__file__)))
errs = []
AGY_RE = re.compile(r"(?<![A-Za-z])agy(?![A-Za-z])", re.I)
BAN = ["仁禾管理顧問", "劉靜渡", "agy", "line.me", "pdf", "LINE 官方帳號", "renhe74123"]
PUBLIC = [p for p in glob.glob("**/*", recursive=True) if os.path.isfile(p) and not p.startswith(".git/") and p.endswith((".html", ".json", ".txt", ".xml", ".svg", ".js"))]
for p in PUBLIC:
    t = open(p, encoding="utf-8", errors="ignore").read()
    low = t.lower()
    for b in BAN:
        if b == "agy":
            # 只攔截獨立出現的 agy（內部工具名），前後可緊鄰中文、數字或符號；
            # 夾在其他英文字中的字母組合（如人名 Magy、Magyar）不算違規。
            n = len(AGY_RE.findall(t))
            if n:
                errs.append(f"{p}: 含違規字樣「{b}」x{n}")
        elif b.lower() in low:
            errs.append(f"{p}: 含違規字樣「{b}」x{low.count(b.lower())}")
for p in PUBLIC:
    t = open(p, encoding="utf-8", errors="ignore").read()
    if re.search(r"home\.subsidyking\.tw|回到網站總覽|集團網站總覽", t, re.I):
        errs.append(f"{p}: 不得連結到私人網站總覽")
idx = open("index.html", encoding="utf-8").read()
if "G-7374EDFKBH" not in idx:
    errs.append("index.html 缺少 GA4 G-7374EDFKBH")
if '仁禾資訊管理<br><a href="mailto:tommyliu2009@gmail.com">tommyliu2009@gmail.com</a><br>Line 帳號: tommyliu2009' not in idx:
    errs.append("index.html 缺少仁禾三行純文字廣告")
if "維護：仁禾資訊管理" not in idx:
    errs.append("index.html 缺少「維護：仁禾資訊管理」")
if "https://web31.subsidyking.tw/" not in idx:
    errs.append("index.html 缺少智機補助王交叉導覽連結")
if open("CNAME", encoding="utf-8").read().strip() != "web32.subsidyking.tw":
    errs.append("CNAME 不是 web32.subsidyking.tw")
for f in ("robots.txt", "sitemap.xml", "llms.txt", "favicon.svg", ".nojekyll", "news.json"):
    if not os.path.exists(f):
        errs.append(f"缺少 {f}")
db = json.load(open("news_db.json", encoding="utf-8"))
if len(db) < 30:
    errs.append(f"新聞只有 {len(db)} 則，少於 30 則")
cats = {v["category"] for v in db.values()}
for c in ("industry", "application", "education", "global"):
    if c not in cats:
        errs.append(f"分類 {c} 沒有新聞")
cjk = lambda s: len(re.findall(r"[\u4e00-\u9fff]", s or ""))
for u, v in db.items():
    if not v.get("url", "").startswith("http"):
        errs.append(f"缺少原文連結：{v.get('title_zh')}")
    if cjk(v.get("title_zh")) < 4:
        errs.append(f"中文標題不足：{v.get('title_orig')}")
    if cjk(v.get("summary_zh")) < 60:
        errs.append(f"中文摘要過短：{v.get('title_zh')}")
    if "送達公告" in v.get("title_zh", ""):
        errs.append(f"含送達公告：{v.get('title_zh')}")
    if re.search(r"https?://", v.get("title_zh", "") + v.get("summary_zh", "")):
        errs.append(f"標題或摘要含裸連結：{v.get('title_zh')}")
if errs:
    print("⛔ 合規自檢失敗：", file=sys.stderr)
    for x in errs[:40]:
        print("  " + x, file=sys.stderr)
    sys.exit(1)
print(f"合規自檢通過：{len(PUBLIC)} 個公開檔案，{len(db)} 則新聞")
