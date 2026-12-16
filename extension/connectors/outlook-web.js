// Conector para Outlook en la web (Microsoft 365 y Outlook.com).
//
// Outlook no publica una API para la página, así que el conector lee y
// escribe en la propia interfaz. Usa atributos estables (roles ARIA,
// data-convid, etiquetas en español e inglés) en vez de clases CSS, que
// cambian a menudo. Si Microsoft cambia la interfaz, lo normal es que solo
// haya que tocar SEL y LABELS.
//
// Lectura: la lista visible de la bandeja (sin abrir nada, así no se marcan
// como leídos) y el cuerpo completo del correo que tengas abierto.
// Escritura: crea borradores, nuevos o como respuesta. Nunca envía.

(() => {
  const MA = window.MA;
  if (!MA) return;

  const HOSTS = ["outlook.office.com", "outlook.office365.com", "outlook.cloud.microsoft", "outlook.live.com"];

  const SEL = {
    listItem: '[role="option"][data-convid]',
    selectedItem: '[role="option"][data-convid][aria-selected="true"]',
    readingPane: '[role="main"]',
    readingSubject: '[role="heading"]',
    readingBody: '[role="document"]',
    buttons: 'button, [role="button"], [role="menuitem"]',
    editor: '[role="textbox"][contenteditable="true"]',
    toField: '[role="textbox"][contenteditable="true"], input',
    subjectField: "input",
  };

  const LABELS = {
    newMail: /^(correo nuevo|nuevo correo|nuevo mensaje|new mail|new message|new email)\b/i,
    reply: /^(responder|reply)$/i,
    to: /^(para|to)\b/i,
    subject: /(asunto|subject)/i,
    body: /(cuerpo|body)/i,
  };

  const EMAIL = /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i;
  const DAY = "(lun|mar|mié|mie|jue|vie|sáb|sab|dom|mon|tue|wed|thu|fri|sat|sun)";
  const TIME = new RegExp(
    `^(${DAY}\\.?\\s+)?(\\d{1,2}[:.]\\d{2}(\\s*[ap]\\.?\\s?m\\.?)?|\\d{1,2}[/.-]\\d{1,2}([/.-]\\d{2,4})?)$` +
      `|^(${DAY}|ayer|yesterday|hoy|today)\\.?$`,
    "i",
  );

  // Textos de los elementos "hoja" (sin hijos), en orden.
  function leafTexts(el) {
    const out = [];
    for (const node of el.querySelectorAll("*")) {
      if (node.children.length === 0) {
        const t = MA.text(node);
        if (t) out.push(t);
      }
    }
    return out.length ? out : MA.text(el).split("\n").map((s) => s.trim()).filter(Boolean);
  }

  function emailIn(el) {
    const titled = [...el.querySelectorAll("[title]")].find((n) => EMAIL.test(n.getAttribute("title")));
    if (titled) return titled.getAttribute("title").match(EMAIL)[0];
    const m = MA.text(el).match(EMAIL);
    return m ? m[0] : null;
  }

  function parseListItem(item) {
    const id = item.getAttribute("data-convid");
    const lines = leafTexts(item);
    const timeIdx = lines.findIndex((l) => TIME.test(l));
    const rest = lines.filter((_, i) => i !== timeIdx);
    const senderName = rest[0] || null;
    return {
      external_id: id,
      thread_id: id,
      sender: emailIn(item) || senderName,
      recipients: [],
      subject: rest[1] || null,
      body: rest.slice(2).join("\n") || null,
      received_at: timeIdx >= 0 ? lines[timeIdx] : null,
    };
  }

  function readOpenMessage() {
    const selected = document.querySelector(SEL.selectedItem);
    const pane = document.querySelector(SEL.readingPane);
    if (!selected || !pane) return null;
    const body = pane.querySelector(SEL.readingBody);
    if (!body) return null;
    const subject = pane.querySelector(SEL.readingSubject);
    return {
      id: selected.getAttribute("data-convid"),
      subject: MA.text(subject) || null,
      sender: emailIn(pane),
      body: MA.text(body),
    };
  }

  async function readMessages({ limit = 50 } = {}) {
    const items = [...document.querySelectorAll(SEL.listItem)].slice(0, limit);
    if (!items.length) throw new Error("No veo la lista de correos. Abre la bandeja de entrada en Outlook.");
    const messages = items.map(parseListItem);
    const open = readOpenMessage();
    if (open) {
      const m = messages.find((x) => x.external_id === open.id);
      if (m) {
        m.body = open.body || m.body;
        m.subject = open.subject || m.subject;
        m.sender = open.sender || m.sender;
      }
    }
    return messages;
  }

  function findButton(re) {
    return MA.find(SEL.buttons, re);
  }

  function findEditor() {
    const editors = [...document.querySelectorAll(SEL.editor)];
    return editors.find((e) => LABELS.body.test(MA.label(e))) || null;
  }

  async function createReplyDraft({ body, in_reply_to }) {
    const item = document.querySelector(`${SEL.listItem}[data-convid="${CSS.escape(in_reply_to)}"]`);
    if (!item) throw new Error("El correo al que respondo no está visible en la lista de Outlook.");
    MA.click(item);
    await MA.waitFor(() => readOpenMessage()?.id === in_reply_to, { what: "el correo abierto" });
    MA.click(await MA.waitFor(() => findButton(LABELS.reply), { what: "el botón Responder" }));
    const editor = await MA.waitFor(findEditor, { what: "el editor de la respuesta" });
    MA.typeInto(editor, body);
    return { mode: "reply", status: "draft_open" };
  }

  async function createNewDraft({ to = [], subject, body }) {
    MA.click(await MA.waitFor(() => findButton(LABELS.newMail), { what: "el botón Correo nuevo" }));
    const toField = await MA.waitFor(() => MA.find(SEL.toField, LABELS.to), { what: "el campo Para" });
    if (to.length) MA.typeInto(toField, to.join("; ") + ";");
    const subjectField = await MA.waitFor(
      () =>
        [...document.querySelectorAll(SEL.subjectField)].find(
          (i) => LABELS.subject.test(i.getAttribute("aria-label") || "") || LABELS.subject.test(i.getAttribute("placeholder") || ""),
        ),
      { what: "el campo Asunto" },
    );
    if (subject) MA.typeInto(subjectField, subject);
    const editor = await MA.waitFor(findEditor, { what: "el cuerpo del mensaje" });
    MA.typeInto(editor, body);
    return { mode: "new", status: "draft_open" };
  }

  MA.register({
    name: "outlook-web",
    matches: (loc) => HOSTS.includes(loc.hostname),
    readMessages,
    async createDraft(args) {
      if (!args || !args.body) throw new Error("Falta el cuerpo del borrador");
      const result = args.in_reply_to ? await createReplyDraft(args) : await createNewDraft(args);
      // Outlook guarda el borrador solo a los pocos segundos; lo dejamos abierto
      // para que lo revises y lo envíes tú.
      await MA.sleep(1500);
      return result;
    },
    // Expuesto para los tests.
    _internals: { parseListItem, readOpenMessage, SEL, LABELS },
  });
})();
