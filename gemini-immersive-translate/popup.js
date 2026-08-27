async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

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

async function init() {
  const config = await getConfig();

  document.getElementById("apiWarning").classList.toggle("hidden", !!config.apiKey);

  const quickLang = document.getElementById("quickLang");
  populateSelect(quickLang, LANG_OPTIONS, config.targetLang);
  quickLang.addEventListener("change", async () => {
    await chrome.storage.sync.set({ targetLang: quickLang.value });
  });

  const quickMode = document.getElementById("quickMode");
  quickMode.value = config.displayMode;
  quickMode.addEventListener("change", async () => {
    await chrome.storage.sync.set({ displayMode: quickMode.value });
  });

  const toggleSwitch = document.getElementById("toggleSwitch");
  const tab = await getActiveTab();

  if (tab?.id) {
    try {
      const status = await chrome.tabs.sendMessage(tab.id, { type: "GET_STATUS" });
      toggleSwitch.checked = !!status?.enabled;
    } catch (_) {
      toggleSwitch.checked = false;
    }
  }

  toggleSwitch.addEventListener("change", async () => {
    if (tab?.id) {
      try {
        await chrome.tabs.sendMessage(tab.id, {
          type: "SET_TRANSLATE",
          enabled: toggleSwitch.checked,
        });
      } catch (_) {
        // content script 可能還沒注入（例如 chrome:// 頁面），忽略
      }
    }
  });

  document.getElementById("openOptions").addEventListener("click", () => {
    chrome.runtime.openOptionsPage();
  });
  document.getElementById("openOptionsFromWarning").addEventListener("click", (e) => {
    e.preventDefault();
    chrome.runtime.openOptionsPage();
  });
}

init();
