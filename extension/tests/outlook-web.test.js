// Prueba el conector de Outlook Web contra una página simulada.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";

const here = new URL("..", import.meta.url);
const BASE = readFileSync(new URL("connectors/base.js", here), "utf8");
const OUTLOOK = readFileSync(new URL("connectors/outlook-web.js", here), "utf8");

const PAGE = `
<div role="navigation">
  <button aria-label="Correo nuevo">Correo nuevo</button>
</div>
<div role="listbox" aria-label="Lista de mensajes">
  <div role="option" data-convid="conv-1" aria-selected="true">
    <span title="ana@cliente.com">Ana García</span>
    <span>Presupuesto campaña Navidad</span>
    <span>10:32</span>
    <span>Hola, ¿nos pasáis precio para...</span>
  </div>
  <div role="option" data-convid="conv-2" aria-selected="false">
    <span title="Luis Pérez <luis@otro.es>">Luis Pérez</span>
    <span>Marketing de enero</span>
    <span>lun 15/12</span>
    <span>Te mando el calendario</span>
  </div>
</div>
<div role="main">
  <div role="heading" aria-level="2">Presupuesto campaña Navidad</div>
  <span>Ana García &lt;ana@cliente.com&gt;</span>
  <div role="document">Hola, ¿nos pasáis precio para la campaña de Navidad? Gracias.</div>
  <button aria-label="Responder">Responder</button>
  <button aria-label="Responder a todos">Responder a todos</button>
  <button aria-label="Enviar">Enviar</button>
</div>`;

function setup(host = "outlook.office.com") {
  const dom = new JSDOM(`<body>${PAGE}</body>`, { url: `https://${host}/mail/`, runScripts: "outside-only" });
  const { window } = dom;
  window.CSS = { escape: (s) => String(s).replace(/["\\]/g, "\\$&") };
  window.eval(BASE);
  window.eval(OUTLOOK);
  return window;
}

// Simula lo que hace Outlook al pulsar botones: abrir el editor.
function wireCompose(window, { reply }) {
  const doc = window.document;
  const sent = [];
  const open = () => {
    const box = doc.createElement("div");
    box.innerHTML = reply
      ? '<div role="textbox" contenteditable="true" aria-label="Cuerpo del mensaje"></div>'
      : `<div role="textbox" contenteditable="true" aria-label="Para"></div>
         <input aria-label="Agregar un asunto" />
         <div role="textbox" contenteditable="true" aria-label="Cuerpo del mensaje"></div>`;
    // jsdom no implementa isContentEditable.
    for (const el of box.querySelectorAll("[contenteditable]")) {
      Object.defineProperty(el, "isContentEditable", { value: true });
    }
    setTimeout(() => doc.body.appendChild(box), 50);
  };
  doc.querySelector('[aria-label="Responder"]').addEventListener("click", open);
  doc.querySelector('[aria-label="Correo nuevo"]').addEventListener("click", open);
  doc.querySelector('[aria-label="Enviar"]').addEventListener("click", () => sent.push(true));
  return sent;
}

test("solo se activa en dominios de Outlook", async () => {
  assert.equal(setup().MA.pick({ hostname: "outlook.office.com" }).name, "outlook-web");
  assert.equal(setup().MA.pick({ hostname: "mail.google.com" }), null);
  const res = await setup("example.com").__maBridge.run("readMessages", {});
  assert.equal(res.ok, false);
});

test("lee la lista y el cuerpo completo del correo abierto", async () => {
  const window = setup();
  const res = await window.__maBridge.run("readMessages", { limit: 10 });
  assert.equal(res.ok, true, res.error);
  const [a, b] = res.result;
  assert.equal(a.external_id, "conv-1");
  assert.equal(a.sender, "ana@cliente.com");
  assert.equal(a.subject, "Presupuesto campaña Navidad");
  assert.equal(a.received_at, "10:32");
  assert.match(a.body, /campaña de Navidad\? Gracias\./); // cuerpo completo, no el extracto
  assert.equal(b.sender, "luis@otro.es");
  assert.equal(b.subject, "Marketing de enero"); // "Marketing" no se confunde con "mar(tes)"
  assert.equal(b.received_at, "lun 15/12");
  assert.equal(b.body, "Te mando el calendario");
});

test("crea un borrador de respuesta sin enviarlo", async () => {
  const window = setup();
  const sent = wireCompose(window, { reply: true });
  const res = await window.__maBridge.run("createDraft", { body: "Gracias, Ana.", in_reply_to: "conv-1" });
  assert.equal(res.ok, true, res.error);
  assert.equal(res.result.mode, "reply");
  const editor = window.document.querySelector('[aria-label="Cuerpo del mensaje"]');
  assert.equal(editor.textContent, "Gracias, Ana.");
  assert.equal(sent.length, 0);
});

test("crea un borrador nuevo con destinatarios y asunto", async () => {
  const window = setup();
  wireCompose(window, { reply: false });
  const res = await window.__maBridge.run("createDraft", {
    to: ["a@x.com", "b@y.com"],
    subject: "Novedades",
    body: "Hola",
  });
  assert.equal(res.ok, true, res.error);
  const doc = window.document;
  assert.equal(doc.querySelector('[aria-label="Para"]').textContent, "a@x.com; b@y.com;");
  assert.equal(doc.querySelector('[aria-label="Agregar un asunto"]').value, "Novedades");
  assert.equal(doc.querySelector('[aria-label="Cuerpo del mensaje"]').textContent, "Hola");
});

test("falla con un mensaje claro si el correo no está en la lista", async () => {
  const res = await setup().__maBridge.run("createDraft", { body: "x", in_reply_to: "no-existe" });
  assert.equal(res.ok, false);
  assert.match(res.error, /no está visible/);
});

test("nunca pulsa un botón de enviar", () => {
  const window = setup();
  const btn = window.document.querySelector('[aria-label="Enviar"]');
  assert.throws(() => window.MA.click(btn), /nunca envía/);
});
