# 代購媒合平台

買家發布代購需求，代買家回覆報價與所需天數，買家接受後成立訂單並付款。
訂單金額三方拆分：**代買家 40%／賣家 50%／平台 10%**（可在後台調整）。

## 角色與流程

1. **賣家**上架商品（名稱、價格、庫存）。
2. **買家**發布需求（想買什麼、預算參考、希望收到日期）。
3. **代買家**瀏覽開放中的需求，引用某個賣家商品，填寫預計天數送出報價。
   系統會依「賣家 50%」自動反推總價：`買家總額 = 賣家商品價格 × 數量 ÷ 賣家分潤比例`，
   確保賣家一定拿到他自己設定的金額，代買家與平台再依比例抽成。
4. **買家**接受某個報價 → 系統成立訂單，其餘報價自動標記未採用。
5. **買家**付款（金流見下方）。
6. **代買家**標記「採購中」（可略過直接讓買家確認完成）。
7. **買家**確認收到 → 訂單完成，款項邏輯上撥付給代買家與賣家（實際撥款仍需搭配金流商的分帳/撥款功能，見下方說明）。

後台（管理員）可看使用者、需求/報價/訂單列表、財務總覽，並可調整三方分潤比例。

## 快速開始

```bash
cd proxy-shopping
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # 依需要修改 SECRET_KEY 等設定

export FLASK_APP=run.py
flask db upgrade           # 建立資料表（第一次要先 flask db init，此專案已附上 migrations/）
flask create-admin admin@example.com yourpassword --name 管理員

python run.py               # http://127.0.0.1:5000
```

## 環境變數（`.env`，見 `.env.example`）

| 變數 | 說明 |
|---|---|
| `SECRET_KEY` | Flask session / CSRF / 驗證信 token 簽章用，正式環境務必改成隨機字串 |
| `DATABASE_URL` | 留空預設用專案目錄下的 SQLite；正式環境建議用 PostgreSQL |
| `SHOPPER_SHARE` / `SELLER_SHARE` / `PLATFORM_SHARE` | 三方分潤比例，總和須為 1（後台也可即時調整，優先於這裡的設定） |
| `MAIL_SERVER` 等 | 站內信 SMTP 設定；`MAIL_SERVER` 或 `MAIL_USERNAME` 留空時，Email 驗證連結只會印在 server log，不會中斷註冊流程（方便本機測試） |
| `PAYMENT_PROVIDER` | `mock`（預設，開發測試用，無真實金流）或 `stripe` |
| `STRIPE_SECRET_KEY` / `STRIPE_PUBLISHABLE_KEY` / `STRIPE_WEBHOOK_SECRET` | 要用 Stripe 收款時才需要，見下方 |
| `SITE_URL` | 對外網址，Stripe callback 與驗證信連結會用到 |

## 金流串接說明（重要）

專案內建 `app/payments/` 抽象層，目前有兩種實作：

- **Mock（預設）**：不會有任何真實金錢往來，買家點「前往付款」會導到站內模擬付款頁，
  按下「模擬付款成功」即視為付款完成。**這是為了讓整個流程可以直接測試，正式上線前必須換成真的金流。**
- **Stripe**：`PAYMENT_PROVIDER=stripe` 並填入 `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` 後啟用，
  使用 Stripe Checkout 收款，訂單成立後導向 Stripe 託管的付款頁；付款完成由 Stripe 送出的
  webhook（打到 `/orders/stripe/webhook`）通知系統，系統才會把訂單標記為已付款。
  需要在 Stripe 後台把這個網址設定成 webhook endpoint，並訂閱 `checkout.session.completed` 事件。

  若要串接台灣本地更常用的金流（綠界、藍新等），可以參考 `app/payments/stripe_provider.py`
  的寫法，在 `app/payments/` 底下新增一個實作 `create_checkout()` / `parse_webhook()` 的 provider，
  並在 `app/payments/__init__.py` 的 `get_provider()` 依設定回傳。

**注意**：目前的「撥款」只是把每個訂單該分給代買家/賣家多少錢算好並記錄在 `Order` 資料表，
真正把錢轉給代買家與賣家的銀行帳戶（分帳/撥款），需要依你選用的金流商另外串接他們的
「代收轉付」或「分帳」API（例如 Stripe Connect），這部分需要你申請對應的商家帳號後再串接，
目前程式沒有假造這一段，避免誤導成已經可以真的把錢轉出去。

## 帳號與身分驗證

- Email + 密碼註冊，密碼以 `werkzeug.security` 雜湊儲存。
- 註冊時可複選角色（買家／代買家／賣家），同一個帳號可以身兼多個角色。
- Email 驗證使用有時效性的簽章 token（24 小時內有效），未設定 SMTP 時驗證連結會印在 server log，
  方便本機開發測試；正式上線請設定 `MAIL_SERVER` / `MAIL_USERNAME` / `MAIL_PASSWORD`。
- 目前**沒有**手機簡訊驗證（需要额外申請 Twilio 等簡訊服務帳號才能做，不在這次範圍內）。

## 測試

```bash
pip install pytest
pytest tests/ -v
```

`tests/test_split.py` 驗證三方分潤金額計算是否正確（含「錢有沒有憑空消失」的檢查），
`tests/test_flow.py` 用 Flask test client 跑過一次完整流程（註冊 → 上架 → 發需求 → 報價 → 接受 → 付款 → 完成）。

## 正式部署

```bash
pip install gunicorn
gunicorn -w 2 -b 0.0.0.0:8000 run:app
```

建議在前面加 Nginx 反向代理並設定 HTTPS；`DATABASE_URL` 換成 PostgreSQL；
把 `SECRET_KEY` 換成隨機字串並妥善保管；正式收款前務必把 `PAYMENT_PROVIDER` 換成
真的金流並完整測試過退款/失敗等情境。
