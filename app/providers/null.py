class NullProvider:
    """Sin IA: devuelve una plantilla. Nunca envía datos a ningún sitio."""

    name = "none"
    sends_data_off_device = False

    def generate(self, prompt: str, *, system: str | None = None, json_output: bool = False) -> str:
        return "Hola,\n\n[Escribe aquí la respuesta]\n\nUn saludo,"
