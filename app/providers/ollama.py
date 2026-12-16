import httpx

from .base import is_local_url


class OllamaProvider:
    """Modelo servido por Ollama, en este equipo o en un servidor."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_s: float = 120):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s

    @property
    def sends_data_off_device(self) -> bool:
        return not is_local_url(self.base_url)

    def generate(self, prompt: str, *, system: str | None = None, json_output: bool = False) -> str:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system or "",
            "stream": False,
        }
        if json_output:
            payload["format"] = "json"
        resp = httpx.post(
            f"{self.base_url}/api/generate",
            json=payload,
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        return resp.json().get("response", "").strip()
