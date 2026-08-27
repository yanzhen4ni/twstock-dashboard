importScripts("common.js");

const API_BASE = "https://generativelanguage.googleapis.com/v1beta/models";

// 簡單的併發限制佇列，避免同時打太多 Gemini API 請求
class RequestQueue {
  constructor(concurrency) {
    this.concurrency = concurrency;
    this.running = 0;
    this.queue = [];
  }
  setConcurrency(n) {
    this.concurrency = Math.max(1, n || 1);
  }
  push(taskFn) {
    return new Promise((resolve, reject) => {
      this.queue.push({ taskFn, resolve, reject });
      this._drain();
    });
  }
  _drain() {
    while (this.running < this.concurrency && this.queue.length > 0) {
      const { taskFn, resolve, reject } = this.queue.shift();
      this.running++;
      taskFn()
        .then(resolve, reject)
        .finally(() => {
          this.running--;
          this._drain();
        });
    }
  }
}

const queue = new RequestQueue(2);

function buildPrompt(texts, targetLangLabel) {
  return (
    `你是專業的網頁翻譯引擎。以下是一個 JSON 陣列，每個元素是網頁中的一段文字。` +
    `請將每一段文字翻譯成「${targetLangLabel}」，並依照原本的順序回傳一個長度完全相同的 JSON 字串陣列。\n` +
    `規則：\n` +
    `1. 只輸出 JSON 陣列本身，不要加任何說明文字或 markdown code fence。\n` +
    `2. 陣列長度必須與輸入完全一致，逐一對應翻譯，不可合併或省略任何一項。\n` +
    `3. 專有名詞、程式碼、URL、Email、數字與代號盡量保留原樣。\n` +
    `4. 若原文已經是「${targetLangLabel}」，直接原樣回傳該項。\n` +
    `5. 不要重新排序、不要加入原文陣列以外的內容。\n\n` +
    `輸入陣列：\n${JSON.stringify(texts)}`
  );
}

async function callGeminiTranslate({ texts, model, apiKey, targetLangLabel }) {
  if (!apiKey) {
    throw new Error("尚未設定 Gemini API Key，請先到擴充功能設定頁輸入。");
  }
  const url = `${API_BASE}/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(apiKey)}`;
  const body = {
    contents: [
      {
        role: "user",
        parts: [{ text: buildPrompt(texts, targetLangLabel) }],
      },
    ],
    generationConfig: {
      temperature: 0.2,
      response_mime_type: "application/json",
      response_schema: {
        type: "ARRAY",
        items: { type: "STRING" },
      },
    },
  };

  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!resp.ok) {
    let detail = "";
    try {
      const errJson = await resp.json();
      detail = errJson?.error?.message || "";
    } catch (_) {
      /* ignore */
    }
    if (resp.status === 400 && /API key/i.test(detail)) {
      throw new Error("Gemini API Key 無效，請確認設定頁的 Key 是否正確。");
    }
    if (resp.status === 429) {
      throw new Error("已超過 Gemini API 的速率限制，請稍後再試。");
    }
    throw new Error(`Gemini API 錯誤（${resp.status}）：${detail || resp.statusText}`);
  }

  const data = await resp.json();
  const finishReason = data?.candidates?.[0]?.finishReason;
  const textOut = data?.candidates?.[0]?.content?.parts?.map((p) => p.text || "").join("") || "";

  let translations;
  try {
    translations = JSON.parse(textOut);
  } catch (e) {
    throw new Error("Gemini 回傳格式無法解析，請稍後再試或更換模型。");
  }
  if (!Array.isArray(translations) || translations.length !== texts.length) {
    throw new Error(
      `Gemini 回傳的翻譯數量（${Array.isArray(translations) ? translations.length : "非陣列"}）與原文數量（${texts.length}）不符（finishReason=${finishReason || "n/a"}）。`
    );
  }
  return translations;
}

function langLabel(code) {
  const found = LANG_OPTIONS.find((l) => l.value === code);
  return found ? found.label : code;
}

// ---- 免費 Google 翻譯備援（沒有設定 Gemini API Key 時使用） ----
// 用的是瀏覽器擴充功能常見的公開 JSON 端點，不需要金鑰，但屬非官方介面，
// 品質、穩定度與速率限制都不保證，僅作為沒有 Gemini Key 時的備援方案。
const GOOGLE_TRANSLATE_ENDPOINT = "https://translate.googleapis.com/translate_a/single";

async function mapWithConcurrency(items, limit, fn) {
  const results = new Array(items.length);
  let cursor = 0;
  async function worker() {
    while (cursor < items.length) {
      const i = cursor++;
      results[i] = await fn(items[i], i);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker));
  return results;
}

async function translateOneGoogle(text, targetLang) {
  const params = new URLSearchParams({
    client: "gtx",
    sl: "auto",
    tl: targetLang,
    dt: "t",
    q: text,
  });
  const resp = await fetch(`${GOOGLE_TRANSLATE_ENDPOINT}?${params.toString()}`);
  if (!resp.ok) {
    throw new Error(`Google 翻譯錯誤（${resp.status}）`);
  }
  const data = await resp.json();
  const segments = data?.[0] || [];
  return segments.map((seg) => seg?.[0] || "").join("");
}

async function callGoogleTranslateFree(texts, targetLang) {
  return mapWithConcurrency(texts, 4, async (text) => {
    try {
      return await translateOneGoogle(text, targetLang);
    } catch (err) {
      console.warn("[Gemini沉浸式翻譯] Google 翻譯備援失敗，保留原文：", err.message);
      return text;
    }
  });
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || typeof message !== "object") return false;

  if (message.type === "TRANSLATE_BATCH") {
    (async () => {
      try {
        const config = await getConfig();
        const targetLang = message.targetLang || config.targetLang;

        if (!config.apiKey) {
          // 沒有設定 Gemini API Key（沒有「會員」金鑰）就退回免費 Google 翻譯
          const translations = await callGoogleTranslateFree(message.texts, targetLang);
          sendResponse({ ok: true, translations, engine: "google" });
          return;
        }

        queue.setConcurrency(config.maxConcurrency);
        const translations = await queue.push(() =>
          callGeminiTranslate({
            texts: message.texts,
            model: message.model || config.model,
            apiKey: config.apiKey,
            targetLangLabel: langLabel(targetLang),
          })
        );
        sendResponse({ ok: true, translations, engine: "gemini" });
      } catch (err) {
        sendResponse({ ok: false, error: err.message || String(err) });
      }
    })();
    return true; // 非同步回應
  }

  if (message.type === "TEST_API_KEY") {
    (async () => {
      try {
        const translations = await callGeminiTranslate({
          texts: ["Hello, world!"],
          model: message.model,
          apiKey: message.apiKey,
          targetLangLabel: langLabel(message.targetLang || "zh-TW"),
        });
        sendResponse({ ok: true, sample: translations[0] });
      } catch (err) {
        sendResponse({ ok: false, error: err.message || String(err) });
      }
    })();
    return true;
  }

  return false;
});

// 快捷鍵：切換目前分頁的沉浸式翻譯
chrome.commands?.onCommand.addListener(async (command) => {
  if (command !== "toggle-translate") return;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (tab?.id) {
    chrome.tabs.sendMessage(tab.id, { type: "TOGGLE_TRANSLATE" }).catch(() => {});
  }
});

// 右鍵選單：翻譯選取文字
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "gemini-translate-selection",
    title: "用 Gemini 翻譯選取的文字",
    contexts: ["selection"],
  });
});

chrome.contextMenus?.onClicked.addListener((info, tab) => {
  if (info.menuItemId === "gemini-translate-selection" && tab?.id && info.selectionText) {
    chrome.tabs.sendMessage(tab.id, {
      type: "TRANSLATE_SELECTION",
      text: info.selectionText,
    }).catch(() => {});
  }
});
