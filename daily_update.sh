#!/usr/bin/env bash
# 無人機商機新聞網（web32.subsidyking.tw）每日自動更新
# 抓取最新全球與台灣無人機新聞 → 過濾去重 → 只翻譯新增的外語新聞（translation_cache.json 保留已翻譯結果）
# → 重建靜態頁、sitemap.xml、llms.txt → 合規自檢（失敗即中止，不推送）→ 有變更才一般 git push（不 force push）
set -euo pipefail
cd "$(dirname "$0")"
exec 9>/tmp/drone-news.lock
flock -n 9 || { echo "上一次更新還在執行，略過本次"; exit 0; }
export TZ=Asia/Taipei PYTHONIOENCODING=utf-8
LOG_DIR=/workspace/drone-news/logs
mkdir -p "$LOG_DIR"
echo "=== 無人機商機新聞網每日更新 $(date '+%Y-%m-%d %H:%M') ==="

git pull -q --rebase --autostash origin main || echo "WARN git pull 失敗，沿用本機版本"

cp news_db.json /tmp/drone-news.db.bak
if ! timeout 2400 python3 fetch_news.py --days 40 --max-translate 80; then
  echo "WARN 抓取或翻譯失敗，沿用既有新聞資料"
  cp /tmp/drone-news.db.bak news_db.json
fi

python3 - <<'PY'
import json
db = json.load(open("news_db.json", encoding="utf-8"))
for v in db.values():
    seen, out = set(), []
    for a in v.get("also", []):
        if a["url"] == v["url"] or a["source"] in seen or a["source"] == v["source"]:
            continue
        seen.add(a["source"]); out.append(a)
    if v.get("also") is not None:
        v["also"] = out
json.dump(db, open("news_db.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
PY

python3 build_site.py
if ! python3 check_site.py > /tmp/drone-news-check-run.txt 2>&1; then
  cat /tmp/drone-news-check-run.txt >&2
  echo "⛔ 合規自檢失敗，中止部署，還原本次變更" >&2
  # 還原前先把違規字樣的檔案路徑與前後文存到公開 repo 之外，方便事後追查
  python3 save_check_diagnostics.py /tmp/drone-news-check-run.txt || echo "WARN 無法保存合規失敗診斷" >&2
  git checkout -q -- . || true
  exit 1
fi
cat /tmp/drone-news-check-run.txt

git add -A
if git diff --cached --quiet; then
  echo "資料無變動，不需部署"
  exit 0
fi
git -c user.name="tommyliu2009" -c user.email="tommyliu2009@users.noreply.github.com" commit -qm "無人機商機新聞網每日更新 $(date '+%Y-%m-%d %H:%M')"
git push -q origin main
echo "已部署：$(git log -1 --format='%h %s')"
