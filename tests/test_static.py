"""Статические инварианты страницы: ссылки на элементы, обработчики, синтаксис."""
import re
import subprocess

import pytest


def test_all_referenced_ids_exist(html):
    """getElementById('x') без id="x" — тихий null и мёртвая кнопка."""
    ids = set(re.findall(r'id="([\w-]+)"', html))
    used = set(re.findall(r"getElementById\('([\w-]+)'\)", html))
    created = set(re.findall(r"\.id\s*=\s*'([\w-]+)'", html))

    missing = used - ids - created
    assert not missing, f"элементов нет в разметке: {sorted(missing)}"


def test_all_inline_handlers_are_defined(html):
    """onclick="foo()" без function foo — кнопка не работает без ошибки в консоли."""
    funcs = set(re.findall(r"function\s+(\w+)\s*\(", html))
    referenced = set()
    for attr in re.findall(r'on\w+="([^"]+)"', html):
        m = re.match(r"\s*(\w+)\(", attr)
        if m:
            referenced.add(m.group(1))

    undefined = referenced - funcs
    assert not undefined, f"вызываются, но не объявлены: {sorted(undefined)}"


def test_inline_script_parses(js, node, tmp_path):
    """Ручная правка 885-строчного файла — единственный способ поймать опечатку до деплоя."""
    target = tmp_path / "inline.js"
    target.write_text(js, encoding="utf-8")
    proc = subprocess.run(
        [node, "--check", str(target)], capture_output=True, text=True, timeout=60
    )
    assert proc.returncode == 0, proc.stderr[-800:]


def test_user_input_never_goes_through_innerhtml(html):
    """Всё, что печатается из данных, идёт через innerText; innerHTML — только статика.

    Регрессия здесь = XSS в Mini App: содержимое подставляется в разметку
    рядом с кнопками, которые работают от имени бота.
    """
    for line in html.splitlines():
        if "innerHTML" not in line:
            continue
        body = line.split("innerHTML", 1)[1]
        assert "query" not in body, f"пользовательский ввод в innerHTML: {line.strip()}"
        assert ".value" not in body, f"значение поля в innerHTML: {line.strip()}"


def test_webapp_url_is_https_and_versioned(bot_handlers):
    """?v=NN — единственный способ сбросить кэш Pages после правки index.html."""
    m = re.search(r'WEBAPP_URL\s*=\s*"([^"]+)"', bot_handlers)
    assert m, "в боте не нашёл WEBAPP_URL"
    url = m.group(1)
    assert url.startswith("https://"), url
    assert re.search(r"[?&]v=?(\d+)", url), f"нет версии для сброса кэша: {url}"


def test_payload_is_serialized_once_and_sent_as_is(js):
    """Двойная сериализация даёт боту строку в строке и «❌ Ошибка» у клиента."""
    assert "JSON.stringify(data)" in js
    assert "sendData(payload)" in js
    assert 'sendData(JSON.stringify' not in js


def test_bottom_bar_does_not_cover_content(html):
    """На ПК три кнопки внизу перекрывали «Выбрать фильтры»."""
    import re
    for selector in (".main-content", ".filter-screen-content", ".list-container"):
        block = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", html)
        assert block, f"нет правила {selector}"
        body = block.group(1)
        pad = re.search(r"padding-bottom:\s*(\d+)px", body)
        if not pad:
            # сокращённая запись: padding: top right bottom left
            pad = re.search(r"padding:\s*\S+\s+\S+\s+(\d+)px", body)
        assert pad and int(pad.group(1)) >= 200, (
            f"{selector}: нижняя панель перекрывает контент ({body})"
        )


def test_all_three_actions_have_equal_styling(html):
    """Синяя только одна кнопка выглядела как «нажми меня» — уравняли."""
    import re
    buttons = re.findall(r'<button[^>]*onclick="sendData\(\'(\w+)\'\)"[^>]*>', html)
    assert set(buttons) == {"monitor", "scan_query", "scan_category"}, buttons
    assert 'style="background-color:var(--card_bg)' not in html, \
        "вторичный стиль у кнопок анализа остался"
