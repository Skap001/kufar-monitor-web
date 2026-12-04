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
    start = js.index("function sendData(")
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


def test_over_limit_payload_is_refused_with_reason(run_scenario):
    """Переполнение 4096 байт не должно уходить молча и не должно обрезаться.

    Проверяется поведением, а не текстом: харнесс подсовывает 2000 кириллических
    символов (maxlength=120 обходится вставкой/DevTools) и смотрит, что sendData
    не вызвался, окно не закрылось и пользователь увидел причину.
    """
    out = run_scenario("over-limit")

    assert out["sent"] == 0, "payload больше лимита всё-таки ушёл в Telegram"
    assert out["closed"] is False, "окно закрылось, хотя данные не отправлены"
    assert out["alerts"], "пользователю не объяснили, почему не отправилось"
    assert "длинн" in out["alerts"][0].lower(), out["alerts"][0]


def test_worst_case_payload_in_bytes_stays_under_limit(run_scenario):
    """Кириллица в UTF-8 — 2 байта на символ; лимит считается байтами.

    Максимум, который можно собрать формой: 120 кириллических символов запроса,
    категория и все 37 городов Минской области (location_ids).
    """
    out = run_scenario("behaviors")
    worst = out["worstCase"]

    assert worst["sent"] == 1, worst["alerts"]
    assert worst["cities"] >= 30
    assert worst["bytes"] < TELEGRAM_LIMIT, (
        f"максимальный payload {worst['bytes']} байт — не влезает в {TELEGRAM_LIMIT}"
    )
    assert out["cyrillic"]["bytes"] >= 2 * out["cyrillic"]["chars"], (
        "размер считается символами, а не байтами UTF-8"
    )
