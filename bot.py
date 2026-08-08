#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Discord 推播 bot：純文字版（不推圖，訊息本體直接看得到）。

  /盤面        手動推一次
  自動推播      台股 09:30 / 11:00 / 13:35、夜盤 21:45（Asia/Taipei）
  下拉選單      選族群 → 回傳該族群代表股與漲跌幅（僅自己可見）

環境變數：
  DISCORD_TOKEN   必填，Discord Developer Portal → Bot → Token
  CHANNEL_ID      必填，要推播的頻道 ID
  AUTO_FETCH      選填，設為 0 則推播前不重抓資料（預設會先跑 fetch_data）
"""
import asyncio, json, os, traceback, unicodedata, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands, tasks

import fetch_data

BASE = Path(__file__).parent
BOARD = BASE / "data" / "board.json"
TZ = ZoneInfo("Asia/Taipei")

TOKEN = os.getenv("DISCORD_TOKEN")
CHANNEL_ID = int(os.getenv("CHANNEL_ID", "0"))
AUTO_FETCH = os.getenv("AUTO_FETCH", "1") != "0"

PUSH_TIMES = [
    dt.time(9, 30, tzinfo=TZ),
    dt.time(11, 0, tzinfo=TZ),
    dt.time(13, 35, tzinfo=TZ),
    dt.time(21, 45, tzinfo=TZ),
]

RED, GREEN, GRAY, WHITE = "31", "32", "30", "37"   # Discord ansi code block 支援的前景色
BAR = "█"
LIMIT = 1990                                       # Discord 單則訊息 2000 字上限

bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())
PERSISTENT_VIEW = None


def load_board():
    return json.loads(BOARD.read_text(encoding="utf-8"))


# ─────────────── 等寬排版工具（中文佔 2 格）───────────────
def dw(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def pad(s: str, width: int, right: bool = False) -> str:
    if dw(s) > width:                              # 超寬就截斷
        out = ""
        for ch in s:
            if dw(out + ch) > width:
                break
            out += ch
        s = out
    gap = " " * (width - dw(s))
    return gap + s if right else s + gap


def col(p) -> str:
    return RED if (p or 0) > 0 else GREEN if (p or 0) < 0 else GRAY


def sign(p) -> str:
    return "—" if p is None else f"{p:+.2f}%"


def paint(text: str, code: str) -> str:
    return f"\x1b[0;{code}m{text}\x1b[0m"


def bar(p) -> str:
    """用長條取代網頁版的顏色濃度：3% 以上滿格。"""
    if p is None:
        return ""
    n = round(min(abs(p) / 3.0, 1.0) * 8)
    return BAR * max(n, 1 if p else 0)


# ─────────────── 組推播文字 ───────────────
def board_text(board) -> str:
    themes = sorted(board.get("themes", []),
                    key=lambda t: -(t.get("avg_chg") if t.get("avg_chg") is not None else -99))
    futs = board.get("us_futures", [])
    ts = (board.get("updated_at") or "")[5:16]

    def theme_line(t):
        p = t.get("avg_chg")
        return (pad(t["name"], 12) + " "
                + paint(pad(sign(p), 7, right=True) + " " + pad(bar(p), 8), col(p))
                + " " + paint(f"{len(t.get('stocks', []))}檔", GRAY))

    head = [paint("台股題材族群熱力圖", WHITE) + "   " + paint(ts, GRAY),
            paint("-" * 33, GRAY)]
    body = [theme_line(t) for t in themes]

    # 美股夜盤：用虛線框獨立區隔
    rule = paint("+ " + "- " * 18 + "+", GRAY)
    tail = ["", rule, paint("  美股夜盤期貨 / 盤後連動", GRAY)]
    for f in futs:
        p = f.get("chg_pct")
        price = "—" if f.get("price") is None else f"{f['price']:,.2f}"
        tail.append("  " + pad(f["name"], 16) + " " + pad(price, 9, right=True)
                    + " " + paint(pad(sign(p), 7, right=True), col(p)))
    tail.append(rule)

    def wrap(lines):
        return "```ansi\n" + "\n".join(lines) + "\n```"

    msg = wrap(head + body + tail)
    if len(msg) > LIMIT and len(body) > 12:        # 族群太多就砍中段，保留最強與最弱各 6 個
        omitted = len(body) - 12
        body = body[:6] + [paint(f"  … 中間 {omitted} 個族群省略 …", GRAY)] + body[-6:]
        msg = wrap(head + body + tail)
    return msg


def stocks_text(theme) -> str:
    stocks = sorted(theme.get("stocks", []),
                    key=lambda s: -(s.get("chg_pct") if s.get("chg_pct") is not None else -99))
    L = [paint(theme["name"], WHITE) + "  "
         + paint(sign(theme.get("avg_chg")), col(theme.get("avg_chg"))),
         paint("-" * 35, GRAY)]
    for s in stocks:
        p = s.get("chg_pct")
        L.append(pad(s["id"], 5) + " " + pad(s["name"], 10) + " "
                 + pad(f"{s.get('price', 0):,.2f}", 9, right=True) + " "
                 + paint(pad(sign(p), 8, right=True), col(p)))
    return "```ansi\n" + "\n".join(L) + "\n```"


# ─────────────── 展開代表股（取代網頁版的「點方框」）───────────────
class ThemeSelect(discord.ui.Select):
    def __init__(self, themes):
        opts = [
            discord.SelectOption(
                label=t["name"][:100],
                value=t["name"][:100],
                description=f"平均 {sign(t.get('avg_chg'))} · {len(t.get('stocks', []))} 檔",
                emoji="🔴" if (t.get("avg_chg") or 0) >= 0 else "🟢",   # 台股慣例：紅漲綠跌
            )
            for t in themes[:25]                                        # Discord 上限 25 項
        ]
        super().__init__(placeholder="▾ 選擇族群，展開代表股…", options=opts,
                         custom_id="tw:theme_select")

    async def callback(self, itx: discord.Interaction):
        name = self.values[0]
        t = next((x for x in load_board().get("themes", []) if x["name"] == name), None)
        if not t:
            await itx.response.send_message(f"找不到「{name}」，盤面可能已更新。", ephemeral=True)
            return
        await itx.response.send_message(stocks_text(t), ephemeral=True)


class BoardView(discord.ui.View):
    def __init__(self, themes):
        super().__init__(timeout=None)              # 永久有效，重啟後仍可點
        self.add_item(ThemeSelect(themes))

    async def on_error(self, itx, error, item):     # 元件出錯時不要靜默吞掉
        traceback.print_exception(type(error), error, error.__traceback__)
        try:
            await itx.response.send_message(f"展開失敗：{error}", ephemeral=True)
        except Exception:
            pass


def fetch_and_render():
    """同步且耗時（抓資料 20 秒以上），呼叫端會丟到執行緒跑。

    注意：這裡**不能**建立 discord.ui.View。View 在 __init__ 會呼叫
    asyncio.get_running_loop() 來建 __stopped future，工作執行緒沒有事件迴圈
    就會拿到 None，之後 _dispatch_item() 會靜默丟棄所有互動（不報錯、不記錄）。
    """
    if AUTO_FETCH:
        try:
            fetch_data.build()
        except Exception as e:
            print(f"[warn] 抓取失敗，改用既有快照：{e}")
    board = load_board()
    themes = sorted(board.get("themes", []),
                    key=lambda t: -(t.get("avg_chg") if t.get("avg_chg") is not None else -99))
    return board_text(board), themes


# ─────────────── 指令與排程 ───────────────
@bot.tree.command(name="盤面", description="立刻推一次題材熱力圖與美股夜盤")
async def cmd_board(itx: discord.Interaction):
    await itx.response.defer()                      # 抓資料要 20 秒以上，先佔位
    content, themes = await asyncio.to_thread(fetch_and_render)   # 別卡住事件迴圈
    await itx.followup.send(content, view=BoardView(themes))      # View 在迴圈上建


@tasks.loop(time=PUSH_TIMES)
async def scheduled_push():
    if dt.datetime.now(TZ).weekday() >= 5:          # 週末不推
        return
    ch = bot.get_channel(CHANNEL_ID)
    if ch:
        content, themes = await asyncio.to_thread(fetch_and_render)
        await ch.send(content, view=BoardView(themes))
    else:
        print(f"[warn] 找不到頻道 {CHANNEL_ID}")


@bot.event
async def on_interaction(itx: discord.Interaction):
    d = itx.data or {}
    print(f"[interaction] type={itx.type.name} custom_id={d.get('custom_id')!r} "
          f"component_type={d.get('component_type')} values={d.get('values')} "
          f"msg={getattr(itx.message, 'id', None)}", flush=True)


@bot.event
async def on_ready():
    global PERSISTENT_VIEW
    PERSISTENT_VIEW = BoardView(load_board().get("themes", []) if BOARD.exists() else [])
    bot.add_view(PERSISTENT_VIEW)                   # 持有強參照，避免被回收
    await bot.tree.sync()
    if not scheduled_push.is_running():
        scheduled_push.start()
    print(f"[ok] 已登入 {bot.user}　推播頻道 {CHANNEL_ID}")


if __name__ == "__main__":
    if not TOKEN or not CHANNEL_ID:
        raise SystemExit("請先設定環境變數 DISCORD_TOKEN 與 CHANNEL_ID")
    bot.run(TOKEN)
