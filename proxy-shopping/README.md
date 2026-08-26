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
7. **買家**確認收到 → 訂單完成，款項邏輯上該撥給代買家與賣家（實際撥款目前是後台人工流程，見下方「金流串接說明」）。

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
| `PAYMENT_PROVIDER` | `mock`（預設，開發測試用）｜`stripe`｜`newebpay`（藍新，見下方，建議台灣正式上線用） |
| `STRIPE_SECRET_KEY` / `STRIPE_PUBLISHABLE_KEY` / `STRIPE_WEBHOOK_SECRET` | 要用 Stripe 收款時才需要，見下方 |
| `NEWEBPAY_MERCHANT_ID` / `NEWEBPAY_HASH_KEY` / `NEWEBPAY_HASH_IV` / `NEWEBPAY_ENV` | 要用藍新收款時才需要，見下方 |
| `SITE_URL` | 對外網址，callback 與驗證信連結會用到 |

## 金流串接說明（重要）

專案內建 `app/payments/` 抽象層，目前有三種實作：

- **Mock（預設）**：不會有任何真實金錢往來，買家點「前往付款」會導到站內模擬付款頁，
  按下「模擬付款成功」即視為付款完成。**這是為了讓整個流程可以直接測試，正式上線前必須換成真的金流。**
- **Stripe**：`PAYMENT_PROVIDER=stripe` 並填入 `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` 後啟用，
  使用 Stripe Checkout 收款，訂單成立後導向 Stripe 託管的付款頁；付款完成由 Stripe 送出的
  webhook（打到 `/orders/stripe/webhook`）通知系統，系統才會把訂單標記為已付款。
  需要在 Stripe 後台把這個網址設定成 webhook endpoint，並訂閱 `checkout.session.completed` 事件。
- **藍新科技 NewebPay（推薦，台灣正式上線用）**：`PAYMENT_PROVIDER=newebpay` 並填入
  `NEWEBPAY_MERCHANT_ID` / `NEWEBPAY_HASH_KEY` / `NEWEBPAY_HASH_IV` 後啟用。

  **為什麼選這家**：這是一個多方分潤的媒合平台——買家的錢最後要分給代買家、賣家、平台三方，
  依電子支付機構管理條例，這類「代收轉付」原則上得透過有牌照的第三方支付，不能自己直接
  收款轉手（否則等同無照經營電子支付業務）。藍新有專門給媒合平台用的「平台商金流模組」＋
  「價金保管」服務：買家付的錢由合作的華南銀行履約保證圈存，符合你設定的撥款條件後才撥款，
  這正好同時解決了「第三方監管／履約保證」跟「收款方身分／銀行帳戶驗證」——後者是由持牌的
  藍新做 KYC，平台不需要自己驗證代買家/賣家的銀行帳戶真偽。

  **目前串接到哪個程度**：`app/payments/newebpay_provider.py` 完整實作了「買家付款」這段——
  標準 MPG 收銀台流程（AES-256-CBC 加密 + SHA256 檢查碼，這是藍新公開多年的通用規格，
  也是坊間各語言 SDK 的共同做法），付款完成的背景通知會驗證簽章後把訂單標成已付款。
  這段邏輯有自我一致性測試（`tests/test_newebpay_provider.py`：加解密 round-trip、
  簽章驗證、竄改偵測），但因為我這邊沒有藍新的真實沙盒帳密，**沒有實際打過他們的伺服器**，
  正式使用前務必自己申請沙盒帳號完整測過一輪付款＋通知，核對欄位名稱與 Gateway 網址
  是否與藍新當下最新文件一致。

  **還沒做、也做不到的部分**：把訂單金額依比例「分帳撥款」給代買家與賣家——這需要跟藍新
  簽約成為特約商店、申請「平台商金流模組」後才會拿到對應的分帳 API 規格（一般公開文件
  不包含這段，我沒辦法在沒簽約的情況下取得或猜測這份規格）。在那之前，撥款先用後台的
  「標記已撥款」功能：管理員在藍新後台或用銀行轉帳把錢人工付給代買家與賣家後，
  回到 `/admin/orders` 手動標記，`Order.payout_confirmed` 只是記錄這件事，不會真的轉帳。

  若要串接其他金流（如綠界 ECPay），可以參考 `newebpay_provider.py` 或 `stripe_provider.py`
  的寫法，在 `app/payments/` 底下新增一個實作 `create_checkout()` / `parse_webhook()` 的
  provider，並在 `app/payments/__init__.py` 的 `get_provider()` 依設定回傳。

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
`tests/test_flow.py` 用 Flask test client 跑過一次完整流程（註冊 → 上架 → 發需求 → 報價 → 接受 → 付款 → 完成），
`tests/test_newebpay_provider.py` 驗證藍新金流加解密邏輯本身自洽（無法測試真的打過藍新伺服器，見上方說明）。

## 正式部署

```bash
pip install gunicorn
gunicorn -w 2 -b 0.0.0.0:8000 run:app
```

建議在前面加 Nginx 反向代理並設定 HTTPS；`DATABASE_URL` 換成 PostgreSQL；
把 `SECRET_KEY` 換成隨機字串並妥善保管；正式收款前務必把 `PAYMENT_PROVIDER` 換成
真的金流並完整測試過退款/失敗等情境。
