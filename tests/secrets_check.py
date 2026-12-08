"""The secrets test: no key reaches any file a session writes."""

from pathlib import Path

KEYS = ("ZHIPU_API_KEY", "LANGSMITH_API_KEY")
FAKE_KEYS = {
    "ZHIPU_API_KEY": "zhipu-secret-0123456789abcdef",
    "LANGSMITH_API_KEY": "lsv2_pt_secret_0123456789abcdef",
}


def plant_keys(monkeypatch) -> None:
    """Puts recognisable fake keys in the environment."""
    for name, value in FAKE_KEYS.items():
        monkeypatch.setenv(name, value)


def files_with_keys(folder: Path) -> list[str]:
    """Every file under `folder` holding a planted key; empty is good."""
    def holds_a_key(path: Path) -> bool:
        text = path.read_text(errors="replace")
        return any(key in text for key in FAKE_KEYS.values())

    return sorted(
        str(path.relative_to(folder))
        for path in folder.rglob("*")
        if path.is_file() and holds_a_key(path)
    )
