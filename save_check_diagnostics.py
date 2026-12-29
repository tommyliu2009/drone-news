#!/usr/bin/env python3
"""合規自檢失敗時，在還原變更之前保存違規字樣的檔案路徑與前後文。

輸出位置在公開 repo 之外：/workspace/drone-news-diagnostics/check-failures/
每次失敗建立一個時間戳資料夾，內含 report.txt（路徑、行號、前後文）與當時檔案快照 snapshot/。
本腳本只讀取網站資料夾，不修改任何內容。
"""
import datetime as dt
import glob
import json
import os
import re
import shutil
import sys
from zoneinfo import ZoneInfo

SITE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_ROOT = "/workspace/drone-news-diagnostics/check-failures"
BAN = ["仁禾管理顧問", "劉靜渡", "agy", "line.me", "pdf", "LINE 官方帳號", "renhe74123"]
# 與 check_site.py 一致：agy 只在作為獨立詞（前後不是英文字母，可緊鄰中文）時才算違規
AGY_RE = re.compile(r"(?<![A-Za-z])agy(?![A-Za-z])", re.I)
CTX = 160
EXTS = (".html", ".json", ".txt", ".xml", ".svg", ".js")


def hits(term, text):
    if term == "agy":
        return [(m.start(), m.end()) for m in AGY_RE.finditer(text)]
    low, t = text.lower(), term.lower()
    out, i = [], low.find(t)
    while i != -1:
        out.append((i, i + len(t)))
        i = low.find(t, i + len(t))
    return out


def json_context(path, text, pos):
    """JSON 檔找出包含該位置的新聞或快取項目，方便辨識是哪一則。"""
    try:
        data = json.loads(text)
    except Exception:
        return ""
    needle = text[pos:pos + 3].lower()
    found = []

    def walk(obj, keypath):
        if isinstance(obj, dict):
            blob = json.dumps(obj, ensure_ascii=False).lower()
            if needle in blob and any(k in obj for k in ("title_zh", "title_orig", "summary_zh", "url")):
                found.append((keypath, obj))
                return
            for k, v in obj.items():
                walk(v, keypath + [str(k)])
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, keypath + [str(i)])

    walk(data, [])
    lines = []
    for keypath, obj in found[:10]:
        keep = {k: obj.get(k) for k in ("url", "source", "title_orig", "title_zh", "summary_zh", "date") if k in obj}
        lines.append("    項目 " + "/".join(keypath) + ": " + json.dumps(keep, ensure_ascii=False)[:900])
    return "\n".join(lines)


def main():
    os.chdir(SITE_DIR)
    now = dt.datetime.now(ZoneInfo("Asia/Taipei"))
    out = os.path.join(OUT_ROOT, now.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(os.path.join(out, "snapshot"), exist_ok=True)
    files = sorted(p for p in glob.glob("**/*", recursive=True)
                   if os.path.isfile(p) and not p.startswith(".git/") and p.endswith(EXTS))
    report = [f"無人機商機新聞網 合規自檢失敗診斷 {now.strftime('%Y-%m-%d %H:%M:%S')}（台北時間）",
              "（保存於還原變更之前；此資料夾不在公開 repo 內）", ""]
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        report.append("check_site.py 輸出：")
        report.append(open(sys.argv[1], encoding="utf-8", errors="replace").read().rstrip())
        report.append("")
    total = 0
    for p in files:
        text = open(p, encoding="utf-8", errors="ignore").read()
        file_hits = []
        for b in BAN:
            for s, e in hits(b, text):
                file_hits.append((s, e, b))
        # 另外記錄 agy 出現在其他英文字中的情形（不算違規，但有助判斷誤判）
        incidental = [(m.start(), m.end()) for m in re.finditer("agy", text, re.I)
                      if not AGY_RE.match(text, m.start()) or AGY_RE.match(text, m.start()).end() != m.end()]
        if not file_hits and not incidental:
            continue
        shutil.copy2(p, os.path.join(out, "snapshot", p.replace("/", "__")))
        report.append(f"== {os.path.join(SITE_DIR, p)} ==")
        for s, e, b in sorted(file_hits):
            total += 1
            line = text.count("\n", 0, s) + 1
            ctx = text[max(0, s - CTX):e + CTX].replace("\n", " ")
            report.append(f"  違規「{b}」 第 {line} 行 位置 {s}")
            report.append(f"    前後文：…{ctx}…")
            jc = json_context(p, text, s) if p.endswith(".json") else ""
            if jc:
                report.append(jc)
        for s, e in incidental:
            line = text.count("\n", 0, s) + 1
            word = re.search(r"[A-Za-z]*agy[A-Za-z]*", text[max(0, s - 40):e + 40], re.I)
            ctx = text[max(0, s - 80):e + 80].replace("\n", " ")
            report.append(f"  （非違規）agy 位於英文字「{word.group(0) if word else '?'}」內 第 {line} 行：…{ctx}…")
        report.append("")
    report.append(f"違規命中合計 {total}")
    open(os.path.join(out, "report.txt"), "w", encoding="utf-8").write("\n".join(report) + "\n")
    print(f"已保存合規失敗診斷：{os.path.join(out, 'report.txt')}（違規命中 {total}）")


if __name__ == "__main__":
    main()
