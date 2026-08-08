#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 data/board.json 畫成一張 PNG：題材熱力圖（紅漲綠跌）+ 虛線框的美股夜盤區。
單獨執行可預覽：  python render.py  → out/board.png
"""
import colorsys, json, math, sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).parent
BOARD = BASE / "data" / "board.json"

S = 2                       # 全圖放大倍率（2 倍後縮圖在 Discord 上比較銳利）
W = 980 * S                 # 畫布寬
PAD = 26 * S
COLS = 5                    # 熱力圖欄數
CELL_H = 88 * S
GAP = 9 * S

BG    = (14, 17, 23)
PANEL = (22, 27, 34)
LINE  = (48, 56, 66)
TXT   = (230, 237, 243)
DIM   = (139, 148, 158)
UP    = (229, 83, 75)
DOWN  = (63, 185, 80)

# 常見中文字型路徑（找不到會在最後丟出明確錯誤）
FONT_CANDIDATES = [
    "C:/Windows/Fonts/msjh.ttc", "C:/Windows/Fonts/msjhbd.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKtc-Regular.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]


def font(size):
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    raise RuntimeError(
        "找不到中文字型。Debian/Ubuntu 請執行： sudo apt install fonts-noto-cjk\n"
        "或把字型路徑加進 render.py 的 FONT_CANDIDATES。")


def heat(pct):
    """台股慣例：紅漲綠跌。濃度依 |漲跌幅| 到 3% 飽和。"""
    if pct is None:
        return (110, 118, 129)
    t = min(abs(pct) / 3.0, 1.0)
    h = (4 if pct >= 0 else 140) / 360.0
    l = 0.46 - t * 0.16
    s = 0.20 + t * 0.58
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return (int(r * 255), int(g * 255), int(b * 255))


def sign(p):
    return "—" if p is None else f"{p:+.2f}%"


def dashed_rect(d, box, color, width=2, dash=11, gap=7):
    x0, y0, x1, y1 = box
    for y in (y0, y1):
        x = x0
        while x < x1:
            d.line([(x, y), (min(x + dash, x1), y)], fill=color, width=width)
            x += dash + gap
    for x in (x0, x1):
        y = y0
        while y < y1:
            d.line([(x, y), (x, min(y + dash, y1))], fill=color, width=width)
            y += dash + gap


def render(board, out_path):
    themes = sorted([t for t in board.get("themes", [])],
                    key=lambda t: -(t.get("avg_chg") if t.get("avg_chg") is not None else -99))
    futs = board.get("us_futures", [])

    rows = max(1, math.ceil(len(themes) / COLS))
    fut_rows = max(1, math.ceil(len(futs) / 3))
    fut_h = 34 * S + fut_rows * (54 * S)

    H = (PAD + 46 * S                       # 標題
         + 30 * S                           # 小節標題
         + rows * CELL_H + (rows - 1) * GAP
         + 34 * S + fut_h                   # 虛線區
         + 34 * S + PAD)                    # 頁尾

    img = Image.new("RGB", (W, int(H)), BG)
    d = ImageDraw.Draw(img)

    f_title, f_sub = font(21 * S), font(12 * S)
    f_name, f_pct, f_small = font(15 * S), font(20 * S), font(10 * S)
    f_sec = font(13 * S)

    y = PAD
    d.text((PAD, y), "台股題材族群熱力圖", font=f_title, fill=TXT)
    d.text((W - PAD, y + 8 * S), board.get("updated_at", ""), font=f_sub, fill=DIM, anchor="ra")
    y += 34 * S
    d.text((PAD, y), "紅漲綠跌 · 顏色越濃漲跌幅越大 · 用下方選單展開代表股",
           font=f_sub, fill=DIM)
    y += 26 * S

    # ── 熱力圖 ──────────────────────────────────────────────
    cell_w = (W - 2 * PAD - (COLS - 1) * GAP) / COLS
    for i, t in enumerate(themes):
        cx = PAD + (i % COLS) * (cell_w + GAP)
        cy = y + (i // COLS) * (CELL_H + GAP)
        pct = t.get("avg_chg")
        d.rounded_rectangle([cx, cy, cx + cell_w, cy + CELL_H], radius=7 * S, fill=heat(pct))
        mid = cx + cell_w / 2
        d.text((mid, cy + 24 * S), t["name"][:9], font=f_name, fill=(255, 255, 255), anchor="mm")
        d.text((mid, cy + 51 * S), sign(pct), font=f_pct, fill=(255, 255, 255), anchor="mm")
        d.text((mid, cy + 72 * S), f"{len(t.get('stocks', []))} 檔",
               font=f_small, fill=(255, 255, 255, 180), anchor="mm")
    y += rows * CELL_H + (rows - 1) * GAP + 30 * S

    # ── 美股夜盤：虛線框獨立區塊 ────────────────────────────
    box = (PAD, y, W - PAD, y + fut_h)
    dashed_rect(d, box, LINE, width=2 * S)
    d.rectangle([PAD + 14 * S, y - 9 * S, PAD + 232 * S, y + 9 * S], fill=BG)  # 讓標題壓在虛線上
    d.text((PAD + 22 * S, y - 8 * S), "美股夜盤期貨 / 盤後連動", font=f_sec, fill=DIM)

    fw = (W - 2 * PAD - 28 * S - 2 * GAP) / 3
    for i, ft in enumerate(futs):
        fx = PAD + 14 * S + (i % 3) * (fw + GAP)
        fy = y + 22 * S + (i // 3) * (54 * S)
        d.rounded_rectangle([fx, fy, fx + fw, fy + 46 * S], radius=6 * S, fill=PANEL, outline=LINE)
        pct = ft.get("chg_pct")
        col = DIM if pct is None else (UP if pct > 0 else DOWN if pct < 0 else DIM)
        d.text((fx + 12 * S, fy + 9 * S), f"{ft['name']}", font=f_small, fill=DIM)
        price = ft.get("price")
        d.text((fx + 12 * S, fy + 24 * S),
               "—" if price is None else f"{price:,.2f}", font=f_name, fill=TXT)
        d.text((fx + fw - 12 * S, fy + 26 * S), sign(pct), font=f_name, fill=col, anchor="rm")
    y += fut_h + 18 * S

    d.text((PAD, y), "資料：TWSE / TPEx OpenAPI、Yahoo Finance　·　僅供參考，不構成投資建議",
           font=f_small, fill=DIM)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    return out_path


def render_from_file(out_path):
    return render(json.loads(BOARD.read_text(encoding="utf-8")), out_path)


if __name__ == "__main__":
    p = render_from_file(BASE / "out" / "board.png")
    print(f"[ok] {p}")
