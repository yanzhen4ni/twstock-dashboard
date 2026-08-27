# Gemini 沉浸式翻譯

一個仿「沉浸式翻譯（Immersive Translate）」的瀏覽器擴充功能，但翻譯引擎改用**你自己的 Google Gemini API Key**，不經過任何第三方伺服器。

## 功能

- 網頁雙語對照翻譯：在原文段落下方插入譯文，不破壞原本排版
- 也可切換成「僅顯示譯文」模式
- 手動觸發（點擴充功能圖示 / `Alt+T`）或設定成開啟頁面自動翻譯
- 選取文字後按右鍵「用 Gemini 翻譯選取的文字」，單句快速翻譯
- 使用 `IntersectionObserver` 只在文字捲動進入畫面時才翻譯，並用 `MutationObserver` 支援動態載入內容（SPA / 無限捲動頁面）
- 可設定：Gemini 模型、目標語言、譯文顏色與字級、併發請求數、不自動翻譯的網域清單
- API Key 只存在瀏覽器本機的 `chrome.storage.sync`，不會送到任何第三方後端
- **沒有設定 Gemini API Key 時，會自動改用免費的 Google 翻譯**（不需要金鑰的公開端點）當備援，讓沒申請 Key 的人也能先用；申請 Key 後會自動改用 Gemini 翻譯，品質與穩定度較佳

## 安裝（開發者模式載入）

1. 到 [Google AI Studio](https://aistudio.google.com/apikey) 申請一組免費的 Gemini API Key
2. 打開 Chrome（或 Edge / Brave）輸入 `chrome://extensions`
3. 右上角開啟「開發人員模式」
4. 點「載入未封裝項目」，選擇這個資料夾 `gemini-immersive-translate/`
5. 點擴充功能圖示 → 「設定」，貼上 API Key，按「測試連線」確認可用
6. 到任意網頁，點擴充功能圖示打開「此頁面翻譯」開關，或按 `Alt+T`

> 注意：這是 Manifest V3 擴充功能，主要針對 Chromium 系瀏覽器（Chrome / Edge / Brave）測試。Firefox 若要使用，`manifest.json` 的 `background` 欄位需改成 Firefox 慣用寫法。

## 檔案結構

```
gemini-immersive-translate/
├─ manifest.json      # 擴充功能設定
├─ common.js          # 共用預設值 / 工具函式
├─ background.js      # 呼叫 Gemini API、右鍵選單、快捷鍵
├─ content.js         # 掃描網頁段落、批次送翻譯、插入雙語結果
├─ content.css        # 譯文區塊與提示訊息樣式
├─ popup.html/js/css  # 工具列彈出視窗（開關、快速設定）
├─ options.html/js/css# 完整設定頁（API Key、模型、樣式…）
└─ icons/             # 擴充功能圖示（預留單色方塊，可自行替換）
```

## 運作方式

1. `content.js` 用 `TreeWalker`/`querySelectorAll` 找出頁面上的段落級元素（`p`、`li`、標題、`td` 等），排除 `script`/`style`/`code`/`pre`/`contenteditable`/`notranslate` 等區塊。
2. 用 `IntersectionObserver` 讓元素進入可視範圍附近時才加入待翻譯佇列，並依字數/數量批次打包。
3. 透過 `chrome.runtime.sendMessage` 把整批文字傳給 `background.js`。
4. `background.js` 組成一個提示詞，帶上目標語言，並用 Gemini 的 `response_schema`（`ARRAY of STRING`）要求模型回傳與輸入等長的 JSON 陣列，逐一對應貼回頁面。
5. 依設定顯示成「原文 + 譯文」或「取代成譯文」。

## 已知限制

- 依賴 Gemini 的 JSON 結構化輸出；若網站文字量極大，會產生較多 API 呼叫，請留意你的 Gemini 用量/費用
- 免費 Google 翻譯備援用的是非官方公開端點，沒有 SLA，可能被限流或格式改變而失敗；失敗時該段落會保留原文，不影響其他段落
- 目前圖示是暫時的單色方塊，可自行用任何圖片編輯器換成正式圖示（16/48/128 px PNG）
- 尚未做離線快取或跨頁面翻譯記憶，重新整理頁面會重新翻譯（同一分頁的翻譯開關狀態會保留在 `sessionStorage`）
