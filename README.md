# marketing-agentico

Puente entre agentes de IA y Outlook Web para automatizar tareas de marketing.

## Arquitectura prevista

- **Python + FastAPI**: API que expone las acciones de correo a los agentes.
- **SQLite**: estado local (mensajes procesados, colas, registros).
- **Skills en Markdown** (`skills/`): instrucciones que definen qué hace cada agente.
- **Adaptadores intercambiables** (`app/adapters/`): capa de acceso a Outlook Web que se puede sustituir sin tocar el resto.

## Estructura

```
app/            Código de la API
app/adapters/   Adaptadores para Outlook Web
skills/         Skills de los agentes en Markdown
tests/          Pruebas
```

## Estado

Repositorio recién creado. Aún no hay código.
