import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

TOKEN = "test-token"
HEADERS = {"X-Bridge-Token": TOKEN}


class FakeProvider:
    name = "fake"

    def __init__(self, off_device: bool = False):
        self.sends_data_off_device = off_device
        self.calls: list[tuple[str, str | None]] = []

    def generate(self, prompt, *, system=None):
        self.calls.append((prompt, system))
        return "Gracias por escribirnos."


def make_client(tmp_path, provider=None, **overrides):
    settings = Settings(
        db_path=tmp_path / "test.sqlite3",
        skills_dir=__import__("pathlib").Path("skills"),
        bridge_token=TOKEN,
        **overrides,
    )
    return TestClient(create_app(settings, provider=provider or FakeProvider()))


@pytest.fixture
def client(tmp_path):
    return make_client(tmp_path)
