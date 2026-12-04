"""Контракт веб-аппа с ботом: ключи payload и расхождение справочников."""
import json
import re

import pytest

from conftest import BOT_DIR


# Поля payload бот читает двумя способами: напрямую `data.get("x")` и через
# проверяющие обёртки `_payload_str(data, "x")` / `_payload_int(data, "x")`.
# Обёртки появились в третьем аудите: значение из браузера может быть null,
# числом или объектом, и прямой .strip() падал. Для контракта важно имя поля,
# а не то, чем его достают.
FIELD_PATTERNS = (
    r'data\.get\("(\w+)"',
    r'_payload_str\(data, "(\w+)"',
    r'_payload_int\(data, "(\w+)"',
)


def payload_fields(body):
    """Имена полей payload, которые читает фрагмент кода."""
    found = set()
    for pattern in FIELD_PATTERNS:
        found |= set(re.findall(pattern, body))
    return found


def read_keys(bot_handlers):
    start = bot_handlers.index("async def handle_webapp_data")
    end = bot_handlers.find("@router.message", start + 10)
    body = bot_handlers[start:end if end > 0 else len(bot_handlers)]
    return payload_fields(body)


def test_bot_reads_only_what_webapp_sends(sent_payload_keys, bot_handlers):
    """Лишний ключ безобиден, отсутствующий — тихий дефолт вместо значения."""
    missing = read_keys(bot_handlers) - sent_payload_keys
    assert not missing, f"бот читает, апп не отправляет: {sorted(missing)}"


def test_payload_has_edit_id(sent_payload_keys):
    """Без edit_id бот не отличит правку поиска от создания нового."""
    assert "edit_id" in sent_payload_keys


def test_price_fields_are_numbers_in_payload(js):
    """Бот делает int(...) — строка из запятой дала бы ValueError и «❌ Ошибка» клиенту."""
    for field in ("price_min", "price_max"):
        m = re.search(rf"{field}:\s*Number\(([^)]*)\)", js)
        assert m, f"{field} отправляется не через Number()"


def test_categories_match_bot_copy(categories, bot_handlers):
    """Справочники аппа и бота — один источник. Слаги сравниваем по id."""
    path = BOT_DIR / "categories.json"
    if not path.exists():
        pytest.skip("нет categories.json в боте")
    bot = json.loads(path.read_text(encoding="utf-8"))

    app_map = {c["id"]: (c["slug"], c["name"], c["parent_id"]) for c in categories}
    bot_map = {c["id"]: (c["slug"], c["name"], c["parent_id"]) for c in bot}
    assert app_map.keys() == bot_map.keys(), "разный набор категорий"
    diff = [cid for cid in app_map if app_map[cid] != bot_map[cid]]
    assert not diff, f"расходятся категории: {diff[:5]}"


def test_regions_match_bot_copy(regions):
    path = BOT_DIR / "regions.json"
    if not path.exists():
        pytest.skip("нет regions.json в боте")
    bot = json.loads(path.read_text(encoding="utf-8"))
    assert regions == bot, "regions.json разошёлся с ботом — фильтр по городу поедет"


def test_categories_have_required_fields(categories):
    for c in categories:
        assert {"id", "name", "slug", "parent_id"} <= set(c), c
        assert c["slug"].strip() == c["slug"] and c["slug"], c


def test_region_cities_reference_existing_regions(regions):
    ids = {r["id"] for r in regions}
    for r in regions:
        if r.get("parent_id") not in (None, "", "0"):
            assert r["parent_id"] in ids, r


def test_webapp_sends_action(js, sent_payload_keys):
    """Без action бот не отличит мониторинг от анализа."""
    assert "action" in sent_payload_keys
    for call in ("monitor", "scan_query", "scan_category"):
        assert call in js, f"нет вызова sendData с action={call}"


def test_bot_reads_action(bot_handlers):
    """Бот обязан разбирать action, иначе анализ уйдёт в мониторинг."""
    assert 'data.get("action"' in bot_handlers


def scan_branch_body(bot_handlers):
    """Тело ветки анализа в handle_webapp_data: от разбора action до сохранения поиска."""
    start = bot_handlers.index('if action in ("scan_query", "scan_category")')
    end = bot_handlers.index('edit_id = data.get', start)
    return bot_handlers[start:end]


def bottom_bar_with_scan_buttons(html):
    """Фрагмент разметки от кнопки анализа до экрана списков."""
    assert 'id="scan-btn"' in html, "нет кнопки анализа по запросу"
    start = html.index('id="scan-btn"')
    return html[start: html.index("<!-- ЭКРАН СПИСКОВ -->", start)]


def test_analysis_note_states_location_and_filters_are_ignored(html, bot_handlers):
    """Анализ не читает локацию и фильтры — экран обязан это сказать.

    В handlers.py ветка scan_query/scan_category берёт из payload только query,
    category_slug, category_name и descriptions, а scan_query.preview(query)
    вообще не принимает ни город, ни цену, ни флаги. При этом форма отправляет
    их с любой кнопкой и молча показывает выбранные «Минск» и «Только с фото»:
    пользователь уверен, что фильтры учтены, и платит за чужой срез.
    """
    branch = scan_branch_body(bot_handlers)
    read_in_analysis = payload_fields(branch)
    assert read_in_analysis == {"query", "category_slug", "category_name", "descriptions"}, (
        "ветка анализа изменилась — пересмотри подсказку про фильтры: "
        f"{sorted(read_in_analysis)}"
    )

    bar = bottom_bar_with_scan_buttons(html)
    assert 'id="analysis-note"' in bar, (
        "рядом с кнопками анализа нет оговорки, что локация и фильтры не учитываются"
    )
    note = re.search(r'id="analysis-note"[^>]*>(.*?)</div>', bar, re.S)
    assert note, "не разобрал текст оговорки"
    text = re.sub(r"<[^>]+>", "", note.group(1)).lower()
    assert "беларус" in text and "фильтр" in text, text


def test_payload_field_names_match_bot_the_same_way(sent_payload_keys, bot_handlers):
    """Регистр и имена полей: поле, которое апп отправляет, а бот не читает — мёртвый вес.

    isLocSelected нужен только самому аппу при восстановлении формы (бот берёт
    location_display), поэтому он в списке исключений — но любое НОВОЕ поле,
    которое никто не читает, должно появляться здесь осознанно.
    """
    local_only = {"isLocSelected"}
    read = read_keys(bot_handlers)
    ignored = sent_payload_keys - read - local_only
    assert not ignored, f"апп отправляет поля, которых бот не читает: {sorted(ignored)}"

    action_literals = set(re.findall(r'data\.get\("action"\)[^)]*\)', bot_handlers))
    assert action_literals, "бот не разбирает action"
    assert 'action in ("scan_query", "scan_category")' in bot_handlers, (
        "бот сравнивает action с другими значениями (регистр?)"
    )
