import subprocess


class ClaudeCLIProvider:
    """Claude Code instalado en este ordenador, en modo no interactivo.

    Usa la sesión y la suscripción del usuario. Adecuado para uso individual
    y supervisado; para procesos desatendidos usa `claude_api`.
    """

    name = "claude_cli"
    sends_data_off_device = True

    def __init__(self, cli_path: str = "claude", timeout_s: int = 120):
        self.cli_path = cli_path
        self.timeout_s = timeout_s

    def generate(self, prompt: str, *, system: str | None = None, json_output: bool = False) -> str:
        cmd = [self.cli_path, "-p", "--output-format", "text"]
        if system:
            cmd += ["--append-system-prompt", system]
        proc = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            timeout=self.timeout_s,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"claude terminó con código {proc.returncode}: {proc.stderr.strip()}")
        return proc.stdout.strip()
