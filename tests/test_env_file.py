from pathlib import Path

from kamerachi.env_file import load_env, parse_env


def test_parse_env() -> None:
    text = (
        "# izoh\n\nCAM_PASSWORD=p@ss=1\nexport TELEGRAM_CHAT_ID = '-100'\n"
        'QUOTED="a b"\nbad line\n1BAD=x\nEMPTY=\n'
    )
    assert parse_env(text) == {
        "CAM_PASSWORD": "p@ss=1", "TELEGRAM_CHAT_ID": "-100", "QUOTED": "a b", "EMPTY": "",
    }


def test_system_env_wins_and_missing_file(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("﻿A=file\nB=file\n", encoding="utf-8")  # Notepad BOM bilan saqlaydi
    assert load_env(env, {"A": "system"}) == {"A": "system", "B": "file"}
    assert load_env(tmp_path / "yoq.env", {"X": "1"}) == {"X": "1"}


def test_unreadable_env_has_clear_error(tmp_path: Path, monkeypatch) -> None:
    import pytest

    env = tmp_path / ".env"
    env.write_text("A=1\n")

    def deny(*args, **kwargs):
        raise PermissionError

    monkeypatch.setattr(Path, "read_text", deny)
    with pytest.raises(ValueError, match="Administrator"):
        load_env(env, {})
