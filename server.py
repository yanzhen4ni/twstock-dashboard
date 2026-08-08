#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
儀表板後端：
  GET  /                 → index.html
  GET  /api/board        → 讀取 data/board.json（?refresh=1 才會即時重抓）
  POST /api/ask {q}      → 檢索 Google News RSS，交給 Claude 彙整回答

爬新聞與呼叫模型「只在使用者送出 /api/ask 時」發生，不做背景輪詢。
環境變數：ANTHROPIC_API_KEY（未設定時仍可用，只回傳新聞標題不做摘要）
啟動：  python server.py            → http://127.0.0.1:5000
"""
import os, re, html, json, time, threading, datetime as dt
from pathlib import Path
from urllib.parse import quote_plus

import feedparser
from flask import Flask, jsonify, request, send_from_directory

import fetch_data

BASE = Path(__file__).parent
BOARD = BASE / "data" / "board.json"

MODEL = "claude-opus-5"
MAX_NEWS = 12
MIN_REFRESH_GAP = 60          # 秒，避免更新鈕被連點時打爆來源

app = Flask(__name__, static_folder=None)
_lock = threading.Lock()
_last_refresh = 0.0


# ───────────────────────── 盤面 ─────────────────────────
@app.get("/")
def index():
    return send_from_directory(BASE, "index.html")


@app.get("/api/board")
def api_board():
    global _last_refresh
    if request.args.get("refresh") == "1":
        with _lock:
            if time.time() - _last_refresh > MIN_REFRESH_GAP:
                try:
                    fetch_data.build()
                    _last_refresh = time.time()
                except Exception as e:
                    app.logger.warning("refresh failed: %s", e)
    if not BOARD.exists():
        try:
            fetch_data.build()
        except Exception as e:
            return jsonify({"error": f"尚無資料且抓取失敗：{e}"}), 503
    return app.response_class(BOARD.read_text(encoding="utf-8"), mimetype="application/json")


# ───────────────────────── 新聞檢索 ─────────────────────────
def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def search_news(query: str, limit: int = MAX_NEWS):
    """Google News RSS（免金鑰）。只讀 RSS 摘要，不進站抓全文。"""
    url = ("https://news.google.com/rss/search?q="
           + quote_plus(f"{query} when:3d") + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant")
    feed = feedparser.parse(url)
    items = []
    for e in feed.entries[:limit]:
        items.append({
            "title": strip_html(e.get("title")),
            "link": e.get("link"),
            "source": (e.get("source", {}) or {}).get("title", ""),
            "published": (e.get("published", "") or "")[:22],
            "summary": strip_html(e.get("summary"))[:400],
        })
    return items


# ───────────────────────── Claude 彙整 ─────────────────────────
SYSTEM = """你是協助台股投資人整理盤面資訊的研究助理。

規則：
- 只根據提供的「新聞摘要」與「盤面數據」作答，不要補腦內未經佐證的資訊。
- 每個關鍵論點後標註來源編號，例如 [3]。資料不足就明說「新聞未提及」。
- 先用兩三句話回答問題，再條列 2–5 個重點，最後一行寫「留意風險：…」。
- 台股慣例紅漲綠跌；提到漲跌幅時附上數字。
- 不要提供買賣建議、目標價或進出場點位。"""


def ask_claude(question, news, context):
    try:
        import anthropic
    except ImportError:
        return None, "未安裝 anthropic 套件"
    if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
        return None, "未設定 ANTHROPIC_API_KEY"

    news_txt = "\n".join(
        f"[{i}] {n['title']}（{n['source']} {n['published']}）\n    {n['summary']}"
        for i, n in enumerate(news, 1)) or "（查無相關新聞）"
    ctx_txt = json.dumps(context, ensure_ascii=False) if context else "（無盤面資料）"

    prompt = (f"今天是 {dt.date.today()}。\n\n"
              f"## 使用者問題\n{question}\n\n"
              f"## 盤面數據（族群漲跌幅、指數、美股夜盤）\n{ctx_txt}\n\n"
              f"## 新聞摘要\n{news_txt}")

    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=4000,                       # max_tokens 同時涵蓋思考與輸出，別壓太低
        system=SYSTEM,
        output_config={"effort": "medium"},    # 彙整型任務，medium 已足夠且省成本
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":          # 安全分類器擋下時 content 可能為空
        return None, "模型婉拒回答此問題，請換個問法。"
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    return (text or None), (None if text else "模型未產出內容")


@app.post("/api/ask")
def api_ask():
    body = request.get_json(silent=True) or {}
    q = (body.get("q") or "").strip()
    if not q:
        return jsonify({"error": "請輸入問題"}), 400
    if len(q) > 300:
        return jsonify({"error": "問題過長"}), 400

    news = search_news(q)
    answer, err = ask_claude(q, news, body.get("context"))

    if answer is None:                          # 沒有金鑰或模型失敗 → 至少回傳新聞
        answer = (f"（{err}，以下為原始新聞標題）\n\n"
                  + "\n".join(f"{i}. {n['title']}　—{n['source']}"
                              for i, n in enumerate(news, 1)))
    return jsonify({"answer": answer, "sources": news, "query": q})


if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", 5000)), debug=False)
