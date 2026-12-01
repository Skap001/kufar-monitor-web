"""Фикстуры тестов веб-аппа.

Приложение — один index.html с инлайн-JS, поэтому тесты статические:
разметка и скрипт разбираются как текст. Никакой сети и DOM.
"""
import json
import pathlib
import re
import shutil

import pytest

WEB_DIR = pathlib.Path(__file__).resolve().parents[1]
BOT_DIR = WEB_DIR.parent / "kufar_bot_dev"   # контракт проверяем с рабочей копией


@pytest.fixture(scope="session")
def html():
    return (WEB_DIR / "index.html").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def js(html):
    """Только инлайн-скрипты, без подключённого telegram-web-app.js."""
    blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S)
    return "\n".join(blocks)


@pytest.fixture(scope="session")
def categories():
    return json.loads((WEB_DIR / "categories.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def regions():
    return json.loads((WEB_DIR / "regions.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def sent_payload_keys(js):
    """Ключи объекта, который уходит в Telegram.WebApp.sendData()."""
    start = js.index("const data = {")
    block = js[start: js.index("};", start)]
    return set(re.findall(r"^\s*(\w+):", block, re.M))


@pytest.fixture(scope="session")
def bot_handlers():
    path = BOT_DIR / "handlers.py"
    if not path.exists():
        pytest.skip("рядом нет kufar_bot_dev — контракт с ботом не проверить")
    return path.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def node():
    path = shutil.which("node")
    if not path:
        pytest.skip("node не установлен")
    return path
