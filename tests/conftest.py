"""Фикстуры тестов веб-аппа.

Приложение — один index.html с инлайн-JS, поэтому тесты статические:
разметка и скрипт разбираются как текст. Никакой сети и DOM.
"""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

WEB_DIR = pathlib.Path(__file__).resolve().parents[1]
BOT_DIR = WEB_DIR.parent / "kufar_bot_dev"   # контракт проверяем с рабочей копией
TESTS_DIR = pathlib.Path(__file__).resolve().parent
HARNESS = TESTS_DIR / "webapp_harness.js"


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


@pytest.fixture(scope="session")
def run_scenario(node, js, tmp_path_factory):
    """Выполнить сценарий харнесса: реальный инлайн-скрипт + фейковый DOM.

    Статический разбор не отвечает на вопросы «какой именно payload ушёл»
    и «что увидит пользователь», поэтому поведение проверяется исполнением.
    """
    js_file = tmp_path_factory.mktemp("inline") / "inline.js"
    js_file.write_text(js, encoding="utf-8")

    def _run(scenario, *flags):
        proc = subprocess.run(
            [node, str(HARNESS), str(js_file), str(WEB_DIR), scenario, *flags],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        assert proc.returncode == 0, f"харнесс упал: {proc.stderr[-1500:]}"
        return json.loads(proc.stdout)

    return _run
