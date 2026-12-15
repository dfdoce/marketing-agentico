// Conectores de sitio. Se inyecta en la pestaña del correo.
//
// Cada conector sabe leer y escribir en una web de correo concreta
// (Outlook Web, Gmail...). Todos exponen la misma interfaz:
//
//   matches(location)          -> true si el conector sirve para esta web
//   readMessages({ limit })    -> [{ external_id, thread_id, sender, recipients,
//                                    subject, body, received_at }]
//   createDraft({ to, subject, body, in_reply_to }) -> { draft_id? }
//
// Fase 1: la interfaz está definida pero todavía no hay ningún conector.
// Nunca debe existir una función de envío aquí.

(() => {
  const connectors = [
    // Ejemplo de registro:
    // { name: "outlook-web", matches: (l) => l.hostname.endsWith("outlook.office.com"),
    //   readMessages: async () => [...], createDraft: async () => ({}) },
  ];

  function pick() {
    return connectors.find((c) => c.matches(window.location)) || null;
  }

  window.__maBridge = {
    async run(action, args) {
      const c = pick();
      if (!c) {
        return { ok: false, error: `No hay conector para ${window.location.hostname}` };
      }
      try {
        if (action === "readMessages") return { ok: true, result: await c.readMessages(args || {}) };
        if (action === "createDraft") return { ok: true, result: await c.createDraft(args || {}) };
        return { ok: false, error: `Acción no permitida: ${action}` };
      } catch (e) {
        return { ok: false, error: String(e) };
      }
    },
  };
})();
