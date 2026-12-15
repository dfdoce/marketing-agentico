const fields = ["apiUrl", "token"];

chrome.storage.local.get(fields).then((v) => {
  document.getElementById("apiUrl").value = v.apiUrl || "http://127.0.0.1:8765";
  document.getElementById("token").value = v.token || "";
});

document.getElementById("save").onclick = async () => {
  await chrome.storage.local.set(Object.fromEntries(fields.map((f) => [f, document.getElementById(f).value.trim()])));
  document.getElementById("status").textContent = "Guardado.";
};
