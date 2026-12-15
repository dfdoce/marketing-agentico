# marketing-agentico

Puente entre agentes de IA y tu buzón de correo para automatizar tareas de marketing.
Funciona en tu ordenador: una API local guarda los correos en SQLite y una
extensión de Chrome hace de puente con la web del correo.

## Instalar o actualizar (Windows)

1. Clona el repositorio (o descárgalo) en una carpeta de tu equipo.
2. Haz doble clic en `instalar.cmd`.

El mismo instalador sirve para actualizar: vuelve a ejecutarlo cuando haya
cambios. Se encarga de:

- actualizar el código (`git pull`),
- instalar Python 3.12 con winget si no tienes Python 3.11 o superior,
- crear el entorno virtual e instalar las dependencias,
- crear `.env` con un token nuevo la primera vez (después respeta tu configuración),
- instalar Ollama y descargar un modelo local ligero (`qwen2.5:1.5b`, cabe bien en 16 GB);
  usa `instalar.cmd -SinOllama` para saltarte este paso,
- dejar la API arrancando sola al iniciar sesión, en `http://127.0.0.1:8765`,
- copiar el token al portapapeles y explicarte cómo cargar la extensión.

La extensión de Chrome se carga una vez a mano: `chrome://extensions`, activa
el modo de desarrollador, "Cargar descomprimida" y elige la carpeta `extension`.
Luego pega el token en sus opciones.

## Cómo funciona

```
Web del correo  <->  Extensión Chrome (conector de sitio)  <->  API local (FastAPI + SQLite)  <->  Proveedor de IA
```

- **Adaptadores de correo** (`app/adapters/`): interfaz común (`list_messages`,
  `get_message`, `create_draft`). El primero es el de la extensión del navegador,
  que no está atado a ninguna web concreta: cada web (Outlook, Gmail...) es un
  conector dentro de `extension/connectors.js`.
- **Proveedores de IA** (`app/providers/`), se elige con `MA_AI_PROVIDER`:
  - `none`: sin IA, devuelve una plantilla.
  - `ollama`: modelo local. Para migrar a un servidor con modelos mayores basta
    con cambiar `MA_OLLAMA_URL` y `MA_OLLAMA_MODEL`.
  - `claude_cli`: Claude Code instalado en tu ordenador, con tu suscripción.
    Pensado para uso individual y supervisado.
  - `claude_api`: API de Anthropic con `MA_ANTHROPIC_API_KEY`. Es la vía
    adecuada para procesos automáticos desatendidos.
- **Skills** (`skills/*.md`): instrucciones en Markdown para cada tarea.
- **Sin envío**: en esta fase solo se leen correos y se crean borradores.
  No existe ninguna función de envío.

## Privacidad

Por defecto nada sale del equipo. Si eliges un proveedor que envía datos fuera
(Claude, o Ollama en otro servidor), la API lo bloquea hasta que pongas
`MA_ALLOW_EXTERNAL=true` en `.env`. La API solo escucha en `127.0.0.1` y exige
el token en la cabecera `X-Bridge-Token`.

## API

| Método | Ruta | Para qué |
|---|---|---|
| GET | `/health` | Estado, proveedor de IA y si se permiten datos fuera |
| GET | `/messages`, `/messages/{id}` | Leer correos guardados |
| POST | `/messages/{id}/draft` | Generar un borrador con una skill (`push_to_mailbox` lo deja como borrador en el buzón) |
| GET | `/drafts`, `/skills` | Borradores generados y skills disponibles |
| POST | `/extension/messages` | La extensión envía los correos que lee |
| GET | `/extension/commands` | La extensión recoge órdenes pendientes |
| POST | `/extension/commands/{id}/result` | La extensión confirma el resultado |

## Desarrollo

```
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8765
```

## Pendiente

- Primer conector de sitio en la extensión (leer correos y crear borradores en la web del correo).
- Envío controlado y de bajo volumen (hasta ~1.000 correos al día), con revisión previa.
