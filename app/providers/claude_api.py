import httpx

API_URL = "https://api.anthropic.com/v1/messages"


class ClaudeAPIProvider:
    """API de Anthropic con clave propia. Vía recomendada para automatizar."""

    name = "claude_api"
    sends_data_off_device = True

    def __init__(self, api_key: str, model: str, max_tokens: int = 1024, timeout_s: float = 120):
        if not api_key:
            raise ValueError("Falta MA_ANTHROPIC_API_KEY para usar claude_api")
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s

    def generate(self, prompt: str, *, system: str | None = None, json_output: bool = False) -> str:
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            body["system"] = system
        resp = httpx.post(
            API_URL,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=body,
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        parts = resp.json().get("content", [])
        return "".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
