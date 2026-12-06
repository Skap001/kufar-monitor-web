"""Поведение Mini App: payload, восстановление формы, состояние переключателей.

Проверяется исполнением настоящего инлайн-скрипта в node с минимальным DOM
(tests/webapp_harness.js). Статикой такие вещи не ловятся: ошибка в том,
*что именно* уходит боту и *что видит* пользователь.
"""
import base64
import json

import pytest


def edit_url(**overrides):
    """Ссылка, которую строит бот: ?edit_id=N&state=<base64url JSON>."""
    state = {
        "query": "",
        "price_min": 0,
        "price_max": 0,
        "category_slug": "telefony-i-planshety",
        "category_name": "Телефоны и планшеты",
        "location_ids": [],
        "location_slug": "drugie-goroda",
        "location_name": "Минская область, Другие города",
        "is_region": False,
        "isLocSelected": True,
        "location_display": "Минская область, Другие города",
        "is_free": False,
        "condition": "",
        "seller": "",
        "sort": "lst.d",
        "search_desc": False,
        "descriptions": True,
        "only_photo": False,
        "only_video": False,
        "exchange": False,
        "kufar_delivery": False,
        "kufar_payment": False,
        "kufar_installment": False,
    }
    state.update(overrides)
    encoded = base64.urlsafe_b64encode(
        json.dumps(state, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")
    return f"?edit_id=7&state={encoded}"


def test_page_survives_missing_telegram_api(run_scenario):
    """window.Telegram нет (CDN не загрузился, открыли в обычном браузере).

    Обращение `let tg = window.Telegram.WebApp` без страховки роня­ло весь
    инлайн-скрипт на первой строке: список категорий не грузился, кнопки
    мертвы, и даже собственная проверка «это окно открыто не через Telegram»
    в sendData не успевала выполниться.
    """
    out = run_scenario("no-telegram")

    assert out["loaded"], (
        "инлайн-скрипт не дожил до конца без Telegram API: "
        f"{out['error']}"
    )
    assert out["sent"] == 0, "без Telegram данные всё равно ушли"
    assert out["alerts"], "пользователю не сказали, почему ничего не отправлено"
    assert "Telegram" in out["alerts"][0]
    assert out["closed"] is False, "окно закрыли, хотя ничего не отправлено"


def test_edit_restore_keeps_the_same_region(run_scenario):
    """Слаг 'drugie-goroda' есть в каждой области — первый найденный неверный.

    Без уточнения по названию апп восстанавливал брестский узел (parent_id=1)
    вместо минского (parent_id=5), и сохранённый поиск молча уезжал
    в другую область: location_slug='brestskaya-obl-drugie'.
    """
    out = run_scenario("edit-restore", "--search=" + edit_url())

    assert out["selectedLocations"], "локация не восстановилась вовсе"
    loc = out["selectedLocations"][0]
    assert loc["parentId"] == "5", f"восстановлена чужая область: {loc}"
    # sendData переводит слаг области в кодовый Kufar-слаг (minskaja-oblast ->
    # minskaya-obl) — это не дефект, а нужный серверу формат
    assert out["payload"]["location_slug"] == "minskaya-obl-drugie", (
        f"поиск уйдёт в другую область: {out['payload']['location_slug']}"
    )
    assert out["payload"]["location_name"] == "Минская область, Другие города"


def test_edit_restore_shows_descriptions_toggle_removed():
    """Переключатель описаний убран из мини-аппа."""
    pytest.skip("описания включаются в боте после создания заказа")


def test_edit_restore_shows_descriptions_toggle(run_scenario):
    """Переключатель описаний убран из мини-аппа — проверка не нужна."""
    pytest.skip("описания включаются в боте после создания заказа")
    """«Собирать описания» включено в state, но галочка не отмечена.

    Пользователь видит выключенный переключатель, хотя filterState.descriptions
    = true и любой запуск анализа спишет вдвое больше объявлений.
    """
    out = run_scenario("edit-restore", "--search=" + edit_url(descriptions=True))

    assert out["filterDescriptions"] is True, "состояние описаний не восстановилось"
    assert out["descToggle"] is True, (
        "переключатель «Собирать описания» выглядит выключенным, "
        "хотя описания будут собираться (двойное списание)"
    )


def test_price_input_never_sends_null(run_scenario):
    """<input type=number> принимает 1e999: Number() -> Infinity -> null в JSON.

    Сервер делает int(data.get("price_min")) и падает с TypeError, после чего
    пользователь получает «❌ Не удалось прочитать данные поиска» и теряет
    весь поиск, а не только цену.
    """
    out = run_scenario("price-infinite")
    payload = out["payload"]

    assert payload["price_min"] is not None, (
        f"в payload ушёл null (сервер: int(None) -> TypeError): {out['raw']}"
    )
    assert isinstance(payload["price_min"], int)
    assert payload["price_min"] == 0
    nulls = [k for k, v in payload.items() if v is None and k != "edit_id"]
    assert not nulls, f"null в полях payload: {nulls}"


def test_typing_query_is_saved_to_draft(run_scenario):
    """Черновик не сохранял текст: oninput звал только updateMainDisplay().

    Пользователь открывал форму заново (new=1/обычный вход), вводил фильтры
    и категорию — а запрос, ради которого всё делалось, оказывался пустым.
    """
    out = run_scenario("draft-input")

    assert out["draft"], "набор текста вообще не создал черновик"
    draft = json.loads(out["draft"])
    assert draft["query"] == "кот", f"в черновике нет запроса: {draft.get('query')!r}"
    assert out["restoredQuery"] == "кот", "после перезагрузки текст не вернулся"


def test_descriptions_toggle_survives_reload(run_scenario):
    pytest.skip("переключатель описаний убран из мини-аппа: "
                "описания включаются в боте после создания заказа")
    """toggleDescriptions не звал saveDraft, а restoreDraft не читал descriptions.

    Выбор «собирать описания» (двойная цена анализа) исчезал после перезагрузки,
    а состояние filterState восстанавливалось без него.
    """
    out = run_scenario("draft-descriptions")

    assert out["beforeDescriptions"] is True, "переключатель не сработал"
    assert out["draft"], "нажатие на переключатель не создало черновик"
    assert out["draft"].get("descriptions") is True, (
        f"descriptions не попал в черновик: {out['draft']}"
    )
    assert out["restoredDescriptions"] is True, "после перезагрузки descriptions потерян"
    assert out["descToggle"] is True, "после перезагрузки галочка не отмечена"


def test_filter_toggle_in_search_syncs_main_screen(run_scenario):
    """Поиск по фильтрам менял только свой div: главный экран показывал старое.

    Пользователь искал «Возможен обмен», включал его в результатах поиска,
    уходил на главный экран — галочка не отмечена (визуально фильтра нет),
    а в payload exchange=true. Плюс фильтр не сохранялся в черновик.
    """
    out = run_scenario("filter-sync")

    assert "error" not in out, out.get("error")
    assert out["filterState"] is True, "переключатель в поиске фильтров не сработал"
    assert out["payloadExchange"] is True, "фильтр не попал в payload"
    assert out["mainCheckbox"] is True, (
        "галочка «Возможен обмен» на главном экране осталась снятой"
    )
    assert out["draftHasExchange"] is True, "фильтр не сохранился в черновик"


def test_saved_filters_come_back_checked(run_scenario):
    """restoreDraft восстанавливал filterState, но не отметки в разметке.

    Фильтры «Только с фото» и «Куфар Доставка» возвращались активными
    (бейдж «2»), но в аккордеоне выглядели выключенными — пользователь
    не видит, какие фильтры реально уйдут боту.
    """
    out = run_scenario("draft-filters")

    assert out["restored"]["only_photo"] is True
    assert out["restored"]["kufar_delivery"] is True
    assert out["markup"]["tg_photo"] is True, "«Только с фото» не отмечен после перезагрузки"
    assert out["markup"]["tg_dle"] is True, "«Куфар Доставка» не отмечен после перезагрузки"


def test_core_behaviors(run_scenario):
    """Базовые сценарии из брифа: пустой запрос, «все категории», только город.

    Тест-страж: дефектов здесь не нашлось, поведение фиксируется как эталон.
    """
    out = run_scenario("behaviors")

    assert out["empty"]["saveDisabled"] is True, "кнопка активна без запроса и категории"
    assert out["empty"]["sent"] == 0

    assert out["allCategories"]["slug"] == "", "пустая категория должна уходить пустым слагом"
    assert out["allCategories"]["name"] == "Все категории"
    assert out["allCategories"]["display"] == "📦 Все категории"

    assert out["cityOnly"]["saveDisabled"] is True, "мониторинг доступен без запроса и категории"
    assert out["cityOnly"]["sent"] == 0
    assert out["cityOnly"]["locationDisplay"] == "📍 Минская область, Борисов"

    assert out["cyrillic"]["sent"] == 1
    assert out["cyrillic"]["bytes"] > out["cyrillic"]["chars"], "кириллица не 2 байта на символ"
