# 台股題材 × 美股夜盤儀表板

```
twstock-dashboard/
├─ index.html          # 單一檔前端（可獨立開啟，後端未啟動時走內建示範資料）
├─ server.py           # Flask：/api/board 盤面、/api/ask 新聞檢索＋Claude 問答
├─ fetch_data.py       # 抓 TWSE/TPEx OpenAPI + Yahoo Finance → data/board.json（給 cron 用）
├─ requirements.txt
├─ crontab.example     # 排程範例（Linux cron / Windows 工作排程器）
└─ data/board.json     # 產出的盤面快照
```

## 部署

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...                  # Windows: $env:ANTHROPIC_API_KEY="..."
python fetch_data.py                                  # 先產一份 data/board.json
python server.py                                      # → http://127.0.0.1:5000
```

未設 `ANTHROPIC_API_KEY` 也能跑，問答會退化成只列新聞標題。

### 正式環境

```bash
pip install gunicorn
gunicorn -w 2 -b 0.0.0.0:5000 server:app
crontab crontab.example      # 路徑改成自己的專案位置後套用
```

Nginx 反向代理時，把 `/` 與 `/api/` 都導到 5000 埠即可；`index.html` 內的 `API` 常數留空表示同源。

## 設計重點

| 需求 | 實作 |
|---|---|
| 題材熱力圖 | `THEMES` 字典定義族群→代表股，取算術平均漲跌幅；紅漲綠跌，色彩濃度依 \|漲跌幅\| 到 3% 飽和 |
| 點擊展開 | 點方框展開該族群代表股表格（代號／名稱／成交價／漲跌幅，依漲幅排序） |
| 美股夜盤 | 獨立 `.night` 區塊，`border: 2px dashed` 與台股盤面視覺隔離 |
| 手動更新 | 只有按「更新盤面」才帶 `?refresh=1` 即時重抓；60 秒節流防連點 |
| 新聞只在提問時爬 | 前端無背景輪詢；`/api/ask` 被呼叫時才打 Google News RSS 並送模型 |

## 常見調整

- **新增族群**：`fetch_data.py` 的 `THEMES` 加一行 `"族群名": ["代號", ...]`。
- **改成即時報價**：TWSE OpenAPI 是日收盤資料；要盤中即時可換 `https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_2330.tw`（每次限 50 檔，需節流）。
- **換模型**：`server.py` 的 `MODEL` 常數；`output_config.effort` 目前為 `medium`，要更深入的分析可調 `high`。
