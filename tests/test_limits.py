"""Границы Telegram WebApp: sendData принимает не больше 4096 байт."""
import json
import re

import pytest

TELEGRAM_LIMIT = 4096


def worst_case_payload(regions):
    """Максимальный payload: категория + регион со всеми городами + пустой запрос."""
    parent_ids = {r["id"] for r in regions}
    regions_only = [r for r in regions if r.get("parent_id") in (None, "", "0")]
    biggest = max(
        regions_only,
        key=lambda r: sum(1 for c in regions if c.get("parent_id") == r["id"]),
    )
    city_ids = [c["id"] for c in regions if c.get("parent_id") == biggest["id"]]

    return {
        "edit_id": None,
        "query": "",
        "category_slug": "mobilnye-telefony",
        "category_name": "Мобильные телефоны",
        "location_ids": city_ids,
        "location_slug": "",
        "location_name": "",
        "is_region": True,
        "isLocSelected": True,
        "location_display": biggest["name"],
        "price_min": 0,
        "price_max": 0,
        "is_free": False,
        "condition": "",
        "seller": "",
        "sort": "lst.d",
        "search_desc": False,
        "only_photo": False,
        "only_video": False,
        "exchange": False,
        "kufar_delivery": False,
        "kufar_payment": False,
        "kufar_installment": False,
    }


def payload_bytes(payload):
    return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def test_overhead_leaves_room_for_query(regions):
    base = worst_case_payload(regions)
    size = payload_bytes(base)
    assert size < TELEGRAM_LIMIT, f"сам конверт уже {size} байт"
    assert TELEGRAM_LIMIT - size > 500, (
        f"на текст запроса остаётся {TELEGRAM_LIMIT - size} байт — "
        f"кириллицей это {((TELEGRAM_LIMIT - size) // 2)} символов"
    )


def send_body(js):
    start = js.index("function sendData()")
    return js[start: js.index("function resetAll()", start)]


def test_query_length_is_bounded(html, js):
    """Длинная вставка не должна пробивать лимит 4096 байт."""
    field = re.search(r'id="query"[^>]*', html).group(0)
    assert "maxlength" in field.lower(), "нет ограничения на длину запроса"

    body = send_body(js)
    assert re.search(r"(byteLength|TextEncoder)", body), "размер payload не считается"
    assert str(TELEGRAM_LIMIT) in body, "нет сравнения с лимитом Telegram"
    assert body.index(str(TELEGRAM_LIMIT)) < body.index("sendData(payload)"), (
        "проверка размера должна быть до отправки"
    )


def test_send_failure_is_reported_to_user(js):
    body = send_body(js)
    assert "try" in body and "catch" in body, "нет обработки ошибки отправки"
    assert re.search(r"showAlert|alert\(", body), "нет сообщения пользователю"
