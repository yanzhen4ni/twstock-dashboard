// 共用常數與工具（以 <script> 標籤方式載入，非 ES module，避免額外打包流程）

const GEMINI_DEFAULTS = {
  apiKey: "",
  model: "gemini-2.5-flash",
  targetLang: "zh-TW",
  displayMode: "bilingual", // 'bilingual' | 'replace'
  triggerMode: "manual", // 'auto' | 'manual'
  textColor: "#4285f4",
  fontScale: 100, // 百分比，相對原文字級
  excludedDomains: [], // 不自動翻譯的網域清單
  maxConcurrency: 2,
};

const LANG_OPTIONS = [
  { value: "zh-TW", label: "繁體中文" },
  { value: "zh-CN", label: "简体中文" },
  { value: "en", label: "English" },
  { value: "ja", label: "日本語" },
  { value: "ko", label: "한국어" },
  { value: "vi", label: "Tiếng Việt" },
  { value: "th", label: "ภาษาไทย" },
  { value: "fr", label: "Français" },
  { value: "de", label: "Deutsch" },
  { value: "es", label: "Español" },
];

const MODEL_OPTIONS = [
  { value: "gemini-2.5-flash", label: "Gemini 2.5 Flash（推薦：快速／便宜）" },
  { value: "gemini-2.5-flash-lite", label: "Gemini 2.5 Flash-Lite（最省成本）" },
  { value: "gemini-2.5-pro", label: "Gemini 2.5 Pro（品質較佳，較慢／較貴）" },
  { value: "gemini-2.0-flash", label: "Gemini 2.0 Flash" },
];

async function getConfig() {
  const stored = await chrome.storage.sync.get(GEMINI_DEFAULTS);
  return { ...GEMINI_DEFAULTS, ...stored };
}

function isDomainExcluded(hostname, excludedDomains) {
  if (!hostname || !Array.isArray(excludedDomains)) return false;
  return excludedDomains.some((d) => {
    const domain = d.trim().toLowerCase();
    if (!domain) return false;
    return hostname === domain || hostname.endsWith("." + domain);
  });
}
