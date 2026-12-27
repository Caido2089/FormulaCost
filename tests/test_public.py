"""Проверки состава репозитория и архива сборки."""

from pathlib import Path
import subprocess
import pytest


def test_public_tree():
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").is_dir():
        pytest.skip("Распакованный архив без Git")
    paths = (
        subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode("utf8").strip("\0").split("\0")
    )
    for path in paths:
        assert not path.startswith(("data/", ".build/", ".venv/", "backups/"))
        assert not path.lower().endswith(
            (".db", ".sqlite", ".exe", ".log", ".json", ".lnk", ".zip", ".env")
        )
        if path.endswith((".py", ".md", ".js", ".ps1", ".yml")):
            body = (root / path).read_text("utf8")
            assert ("C:" + chr(92) + "Users" + chr(92)).lower() not in body.lower()
            assert "github_" + "pat_" not in body
