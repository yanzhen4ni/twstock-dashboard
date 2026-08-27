function populateSelect(select, options, selected) {
  select.innerHTML = "";
  options.forEach((opt) => {
    const el = document.createElement("option");
    el.value = opt.value;
    el.textContent = opt.label;
    if (opt.value === selected) el.selected = true;
    select.appendChild(el);
  });
}

function setResult(el, message, ok) {
  el.textContent = message;
  el.classList.remove("ok", "error");
  el.classList.add(ok ? "ok" : "error");
}

async function load() {
  const config = await getConfig();

  document.getElementById("apiKey").value = config.apiKey;
  populateSelect(document.getElementById("model"), MODEL_OPTIONS, config.model);
  populateSelect(document.getElementById("targetLang"), LANG_OPTIONS, config.targetLang);
  document.getElementById("displayMode").value = config.displayMode;
  document.getElementById("triggerMode").value = config.triggerMode;
  document.getElementById("textColor").value = config.textColor;
  document.getElementById("fontScale").value = config.fontScale;
  document.getElementById("maxConcurrency").value = config.maxConcurrency;
  document.getElementById("excludedDomains").value = (config.excludedDomains || []).join("\n");
}

function collectForm() {
  return {
    apiKey: document.getElementById("apiKey").value.trim(),
    model: document.getElementById("model").value,
    targetLang: document.getElementById("targetLang").value,
    displayMode: document.getElementById("displayMode").value,
    triggerMode: document.getElementById("triggerMode").value,
    textColor: document.getElementById("textColor").value,
    fontScale: Number(document.getElementById("fontScale").value) || 100,
    maxConcurrency: Number(document.getElementById("maxConcurrency").value) || 2,
    excludedDomains: document
      .getElementById("excludedDomains")
      .value.split("\n")
      .map((s) => s.trim())
      .filter(Boolean),
  };
}

document.getElementById("save").addEventListener("click", async () => {
  const values = collectForm();
  await chrome.storage.sync.set(values);
  setResult(document.getElementById("saveResult"), "已儲存！", true);
});

document.getElementById("testKey").addEventListener("click", async () => {
  const resultEl = document.getElementById("testResult");
  const values = collectForm();
  if (!values.apiKey) {
    setResult(resultEl, "請先輸入 API Key", false);
    return;
  }
  resultEl.textContent = "測試中…";
  resultEl.classList.remove("ok", "error");
  const resp = await chrome.runtime.sendMessage({
    type: "TEST_API_KEY",
    apiKey: values.apiKey,
    model: values.model,
    targetLang: values.targetLang,
  });
  if (resp?.ok) {
    setResult(resultEl, `連線成功！範例翻譯：「${resp.sample}」`, true);
  } else {
    setResult(resultEl, resp?.error || "連線失敗", false);
  }
});

load();
