/*
 * Харнесс для поведенческих тестов index.html.
 *
 * Зачем: приложение — один инлайн-скрипт без модулей. Единственный способ
 * проверить реальное поведение (какой payload уходит, что видит пользователь,
 * что происходит без Telegram API) — выполнить этот скрипт в node с
 * минимальным фейковым DOM. Никакой сети: fetch('categories.json'|'regions.json')
 * читает файлы с диска.
 *
 * Запуск: node webapp_harness.js <inline.js> <dir> <scenario> [--search=...] [--no-tg]
 * Результат: JSON в stdout.
 */
const fs = require("fs");
const path = require("path");

const jsPath = process.argv[2];
const htmlDir = process.argv[3];
const scenario = process.argv[4] || "load";
const flags = process.argv.slice(5);
const search = (flags.find((f) => f.startsWith("--search=")) || "").slice(9);
const withTelegram = !flags.includes("--no-tg");

const code = fs.readFileSync(jsPath, "utf8");
const html = fs.readFileSync(path.join(htmlDir, "index.html"), "utf8");
const files = {
  "categories.json": JSON.parse(fs.readFileSync(path.join(htmlDir, "categories.json"), "utf8")),
  "regions.json": JSON.parse(fs.readFileSync(path.join(htmlDir, "regions.json"), "utf8")),
};

// --- фейковый DOM -----------------------------------------------------------
function makeEl(id) {
  const el = {
    id: id,
    value: "",
    innerText: "",
    innerHTML: "",
    disabled: false,
    onclick: null,
    style: {},
    children: [],
    attrs: {},
    classList: {
      _s: new Set(),
      add(c) { this._s.add(c); },
      remove(c) { this._s.delete(c); },
      contains(c) { return this._s.has(c); },
      toggle(c, force) {
        if (force === undefined) {
          if (this._s.has(c)) this._s.delete(c); else this._s.add(c);
        } else if (force) this._s.add(c); else this._s.delete(c);
        return this._s.has(c);
      },
    },
    appendChild(c) { this.children.push(c); return c; },
    setAttribute(k, v) { this.attrs[k] = v; },
    getAttribute(k) { return this.attrs[k] === undefined ? null : this.attrs[k]; },
  };
  return el;
}

/** Обработчик из разметки — как его выполнил бы браузер. */
function htmlHandler(el, attr) {
  const re = new RegExp('<[^>]*\\bid="' + el.id + '"[^>]*\\b' + attr + '="([^"]*)"');
  const m = html.match(re);
  return m ? m[1] : null;
}

function makeEnv(store, opts) {
  const elements = new Map();
  const screens = ["main-screen", "list-screen", "filters-screen", "option-screen"];
  const toggles = ["desc-toggle", "tg-photo", "tg-video", "tg-dle", "tg-sde", "tg-inst"];
  const sent = [];
  const alerts = [];
  const env = { sent, alerts, closed: false, errors: [] };

  function getEl(id) {
    if (!elements.has(id)) elements.set(id, makeEl(id));
    return elements.get(id);
  }

  const document = {
    getElementById: (id) => getEl(id),
    createElement: () => makeEl(null),
    querySelectorAll: (sel) => {
      if (sel === ".screen") return screens.map(getEl);
      if (sel === ".filter-toggle") return toggles.map(getEl);
      return [];
    },
  };

  const tgStub = {
    ready() {}, expand() {}, setHeaderColor() {},
    sendData(d) { sent.push(d); },
    showAlert(t) { alerts.push(t); },
    close() { env.closed = true; },
  };

  const window = {
    location: { search: opts.search || "", href: "https://example.test/" + (opts.search || "") },
  };
  if (opts.telegram) window.Telegram = { WebApp: tgStub };
  // Нет Telegram API (обычный браузер / telegram-web-app.js не загрузился):
  // window.Telegram остаётся undefined.

  const localStorage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  };

  const fetch = (name) =>
    Promise.resolve({ json: () => Promise.resolve(JSON.parse(JSON.stringify(files[name]))) });

  env.document = document;
  env.window = window;
  env.localStorage = localStorage;
  env.fetch = fetch;
  env.alert = (t) => alerts.push(t);
  env.setTimeout = (fn) => { /* close() в тестах не нужен */ };
  return env;
}

/** Выполнить инлайн-скрипт страницы в отдельной области видимости. */
function boot(store, opts) {
  const env = makeEnv(store, opts || {});
  const hook = `
;var __hook = {
  send: function (a) { return sendData(a); },
  resetAll: function () { return resetAll(); },
  searchFilter: function () { return searchFilter(); },
  applyFilters: function () { return applyFilters(); },
  resetState: function () { return resetAll(); },
  saveDraft: function () { return saveDraft(); },
  toggleDescriptions: function () { return toggleDescriptions(); },
  state: function () {
    return {
      selectedCategory: selectedCategory,
      selectedLocations: selectedLocations,
      isLocSelected: isLocSelected,
      currentEditId: currentEditId,
      filterState: filterState
    };
  },
  set: function (o) {
    if ("query" in o) document.getElementById("query").value = o.query;
    if ("priceMin" in o) document.getElementById("price_min").value = o.priceMin;
    if ("category" in o) selectedCategory = o.category;
    if ("locations" in o) selectedLocations = o.locations;
    if ("isLocSelected" in o) isLocSelected = o.isLocSelected;
    if ("editId" in o) currentEditId = o.editId;
    if (o.filters) Object.assign(filterState, o.filters);
  },
  fire: function (id, attr) {
    var src = __htmlHandler(document.getElementById(id), attr);
    if (src === null) return null;
    eval(src);
    return true;
  },
  el: function (id) { return document.getElementById(id); }
};
return __hook;`;

  const argNames = ["window", "document", "localStorage", "fetch", "alert", "setTimeout",
    "__htmlHandler", "console", "atob", "btoa", "TextDecoder", "TextEncoder", "URLSearchParams",
    "Uint8Array", "JSON", "Number", "String", "Math", "parseInt", "parseFloat", "Error"];
  const argValues = [env.window, env.document, env.localStorage, env.fetch, env.alert, env.setTimeout,
    htmlHandler, { log() {}, error(...a) { env.errors.push(a.join(" ")); }, warn() {} },
    atob, btoa, TextDecoder, TextEncoder, URLSearchParams,
    Uint8Array, JSON, Number, String, Math, parseInt, parseFloat, Error];

  const factory = new Function(argNames.join(","), code + hook);
  const api = factory.apply(null, argValues);
  return { api, env };
}

const settle = () => new Promise((r) => setTimeout(r, 60));

function payload(env, i) {
  const raw = env.sent[i || 0];
  return raw === undefined ? null : JSON.parse(raw);
}
function bytes(env, i) {
  const raw = env.sent[i || 0];
  return raw === undefined ? null : Buffer.byteLength(raw, "utf8");
}

// --- сценарии ---------------------------------------------------------------
const scenarios = {
  /** Просто загрузка: ловит ReferenceError/TypeError на старте скрипта. */
  async load() {
    const { api, env } = boot(new Map(), { telegram: withTelegram, search });
    await settle();
    return { loaded: typeof api === "object" && api !== null, errors: env.errors };
  },

  /** Нет Telegram API: приложение обязано остаться живым и объяснить причину. */
  async "no-telegram"() {
    let api = null, env = null, err = null;
    try {
      const r = boot(new Map(), { telegram: false, search });
      api = r.api; env = r.env;
    } catch (e) {
      err = String(e);
    }
    await settle();
    const out = { loaded: api !== null, error: err, sent: [], alerts: [], closed: false };
    if (api) {
      api.set({ query: "кот", isLocSelected: true });
      api.send("monitor");
      out.sent = env.sent.length;
      out.alerts = env.alerts;
      out.closed = env.closed;
    }
    return out;
  },

  /** Восстановление поиска из edit-ссылки (state в base64). */
  async "edit-restore"() {
    const { api, env } = boot(new Map(), { telegram: true, search });
    await settle();
    const st = api.state();
    api.send("monitor");
    const p = payload(env);
    return {
      selectedLocations: st.selectedLocations,
      isLocSelected: st.isLocSelected,
      descToggle: api.el("desc-toggle").classList.contains("selected"),
      filterDescriptions: st.filterState.descriptions,
      payload: p,
      payloadBytes: bytes(env),
    };
  },

  /** Цена: input type=number принимает 1e999 -> Infinity -> null в JSON. */
  async "price-infinite"() {
    const { api, env } = boot(new Map(), { telegram: true, search: "" });
    await settle();
    api.set({ query: "кот", priceMin: "1e999", isLocSelected: true });
    api.send("monitor");
    const p = payload(env);
    return { raw: env.sent[0], payload: p };
  },

  /** Черновик: набранный текст должен переживать перезагрузку. */
  async "draft-input"() {
    const store = new Map();
    const a = boot(store, { telegram: true, search: "" });
    await settle();
    a.api.set({ query: "кот" });
    a.api.fire("query", "oninput");
    const draftRaw = store.get("kufar_draft") || null;

    const b = boot(store, { telegram: true, search: "" });
    await settle();
    return {
      draft: draftRaw,
      restoredQuery: b.api.el("query").value,
      sourceAttributes: { query_oninput: htmlHandler(a.api.el("query"), "oninput") },
    };
  },

  /** Черновик: переключатель «Собирать описания» теряется при перезагрузке. */
  async "draft-descriptions"() {
    const store = new Map();
    const a = boot(store, { telegram: true, search: "" });
    await settle();
    a.api.set({ query: "кот" });
    // пользователь именно нажимает на переключатель, а не дёргает функцию
    a.api.fire("desc-toggle", "onclick");
    const draftRaw = store.get("kufar_draft") || null;

    const b = boot(store, { telegram: true, search: "" });
    await settle();
    const st = b.api.state();
    return {
      draft: draftRaw ? JSON.parse(draftRaw) : null,
      beforeDescriptions: a.api.state().filterState.descriptions,
      restoredDescriptions: st.filterState.descriptions,
      descToggle: b.api.el("desc-toggle").classList.contains("selected"),
    };
  },

  /** Черновик: включённые фильтры аккордеона должны возвращаться отмеченными. */
  async "draft-filters"() {
    const store = new Map();
    const a = boot(store, { telegram: true, search: "" });
    await settle();
    a.api.set({ query: "кот", filters: { only_photo: true, kufar_delivery: true } });
    a.api.saveDraft();

    const b = boot(store, { telegram: true, search: "" });
    await settle();
    const st = b.api.state();
    return {
      restored: {
        only_photo: st.filterState.only_photo,
        kufar_delivery: st.filterState.kufar_delivery,
      },
      markup: {
        tg_photo: b.api.el("tg-photo").classList.contains("selected"),
        tg_dle: b.api.el("tg-dle").classList.contains("selected"),
      },
      badge: b.api.el("filter-badge").innerText,
    };
  },

  /** Два экземпляра одного и того же переключателя должны давать одно состояние. */
  async "filter-sync"() {
    const { api, env } = boot(new Map(), { telegram: true, search: "" });
    await settle();
    api.set({ query: "кот" });
    api.el("filter-search").value = "обмен";
    api.searchFilter();
    const results = api.el("filter-search-results").children;
    const toggle = results.find((c) => (c.className || "").indexOf("filter-toggle") >= 0);
    if (!toggle) return { error: "в результатах поиска фильтров нет переключателя", count: results.length };
    toggle.onclick();

    api.send("monitor");
    const draft = env.localStorage.getItem("kufar_draft");
    return {
      mainCheckbox: api.el("chk-exchange").classList.contains("selected"),
      filterState: api.state().filterState.exchange,
      payloadExchange: payload(env).exchange,
      draftHasExchange: draft ? JSON.parse(draft).exchange : null,
    };
  },

  /** Переполнение 4096 байт: не отправляется молча, пользователь видит причину. */
  async "over-limit"() {
    const { api, env } = boot(new Map(), { telegram: true, search: "" });
    await settle();
    // maxlength=120 в разметке, но вставить можно и больше (paste/DevTools)
    api.set({ query: "я".repeat(2000), isLocSelected: true });
    api.send("monitor");
    return { sent: env.sent.length, alerts: env.alerts, closed: env.closed, errors: env.errors };
  },

  /** Базовые поведения из брифа. */
  async behaviors() {
    const out = {};
    // 1. Пустой запрос и пустая категория: кнопка «Мониторить» заблокирована.
    {
      const { api, env } = boot(new Map(), { telegram: true, search: "" });
      await settle();
      out.empty = { saveDisabled: api.el("save-btn").disabled, scanDisabled: api.el("scan-btn").disabled };
      api.send("monitor");
      out.empty.sent = env.sent.length;
    }
    // 2. Категория не выбрана, есть запрос -> «Все категории».
    {
      const { api, env } = boot(new Map(), { telegram: true, search: "" });
      await settle();
      api.set({ query: "телефон", isLocSelected: true });
      api.fire("query", "oninput"); // как при наборе текста: пересчёт подписей и кнопок
      api.send("monitor");
      const p = payload(env);
      out.allCategories = { slug: p.category_slug, name: p.category_name, display: api.el("display-category").innerText };
    }
    // 3. Выбран только город, запроса нет.
    {
      const { api, env } = boot(new Map(), { telegram: true, search: "" });
      await settle();
      api.set({
        locations: [{ id: "15", name: "Борисов", slug: "borisov", parentId: "5" }],
        isLocSelected: true,
      });
      api.fire("query", "oninput"); // пересчёт кнопок как при вводе
      out.cityOnly = {
        saveDisabled: api.el("save-btn").disabled,
        locationDisplay: api.el("display-location").innerText,
      };
      api.send("monitor");
      out.cityOnly.sent = env.sent.length;
    }
    // 4. Кириллица в запросе: байты, не символы.
    {
      const { api, env } = boot(new Map(), { telegram: true, search: "" });
      await settle();
      api.set({ query: "я".repeat(120), isLocSelected: true });
      api.send("monitor");
      out.cyrillic = { sent: env.sent.length, bytes: bytes(env), chars: 120 };
    }
    // 5. Максимальный конверт: категория + все города области + 120 символов.
    {
      const { api, env } = boot(new Map(), { telegram: true, search: "" });
      await settle();
      const cities = files["regions.json"].filter((r) => r.parent_id === "5");
      api.set({
        query: "я".repeat(120),
        category: { id: "17000", name: "Телефоны и планшеты", slug: "telefony-i-planshety" },
        locations: [{ id: "5", name: "Минская область", slug: "minskaja-oblast", isRegion: true, parentId: "0" }],
        isLocSelected: true,
      });
      api.send("monitor");
      out.worstCase = { sent: env.sent.length, bytes: bytes(env), cities: cities.length, alerts: env.alerts };
    }
    return out;
  },
};

(async () => {
  const fn = scenarios[scenario];
  if (!fn) {
    console.log(JSON.stringify({ error: "unknown scenario: " + scenario }));
    process.exit(2);
  }
  let result;
  try {
    result = await fn();
  } catch (e) {
    result = { harnessError: String(e && e.stack || e) };
  }
  console.log(JSON.stringify(result));
})();
