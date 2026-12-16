// Service worker: habla con la API local y con la pestaña del correo.

const DEFAULTS = { apiUrl: "http://127.0.0.1:8765", token: "", mailTabId: null };
const POLL_MINUTES = 0.5;
const CONNECTOR_FILES = ["connectors/base.js", "connectors/outlook-web.js"];

async function config() {
  return { ...DEFAULTS, ...(await chrome.storage.local.get(Object.keys(DEFAULTS))) };
}

async function api(path, options = {}) {
  const { apiUrl, token } = await config();
  const resp = await fetch(`${apiUrl}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Bridge-Token": token, ...(options.headers || {}) },
  });
  if (!resp.ok) throw new Error(`${resp.status} ${await resp.text()}`);
  return resp.json();
}

async function runInTab(tabId, action, args) {
  await chrome.scripting.executeScript({ target: { tabId }, files: CONNECTOR_FILES });
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId },
    func: (a, b) => window.__maBridge.run(a, b),
    args: [action, args],
  });
  return result;
}

async function syncMessages(tabId, limit = 50) {
  const res = await runInTab(tabId, "readMessages", { limit });
  if (!res.ok) return res;
  const out = await api("/extension/messages", { method: "POST", body: JSON.stringify(res.result) });
  return { ok: true, result: out };
}

async function processCommands() {
  const { token, mailTabId } = await config();
  if (!token || mailTabId == null) return;
  let commands;
  try {
    commands = await api("/extension/commands");
  } catch (e) {
    console.warn("API no disponible:", e);
    return;
  }
  for (const cmd of commands) {
    let res;
    try {
      if (cmd.kind === "create_draft") res = await runInTab(mailTabId, "createDraft", cmd.payload);
      else if (cmd.kind === "fetch_messages") res = await syncMessages(mailTabId, cmd.payload.limit);
      else res = { ok: false, error: `Orden desconocida: ${cmd.kind}` };
    } catch (e) {
      // Por ejemplo, si se ha cerrado la pestaña del correo.
      res = { ok: false, error: String((e && e.message) || e) };
    }
    await api(`/extension/commands/${cmd.id}/result`, {
      method: "POST",
      body: JSON.stringify({ ok: !!res.ok, result: res.ok ? res.result || {} : { error: res.error } }),
    });
  }
}

chrome.runtime.onInstalled.addListener(() => chrome.alarms.create("poll", { periodInMinutes: POLL_MINUTES }));
chrome.runtime.onStartup.addListener(() => chrome.alarms.create("poll", { periodInMinutes: POLL_MINUTES }));
chrome.alarms.onAlarm.addListener((a) => a.name === "poll" && processCommands());

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  (async () => {
    if (msg.type === "useThisTab") {
      await chrome.storage.local.set({ mailTabId: msg.tabId });
      reply({ ok: true });
    } else if (msg.type === "syncNow") {
      reply(await syncMessages(msg.tabId));
    }
  })().catch((e) => reply({ ok: false, error: String(e) }));
  return true;
});
