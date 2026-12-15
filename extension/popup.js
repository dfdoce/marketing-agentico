const status = (t) => (document.getElementById("status").textContent = t);

async function activeTabId() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab.id;
}

document.getElementById("use").onclick = async () => {
  await chrome.runtime.sendMessage({ type: "useThisTab", tabId: await activeTabId() });
  status("Pestaña guardada.");
};

document.getElementById("sync").onclick = async () => {
  const res = await chrome.runtime.sendMessage({ type: "syncNow", tabId: await activeTabId() });
  status(res.ok ? `Leídos: ${res.result.ingested}` : `Error: ${res.error}`);
};
