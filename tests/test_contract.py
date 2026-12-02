"""Контракт веб-аппа с ботом: ключи payload и расхождение справочников."""
import json
import re

import pytest

from conftest import BOT_DIR


def read_keys(bot_handlers):
    start = bot_handlers.index("async def handle_webapp_data")
    end = bot_handlers.find("@router.message", start + 10)
    body = bot_handlers[start:end if end > 0 else len(bot_handlers)]
    return set(re.findall(r'data\.get\("(\w+)"', body))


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
