(() => {
  if (window.__geminiImmersiveTranslateInjected) return;
  window.__geminiImmersiveTranslateInjected = true;

  const SESSION_KEY = "gemini-immersive-translate-on";
  const BLOCK_SELECTOR =
    "p, li, h1, h2, h3, h4, h5, h6, blockquote, dd, dt, figcaption, caption, summary, td, th";
  const SKIP_ANCESTOR_SELECTOR =
    "script, style, noscript, textarea, input, code, pre, [contenteditable], .notranslate, [translate='no']";

  let config = null;
  let enabled = false;
  let io = null;
  let mo = null;
  let pendingNodes = [];
  let flushTimer = null;

  function log(...args) {
    console.debug("[Gemini沉浸式翻譯]", ...args);
  }

  function getSessionState() {
    try {
      return window.sessionStorage.getItem(SESSION_KEY);
    } catch (_) {
      return null;
    }
  }
  function setSessionState(v) {
    try {
      window.sessionStorage.setItem(SESSION_KEY, v ? "1" : "0");
    } catch (_) {
      /* ignore */
    }
  }

  function isVisible(el) {
    if (!(el instanceof Element)) return false;
    if (el.offsetParent === null && getComputedStyle(el).position !== "fixed") return false;
    const style = getComputedStyle(el);
    return style.display !== "none" && style.visibility !== "hidden";
  }

  function isEligible(el) {
    if (!(el instanceof HTMLElement)) return false;
    if (el.dataset.geminiTranslated === "1" || el.dataset.geminiSkip === "1") return false;
    if (el.closest(SKIP_ANCESTOR_SELECTOR)) return false;
    // 避免處理內部還有其他候選區塊的容器（只挑葉節點段落）
    if (el.querySelector(BLOCK_SELECTOR)) return false;
    const text = el.textContent.replace(/\s+/g, " ").trim();
    if (text.length < 2) return false;
    if (!/[\p{L}\p{N}]/u.test(text)) return false;
    return true;
  }

  function collectCandidates(root) {
    const nodes = root.querySelectorAll(BLOCK_SELECTOR);
    const out = [];
    nodes.forEach((el) => {
      if (isEligible(el)) out.push(el);
    });
    return out;
  }

  function ensureObserver() {
    if (io) return io;
    io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            queueNode(entry.target);
            io.unobserve(entry.target);
          }
        });
      },
      { root: null, rootMargin: "200px 0px", threshold: 0.01 }
    );
    return io;
  }

  function queueNode(el) {
    if (el.dataset.geminiTranslated === "1") return;
    pendingNodes.push(el);
    scheduleFlush();
  }

  function scheduleFlush() {
    if (flushTimer) return;
    flushTimer = setTimeout(flushQueue, 150);
  }

  const MAX_BATCH_CHARS = 3000;
  const MAX_BATCH_ITEMS = 25;

  async function flushQueue() {
    flushTimer = null;
    if (pendingNodes.length === 0) return;

    const batch = [];
    let charCount = 0;
    while (pendingNodes.length && batch.length < MAX_BATCH_ITEMS) {
      const el = pendingNodes[0];
      const text = el.textContent.replace(/\s+/g, " ").trim();
      if (charCount + text.length > MAX_BATCH_CHARS && batch.length > 0) break;
      pendingNodes.shift();
      if (el.dataset.geminiTranslated === "1") continue;
      batch.push({ el, text });
      charCount += text.length;
    }

    if (pendingNodes.length > 0) scheduleFlush();
    if (batch.length === 0) return;

    try {
      const resp = await chrome.runtime.sendMessage({
        type: "TRANSLATE_BATCH",
        texts: batch.map((b) => b.text),
        model: config.model,
        targetLang: config.targetLang,
      });
      if (!resp || !resp.ok) {
        log("翻譯失敗：", resp?.error);
        showToast(resp?.error || "翻譯失敗，請確認 Gemini API Key 設定。");
        return;
      }
      resp.translations.forEach((translated, i) => applyTranslation(batch[i].el, translated));
    } catch (err) {
      log("訊息傳送失敗：", err);
    }
  }

  function applyTranslation(el, translated) {
    if (!el.isConnected) return;
    if (el.dataset.geminiTranslated === "1") return;
    el.dataset.geminiTranslated = "1";

    if (config.displayMode === "replace") {
      el.dataset.geminiOriginalHtml = el.innerHTML;
      el.textContent = translated;
      return;
    }

    const block = document.createElement("font");
    block.className = "gemini-immersive-translate-block notranslate";
    block.setAttribute("translate", "no");
    block.style.display = "block";
    block.style.color = config.textColor || "#4285f4";
    block.style.fontSize = `${config.fontScale || 100}%`;
    block.textContent = translated;
    el.appendChild(block);
  }

  function revertElement(el) {
    if (config.displayMode === "replace" && el.dataset.geminiOriginalHtml != null) {
      el.innerHTML = el.dataset.geminiOriginalHtml;
      delete el.dataset.geminiOriginalHtml;
    } else {
      el.querySelectorAll(":scope > .gemini-immersive-translate-block").forEach((b) => b.remove());
    }
    delete el.dataset.geminiTranslated;
  }

  function revertAll() {
    document.querySelectorAll('[data-gemini-translated="1"]').forEach(revertElement);
  }

  function scanAndObserve(root = document.body) {
    if (!root) return;
    const candidates = collectCandidates(root);
    const observer = ensureObserver();
    candidates.forEach((el) => observer.observe(el));
  }

  function startMutationObserver() {
    if (mo) return;
    mo = new MutationObserver((mutations) => {
      if (!enabled) return;
      for (const m of mutations) {
        m.addedNodes.forEach((node) => {
          if (node.nodeType === Node.ELEMENT_NODE) {
            if (node.matches?.(BLOCK_SELECTOR) && isEligible(node)) {
              ensureObserver().observe(node);
            } else {
              scanAndObserve(node);
            }
          }
        });
      }
    });
    mo.observe(document.body, { childList: true, subtree: true });
  }

  function stopMutationObserver() {
    mo?.disconnect();
    mo = null;
  }

  async function enableTranslation() {
    if (!config) config = await getConfig();
    if (!config.apiKey) {
      showToast("未設定 Gemini API Key，將改用免費的 Google 翻譯（品質較不穩定）。");
    }
    enabled = true;
    setSessionState(true);
    scanAndObserve(document.body);
    startMutationObserver();
  }

  function disableTranslation() {
    enabled = false;
    setSessionState(false);
    io?.disconnect();
    io = null;
    stopMutationObserver();
    pendingNodes = [];
    revertAll();
  }

  async function toggleTranslation() {
    if (enabled) disableTranslation();
    else await enableTranslation();
  }

  let toastTimer = null;
  function showToast(message) {
    let el = document.getElementById("gemini-immersive-translate-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "gemini-immersive-translate-toast";
      document.documentElement.appendChild(el);
    }
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 4000);
  }

  async function translateSelectionOnce(text) {
    if (!config) config = await getConfig();
    try {
      const resp = await chrome.runtime.sendMessage({
        type: "TRANSLATE_BATCH",
        texts: [text],
        model: config.model,
        targetLang: config.targetLang,
      });
      if (resp?.ok) {
        showToast(resp.translations[0]);
      } else {
        showToast(resp?.error || "翻譯失敗");
      }
    } catch (err) {
      showToast("翻譯失敗：" + err.message);
    }
  }

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === "TOGGLE_TRANSLATE") {
      toggleTranslation();
    } else if (message?.type === "GET_STATUS") {
      sendResponse({ enabled });
    } else if (message?.type === "TRANSLATE_SELECTION") {
      translateSelectionOnce(message.text);
    } else if (message?.type === "SET_TRANSLATE") {
      if (message.enabled) enableTranslation();
      else disableTranslation();
    }
    return true;
  });

  (async () => {
    config = await getConfig();
    const hostname = location.hostname;
    if (isDomainExcluded(hostname, config.excludedDomains)) return;

    const sessionState = getSessionState();
    if (sessionState === "1") {
      await enableTranslation();
    } else if (sessionState === null && config.triggerMode === "auto") {
      await enableTranslation();
    }
  })();
})();
