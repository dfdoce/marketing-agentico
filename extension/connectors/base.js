// Registro de conectores de sitio y utilidades comunes.
// Se inyecta en la pestaña del correo antes que los conectores concretos.
//
// Cada conector sabe leer y escribir en una web de correo concreta y expone:
//
//   name
//   matches(location)          -> true si el conector sirve para esta web
//   readMessages({ limit })    -> [{ external_id, thread_id, sender, recipients,
//                                    subject, body, received_at }]
//   createDraft({ to, subject, body, in_reply_to }) -> { ... }
//
// Ningún conector puede enviar correos. `MA.click` se niega a pulsar
// cualquier botón cuya etiqueta parezca de envío.

(() => {
  if (window.MA) return; // ya inyectado en esta pestaña

  const SEND_LABEL = /^\s*(enviar|send|envoyer|senden|inviare)\b/i;

  const MA = {
    connectors: [],

    register(connector) {
      MA.connectors = MA.connectors.filter((c) => c.name !== connector.name);
      MA.connectors.push(connector);
    },

    pick(location) {
      return MA.connectors.find((c) => c.matches(location)) || null;
    },

    sleep(ms) {
      return new Promise((r) => setTimeout(r, ms));
    },

    // Espera a que fn() devuelva algo "truthy" o lanza un error.
    async waitFor(fn, { timeout = 8000, interval = 100, what = "elemento" } = {}) {
      const start = Date.now();
      for (;;) {
        const value = fn();
        if (value) return value;
        if (Date.now() - start > timeout) throw new Error(`No aparece: ${what}`);
        await MA.sleep(interval);
      }
    },

    text(el) {
      return (el && (el.innerText ?? el.textContent) || "").replace(/​/g, "").trim();
    },

    label(el) {
      return (el && (el.getAttribute("aria-label") || el.getAttribute("title") || MA.text(el))) || "";
    },

    // Primer elemento visible que cumple el selector y, opcionalmente, cuya
    // etiqueta casa con la expresión regular.
    find(selector, labelRe, root = document) {
      for (const el of root.querySelectorAll(selector)) {
        if (!labelRe || labelRe.test(MA.label(el))) return el;
      }
      return null;
    },

    click(el) {
      if (!el) throw new Error("No hay elemento que pulsar");
      if (SEND_LABEL.test(MA.label(el))) throw new Error("Bloqueado: este conector nunca envía correos");
      el.click();
    },

    // Escribe en un campo de texto o en un editor contenteditable de forma
    // que la web (React) se entere del cambio.
    typeInto(el, value) {
      el.focus();
      if (el.isContentEditable) {
        const ok = document.execCommand && document.execCommand("insertText", false, value);
        if (!ok) {
          el.textContent = value;
          el.dispatchEvent(new InputEvent("input", { bubbles: true, data: value, inputType: "insertText" }));
        }
        return;
      }
      const proto = Object.getPrototypeOf(el);
      const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
      if (setter) setter.call(el, value);
      else el.value = value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    },

    async run(action, args) {
      const c = MA.pick(window.location);
      if (!c) return { ok: false, error: `No hay conector para ${window.location.hostname}` };
      try {
        if (action === "readMessages") return { ok: true, result: await c.readMessages(args || {}) };
        if (action === "createDraft") return { ok: true, result: await c.createDraft(args || {}) };
        return { ok: false, error: `Acción no permitida: ${action}` };
      } catch (e) {
        return { ok: false, error: String((e && e.message) || e) };
      }
    },
  };

  window.MA = MA;
  window.__maBridge = { run: MA.run };
})();
