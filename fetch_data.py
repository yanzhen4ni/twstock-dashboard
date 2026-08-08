#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抓取台股題材族群 + 美股夜盤期貨，輸出 data/board.json。
資料源（皆免費、免金鑰）：
  1. 證交所 OpenAPI   https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL
  2. 櫃買中心 OpenAPI  https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes
  3. Yahoo Finance (yfinance)：美股期貨、ADR、^TWII
  4. 期交所 MIS（台指期夜盤，best-effort，失敗會自動略過）

用法：  python fetch_data.py            # 寫入 ./data/board.json
       python fetch_data.py --print    # 同時印出摘要
"""
import json, sys, time, datetime as dt
from pathlib import Path

import requests

OUT = Path(__file__).with_name("data") / "board.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; tw-dashboard/1.0)"}
TIMEOUT = 20

# ─────────────────────────── 題材族群定義 ───────────────────────────
# 想新增族群，直接在這裡加一行即可（代號需為上市或上櫃股票）。
THEMES = {
    "AI 伺服器": ["2317", "3231", "2382", "2376", "3017", "6669"],
    "半導體":    ["2330", "2454", "3711", "2379", "3034"],
    "IC 設計":   ["3443", "5269", "8069", "3661", "6415"],
    "記憶體":    ["2408", "2344", "3260", "8299", "4967"],
    "重電/綠能": ["1503", "1519", "1513", "6803", "1504"],
    "光通訊":    ["3105", "4979", "6510", "3363", "6869"],
    "被動元件":  ["2327", "2492", "6153", "2375"],
    "PCB/CCL":  ["3037", "2383", "8046", "6274", "3189"],
    "散熱":      ["3017", "3324", "8341", "2421"],
    "金融":      ["2881", "2882", "2891", "2886", "2884"],
    "航運":      ["2603", "2609", "2615", "2606", "5608"],
    "生技醫療":  ["6446", "4174", "1795", "6472", "6547"],
    "軍工無人機":["2634", "8033", "3163", "5340"],
    "傳產鋼鐵":  ["2002", "2027", "2014", "9958"],
    "電動車":    ["2308", "1513", "2231", "6197"],
    "機器人":    ["2049", "1590", "4551", "2360"],
}

US_FUTURES = [
    ("ES=F", "S&P 500 期"),
    ("NQ=F", "那斯達克100期"),
    ("YM=F", "道瓊期"),
    ("TSM",  "台積電 ADR"),
    ("SOXX", "費半 ETF"),
]


# ─────────────────────────── 工具 ───────────────────────────
def f(x):
    """把 OpenAPI 的字串轉 float；'--'、'X0.00'、千分位都能處理。"""
    if x is None:
        return None
    s = str(x).replace(",", "").replace("+", "").replace("X", "").strip()
    if s in ("", "-", "--", "null"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def get_json(url, **kw):
    r = requests.get(url, headers=UA, timeout=TIMEOUT, **kw)
    r.raise_for_status()
    return r.json()


# ─────────────────────────── 個股報價 ───────────────────────────
def fetch_quotes():
    """回傳 {代號: {'name':.., 'price':.., 'chg_pct':..}}，合併上市 + 上櫃。"""
    q = {}

    # 上市（證交所）
    try:
        for row in get_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"):
            close, chg = f(row.get("ClosingPrice")), f(row.get("Change"))
            if close is None:
                continue
            prev = close - chg if chg is not None else None
            q[row["Code"]] = {
                "name": row.get("Name", "").strip(),
                "price": close,
                "chg_pct": round(chg / prev * 100, 2) if (chg is not None and prev) else None,
            }
    except Exception as e:
        print(f"[warn] TWSE 抓取失敗：{e}", file=sys.stderr)

    # 上櫃（櫃買中心）
    try:
        for row in get_json("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"):
            code = (row.get("SecuritiesCompanyCode") or "").strip()
            close, chg = f(row.get("Close")), f(row.get("Change"))
            if not code or close is None or code in q:
                continue
            prev = close - chg if chg is not None else None
            q[code] = {
                "name": (row.get("CompanyName") or "").strip(),
                "price": close,
                "chg_pct": round(chg / prev * 100, 2) if (chg is not None and prev) else None,
            }
    except Exception as e:
        print(f"[warn] TPEx 抓取失敗：{e}", file=sys.stderr)

    return q


def build_themes(quotes):
    out = []
    for name, codes in THEMES.items():
        stocks = []
        for c in codes:
            s = quotes.get(c)
            if s and s["chg_pct"] is not None:
                stocks.append({"id": c, "name": s["name"], "price": s["price"], "chg_pct": s["chg_pct"]})
        if not stocks:
            continue
        avg = sum(s["chg_pct"] for s in stocks) / len(stocks)
        out.append({"name": name, "avg_chg": round(avg, 2), "stocks": stocks})
    return out


# ─────────────────────────── 指數與期貨 ───────────────────────────
def yf_quote(symbol):
    """用 yfinance 取最新價與漲跌幅（相對前收）。"""
    import yfinance as yf
    t = yf.Ticker(symbol)
    info = getattr(t, "fast_info", None) or {}
    last = info.get("last_price")
    prev = info.get("previous_close")
    if last is None or prev is None:            # fallback：日線
        h = t.history(period="5d")
        if h.empty:
            return None, None
        last = float(h["Close"].iloc[-1])
        prev = float(h["Close"].iloc[-2]) if len(h) > 1 else last
    if not prev:
        return float(last), None
    return round(float(last), 2), round((last - prev) / prev * 100, 2)


def fetch_us_futures():
    out = []
    for sym, name in US_FUTURES:
        try:
            p, c = yf_quote(sym)
            if p is not None:
                out.append({"name": name, "symbol": sym, "price": p, "chg_pct": c})
        except Exception as e:
            print(f"[warn] {sym} 取價失敗：{e}", file=sys.stderr)
        time.sleep(0.2)
    return out


def fetch_taifex_night():
    """台指期夜盤（期交所 MIS），best-effort；介面若變動會自動略過。"""
    letters = "ABCDEFGHIJKL"
    now = dt.datetime.now()
    cands = []
    for k in (0, 1):
        m = now.month - 1 + k
        y = now.year + m // 12
        cands.append(f"TXF{letters[m % 12]}{y % 10}-F")
    for sym in cands:
        try:
            r = requests.post(
                "https://mis.taifex.com.tw/futures/api/getQuoteDetail",
                json={"SymbolID": [sym]},
                headers={**UA, "Content-Type": "application/json"},
                timeout=10,
            )
            d = r.json()["RtData"]["QuoteList"][0]
            last, ref = f(d.get("CLastPrice")), f(d.get("CRefPrice"))
            if last and ref:
                return {"name": "台指期夜盤", "price": last,
                        "chg_pct": round((last - ref) / ref * 100, 2)}
        except Exception:
            continue
    return None


def fetch_indices():
    idx = []
    for sym, name in (("^TWII", "加權指數"), ("^TWOII", "櫃買指數")):
        try:
            p, c = yf_quote(sym)
            if p is not None:
                idx.append({"name": name, "price": p, "chg_pct": c})
        except Exception as e:
            print(f"[warn] {name} 取價失敗：{e}", file=sys.stderr)
    night = fetch_taifex_night()
    if night:
        idx.append(night)
    return idx


# ─────────────────────────── 主流程 ───────────────────────────
def build():
    quotes = fetch_quotes()
    board = {
        "updated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": "TWSE/TPEx OpenAPI + Yahoo Finance",
        "indices": fetch_indices(),
        "themes": build_themes(quotes),
        "us_futures": fetch_us_futures(),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(board, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT)                                  # 原子寫入，避免前端讀到半個檔
    return board


if __name__ == "__main__":
    b = build()
    print(f"[ok] {OUT} — 族群 {len(b['themes'])} 個、期貨 {len(b['us_futures'])} 檔 @ {b['updated_at']}")
    if "--print" in sys.argv:
        for t in sorted(b["themes"], key=lambda x: -x["avg_chg"]):
            print(f"  {t['avg_chg']:+6.2f}%  {t['name']}")
