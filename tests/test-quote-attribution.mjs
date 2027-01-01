import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import vm from "node:vm";

const source = await readFile(new URL("../quote-modal-gpt.js", import.meta.url), "utf8");

function storage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem(key) {
      return values.has(key) ? values.get(key) : null;
    },
    setItem(key, value) {
      values.set(key, String(value));
    },
    removeItem(key) {
      values.delete(key);
    },
  };
}

function runPage({ url, referrer = "", localStorage = storage(), sessionStorage = storage(), forms = [], fetch, timers = { setTimeout, clearTimeout }, modal = null, triggers = [], headers = [], attributionOnly = false, guideContacts = false }) {
  const listeners = {};
  const location = new URL(url);
  const document = {
    referrer,
    currentScript: { hasAttribute: (name) => (attributionOnly && name === "data-quote-attribution-only") || (guideContacts && name === "data-guide-contacts") },
    body: { classList: { add() {}, remove() {} } },
    activeElement: null,
    addEventListener(name, callback) {
      (listeners[name] ||= []).push(callback);
    },
    querySelector(selector) {
      if (selector === "[data-quote-modal]") return modal;
      if (/^\[data-quote-(both-prices|deep-clean|recurring)\]$/.test(selector)) {
        return triggers.find((trigger) => trigger.hasAttribute(selector.slice(1, -1))) || null;
      }
      return null;
    },
    querySelectorAll(selector) {
      if (selector === ".site-header") return headers;
      if (selector === ".quote-form") return forms;
      if (selector === "[data-open-quote]") return triggers;
      return [];
    },
    createElement: element,
    createTextNode: (textContent) => ({ textContent }),
  };
  const window = {
    document, location, localStorage, sessionStorage, dataLayer: [], ...timers,
    getComputedStyle: (control) => ({ visibility: control.visibility ?? "visible" }),
  };
  window.window = window;
  vm.runInNewContext(source, {
    window,
    document,
    URL,
    URLSearchParams,
    fetch,
    FormData: class {
      constructor(form) { this.values = Object.fromEntries([...form.fields].map(([name, field]) => [name, field.value || ""])); }
    },
    Date,
    Math,
    Number,
    JSON,
    Object,
    Array,
    String,
    console,
  });
  listeners.DOMContentLoaded.forEach((callback) => callback());
  return {
    localStorage,
    sessionStorage,
    attribution: JSON.parse(localStorage.getItem("sunray_attribution_v2")),
    dataLayer: window.dataLayer,
    click(target) { (listeners.click || []).forEach((callback) => callback({ target })); },
    clickListenerCount: listeners.click?.length ?? 0,
    get activeElement() { return document.activeElement; },
    set activeElement(control) { document.activeElement = control; },
    keydown(event) { listeners.keydown.forEach((callback) => callback(event)); },
  };
}

function element(tagName) {
  return {
    tagName, attributes: {}, children: [], style: {}, value: "",
    getClientRects() { return []; },
    setAttribute(name, value) { this.attributes[name] = value; },
    getAttribute(name) { return this.attributes[name] || null; },
    appendChild(child) { this.children.push(child); },
  };
}

function quoteForm() {
  const fields = new Map();
  const listeners = {};
  const register = (child) => {
    if (child.attributes?.name) fields.set(child.attributes.name, child);
    (child.children || []).forEach(register);
  };
  const grid = { appendChild: register };
  return {
    fields, listeners, className: "quote-form", reset() {},
    getAttribute(name) { return name === "action" ? "/api/quote" : name === "name" ? "quote" : ""; },
    appendChild: register,
    addEventListener(name, callback) { listeners[name] = callback; },
    querySelector(selector) {
      if (selector === ".field-grid") return grid;
      const name = selector.match(/\[name="([^"]+)"\]/)?.[1];
      return fields.get(name) || null;
    },
  };
}

const bothPricesNotes = "Please quote the first deep clean and the price per recurring visit separately.";

test("quote dialog wraps visible controls and reopens at the first fields", () => {
  const form = quoteForm();
  const scroller = { scrollTop: 500 };
  let page;
  function control(properties = {}) {
    return {
      tabIndex: 0,
      matches(selector) { return selector === ":disabled" && !!this.disabled; },
      closest() { return this.excludedAncestor ? {} : null; },
      getClientRects() { return this.displayNone ? [] : [{}]; },
      focus() { page.activeElement = this; },
      ...properties,
    };
  }
  const open = control({
    hasAttribute() { return false; },
    addEventListener(_name, listener) { this.listener = listener; },
    click() { this.listener({ currentTarget: this, preventDefault() {} }); },
  });
  const close = control();
  const firstName = control();
  const keyboardExcluded = control({ tabIndex: -1 });
  const recoveryAlert = control({ tabIndex: -1, matches: (selector) => selector === ".form-error" });
  const honeypot = control({ tabIndex: -1, excludedAncestor: true });
  const submit = control();
  const textInstead = control();
  const hiddenInputs = [
    control({ type: "hidden" }),
    control({ displayNone: true }),
    control({ visibility: "hidden" }),
    control({ excludedAncestor: true }),
  ];
  const classes = new Set();
  const modal = {
    contains: (node) => node === recoveryAlert,
    classList: { add: (name) => classes.add(name), remove: (name) => classes.delete(name), contains: (name) => classes.has(name) },
    querySelector(selector) {
      return { ".quote-modal": scroller, "[data-close-quote]": close }[selector] || null;
    },
    querySelectorAll() {
      return [close, firstName, form.fields.get("how-heard"), submit, textInstead, keyboardExcluded, honeypot, ...hiddenInputs];
    },
    setAttribute() {},
    addEventListener() {},
  };
  page = runPage({ url: "https://www.sunray-cleaning.com/contact/", forms: [form], modal, triggers: [open] });
  const sourceSelect = Object.assign(form.fields.get("how-heard"), control());
  function tab(shiftKey = false) {
    let trapped = false;
    page.keydown({ key: "Tab", shiftKey, preventDefault() { trapped = true; } });
    return trapped;
  }

  page.activeElement = open;
  open.click();
  assert.equal(scroller.scrollTop, 0);
  assert.equal(page.activeElement, close);
  assert.ok(tab(true));
  assert.equal(page.activeElement, textInstead);
  assert.ok(tab());
  assert.equal(page.activeElement, close);
  page.activeElement = firstName;
  assert.equal(tab(), false);
  page.activeElement = recoveryAlert;
  assert.equal(tab(), false);

  submit.disabled = true;
  textInstead.displayNone = true;
  page.activeElement = close;
  assert.ok(tab(true));
  assert.equal(page.activeElement, sourceSelect);
  assert.ok(tab());
  assert.equal(page.activeElement, close);

  scroller.scrollTop = 480;
  page.keydown({ key: "Escape" });
  assert.equal(page.activeElement, open);
  assert.ok(!classes.has("is-open"));
  open.click();
  assert.equal(scroller.scrollTop, 0);
  assert.equal(page.activeElement, close);
});

function quoteIntentPage(initialService = "", initialNotes = "", recurringOnly = false, legacy = false) {
  const form = quoteForm();
  function field(name, value) {
    const fieldListeners = {};
    const result = {
      value,
      addEventListener(name, callback) { fieldListeners[name] = callback; },
      edit(value, event = "input") {
        this.value = value;
        fieldListeners[event]();
      },
    };
    form.fields.set(name, result);
    return result;
  }
  const service = field("service-type", initialService);
  service.options = ["", "Recurring cleaning", "Deep clean", "Move-in / move-out"].map((value) => ({ value }));
  if (!legacy) service.options.push({ value: "Deep + recurring cleaning" });
  const notes = field("notes", initialNotes);
  const homeSize = field("home-size", "");
  function trigger(intentAttribute) {
    return {
      hasAttribute(name) { return name === intentAttribute; },
      addEventListener(_name, listener) { this.listener = listener; },
      click() { this.listener({ currentTarget: this, preventDefault() {} }); },
    };
  }
  const both = trigger("data-quote-both-prices");
  const deep = trigger("data-quote-deep-clean");
  const recurring = trigger("data-quote-recurring");
  const ordinary = trigger();
  const classes = new Set();
  const modal = {
    querySelector(selector) { return selector === ".quote-form" ? form : null; },
    classList: { add: (value) => classes.add(value), remove: (value) => classes.delete(value), contains: (value) => classes.has(value) },
    setAttribute() {},
    addEventListener() {},
  };
  const triggers = recurringOnly ? [recurring, ordinary] : [both, deep, recurring, ordinary];
  const page = runPage({ url: "https://www.sunray-cleaning.com/service-location/park-city/", forms: [form], modal, triggers });
  return {
    service, notes, homeSize, both, deep, recurring, ordinary,
    close() { page.keydown({ key: "Escape" }); },
    reset() {
      form.listeners.reset();
      service.value = notes.value = "";
    },
    values() { return [service.value, notes.value]; },
  };
}

test("all four quote intents replace only automatic defaults on every transition", () => {
  const page = quoteIntentPage();
  page.homeSize.value = "Two bedrooms";
  const intents = [
    [page.ordinary, ["", ""]],
    [page.recurring, ["Recurring cleaning", ""]],
    [page.deep, ["Deep clean", ""]],
    [page.both, ["Deep + recurring cleaning", bothPricesNotes]],
  ];
  for (const [from, start] of intents) {
    for (const [to, finish] of intents) {
      from.click();
      assert.deepEqual(page.values(), start);
      page.close();
      to.click();
      assert.deepEqual(page.values(), finish);
      assert.equal(page.homeSize.value, "Two bedrooms");
      page.close();
      page.reset();
    }
  }
});

test("recurring-only links initialize the guards and respect edits and reset", () => {
  const page = quoteIntentPage("", "", true);
  page.recurring.click();
  assert.deepEqual(page.values(), ["Recurring cleaning", ""]);
  page.notes.edit("Kitchen and bathrooms.");
  page.close();
  page.recurring.click();
  assert.deepEqual(page.values(), ["Recurring cleaning", "Kitchen and bathrooms."]);
  page.service.edit("");
  page.close();
  page.ordinary.click();
  assert.deepEqual(page.values(), ["", "Kitchen and bathrooms."]);
  page.close();
  page.recurring.click();
  assert.deepEqual(page.values(), ["", "Kitchen and bathrooms."]);
  page.reset();
  page.recurring.click();
  assert.deepEqual(page.values(), ["Recurring cleaning", ""]);
});

test("both-prices link fills only blank untouched fields and clears its defaults on ordinary opening", () => {
  const page = quoteIntentPage();
  page.ordinary.click();
  assert.deepEqual(page.values(), ["", ""]);
  page.close();
  page.both.click();
  page.both.click();
  assert.deepEqual(page.values(), ["Deep + recurring cleaning", bothPricesNotes]);
  page.close();
  page.both.click();
  assert.deepEqual(page.values(), ["Deep + recurring cleaning", bothPricesNotes]);
  page.close();
  page.ordinary.click();
  assert.deepEqual(page.values(), ["", ""]);
  page.close();
  page.both.click();
  assert.deepEqual(page.values(), ["Deep + recurring cleaning", bothPricesNotes]);
});

test("both-prices intent preserves pre-existing edits and intentionally cleared fields", () => {
  for (const [service, notes] of [["Deep clean", ""], ["Deep + recurring cleaning", ""], ["", "Existing notes"]]) {
    const page = quoteIntentPage(service, notes);
    page.both.click();
    assert.deepEqual(page.values(), [service, notes]);
  }
  for (const field of ["service", "notes"]) {
    const page = quoteIntentPage();
    page.both.click();
    page[field].edit("");
    page.close();
    page.both.click();
    assert.deepEqual(page.values(), field === "notes" ? ["Deep + recurring cleaning", ""] : ["", ""]);
  }
});

test("editing only Notes survives reopening the combined request and ordinary opening clears only the generated service", () => {
  const page = quoteIntentPage();
  page.both.click();
  page.notes.edit("Please quote the kitchen first, then regular upkeep.");
  page.close();
  page.both.click();
  assert.deepEqual(page.values(), ["Deep + recurring cleaning", "Please quote the kitchen first, then regular upkeep."]);
  page.close();
  page.ordinary.click();
  assert.deepEqual(page.values(), ["", "Please quote the kitchen first, then regular upkeep."]);
  page.close();
  page.both.click();
  assert.deepEqual(page.values(), ["", "Please quote the kitchen first, then regular upkeep."]);
});

test("changing service removes only untouched automatic Notes and preserves customer edits", () => {
  for (const service of ["Recurring cleaning", "Deep clean", "Move-in / move-out", ""]) {
    const page = quoteIntentPage();
    page.both.click();
    page.service.edit(service, "change");
    assert.deepEqual(page.values(), [service, ""]);
    page.close();
    page.both.click();
    assert.deepEqual(page.values(), [service, ""]);
  }
  const page = quoteIntentPage();
  page.both.click();
  page.notes.edit("Please clean the kitchen.");
  page.service.edit("Recurring cleaning");
  assert.deepEqual(page.values(), ["Recurring cleaning", "Please clean the kitchen."]);
  page.close();
  page.ordinary.click();
  assert.deepEqual(page.values(), ["Recurring cleaning", "Please clean the kitchen."]);
  page.reset();
  page.both.click();
  assert.deepEqual(page.values(), ["Deep + recurring cleaning", bothPricesNotes]);
});

test("combined quote falls back to recurring and a note on a legacy selector", () => {
  const page = quoteIntentPage("", "", false, true);
  page.both.click();
  assert.deepEqual(page.values(), ["Recurring cleaning", bothPricesNotes]);
  page.close();
  page.recurring.click();
  assert.deepEqual(page.values(), ["Recurring cleaning", ""]);
  page.close();
  page.both.click();
  assert.deepEqual(page.values(), ["Recurring cleaning", bothPricesNotes]);
  page.service.edit("Deep clean");
  assert.deepEqual(page.values(), ["Deep clean", ""]);
  page.reset();
  page.both.click();
  assert.deepEqual(page.values(), ["Recurring cleaning", bothPricesNotes]);
});

test("deep-clean links replace only automatic defaults when switching quote intents", () => {
  const page = quoteIntentPage();
  page.homeSize.value = "Two bedrooms";
  for (const [trigger, expected] of [
    [page.deep, ["Deep clean", ""]],
    [page.deep, ["Deep clean", ""]],
    [page.both, ["Deep + recurring cleaning", bothPricesNotes]],
    [page.deep, ["Deep clean", ""]],
    [page.ordinary, ["", ""]],
    [page.both, ["Deep + recurring cleaning", bothPricesNotes]],
    [page.ordinary, ["", ""]],
  ]) {
    trigger.click();
    assert.deepEqual(page.values(), expected);
    assert.equal(page.homeSize.value, "Two bedrooms");
    page.close();
  }
});

test("deep and combined quote switches preserve service and notes edits until reset", () => {
  const page = quoteIntentPage();
  page.deep.click();
  page.service.edit("Move-in / move-out");
  page.notes.edit("Shower glass and floors.");
  for (const trigger of [page.both, page.ordinary, page.deep]) {
    page.close();
    trigger.click();
    assert.deepEqual(page.values(), ["Move-in / move-out", "Shower glass and floors."]);
  }
  page.reset();
  page.both.click();
  page.notes.edit("Please focus on the shower.");
  page.close();
  page.deep.click();
  assert.deepEqual(page.values(), ["", "Please focus on the shower."]);
  page.reset();
  page.deep.click();
  page.service.edit("");
  page.close();
  page.deep.click();
  assert.deepEqual(page.values(), ["", ""]);
  page.reset();
  page.deep.click();
  assert.deepEqual(page.values(), ["Deep clean", ""]);
});

test("first and latest touch capture UTMs, click IDs, and ValueTrack fields", () => {
  const first = runPage({
    url:
      "https://www.sunray-cleaning.com/contact/?gclid=G1&utm_source=google&utm_campaign=summit&campaign_id=123&ad_group_id=456&asset_group_id=789&creative_id=999&match_type=e&network=g&device=m",
    referrer: "https://www.google.com/",
  });
  const attribution = first.attribution;

  assert.equal(attribution.first_touch_gclid, "G1");
  assert.equal(attribution.latest_touch_gclid, "G1");
  assert.equal(attribution.first_touch_utm_campaign, "summit");
  assert.equal(attribution.latest_touch_campaign_id, "123");
  assert.equal(attribution.latest_touch_asset_group_id, "789");
  assert.equal(attribution.latest_touch_device, "m");
  assert.equal(attribution.gclid, "G1");
  assert.ok(Date.parse(attribution.attribution_expires_at) > Date.now());
  assert.match(attribution.attribution_session_id, /^session_/);
});

test("a new click clears absent latest-touch fields without erasing first touch", () => {
  const first = runPage({
    url: "https://www.sunray-cleaning.com/?gclid=G1&utm_source=google&utm_campaign=original&campaign_id=111&device=m",
  });
  const second = runPage({
    url: "https://www.sunray-cleaning.com/services/?gclid=G2&utm_source=google&campaign_id=222&network=x",
    referrer: "https://www.google.com/",
    localStorage: first.localStorage,
    sessionStorage: storage(),
  }).attribution;

  assert.equal(second.first_touch_gclid, "G1");
  assert.equal(second.first_touch_utm_campaign, "original");
  assert.equal(second.latest_touch_gclid, "G2");
  assert.equal(second.latest_touch_campaign_id, "222");
  assert.equal(second.latest_touch_utm_campaign, "");
  assert.equal(second.latest_touch_device, "");
  assert.equal(second.utm_campaign, "");
  assert.equal(second.device, "");
});

test("expired attribution starts a new clean session", () => {
  const localStorage = storage({
    sunray_attribution_v2: JSON.stringify({
      gclid: "EXPIRED",
      first_touch_gclid: "EXPIRED",
      attribution_expires_at: "2020-01-01T00:00:00.000Z",
    }),
  });
  const attribution = runPage({ url: "https://www.sunray-cleaning.com/contact/", localStorage }).attribution;

  assert.equal(attribution.gclid, undefined);
  assert.equal(attribution.first_touch_gclid, "");
  assert.match(attribution.first_touch_landing_page, /\/contact\/$/);
});

test("the successful form response supplies the immutable Lead ID to GTM", () => {
  assert.match(source, /sendLeadConversionEvent\(form, payload\.leadId\)/);
  assert.match(source, /pushTrackingEvent\("sunray_lead_form_submit", payload, leadId\)/);
  assert.match(source, /event_id: sanitizeAttributionValue\(eventId, 200\)/);
});

test("an untagged ChatGPT referral replaces an older Google click without erasing first touch", () => {
  const google = runPage({ url: "https://www.sunray-cleaning.com/?gclid=G1&utm_source=google&utm_campaign=older" });
  const ai = runPage({
    url: "https://www.sunray-cleaning.com/services/recurring-cleaning/",
    referrer: "https://chatgpt.com/c/private-conversation?q=private-details",
    localStorage: google.localStorage,
  }).attribution;
  assert.equal(ai.first_touch_acquisition_channel, "paid_google");
  assert.equal(ai.first_touch_gclid, "G1");
  assert.equal(ai.latest_touch_acquisition_channel, "ai_referral");
  assert.equal(ai.acquisition_source, "chatgpt");
  assert.equal(ai.acquisition_evidence, "referrer");
  assert.equal(ai.latest_touch_referrer, "https://chatgpt.com/");
  assert.equal(ai.gclid, "");
  assert.equal(ai.utm_campaign, "");
  assert.ok(!JSON.stringify(ai).includes("private-"));
});

test("paid OpenAI tags override a referring AI site and source-only ChatGPT tags stay referrals", () => {
  const paid = runPage({
    url: "https://www.sunray-cleaning.com/?utm_source=openai&utm_medium=cpc&utm_campaign=park_city",
    referrer: "https://chatgpt.com/",
  }).attribution;
  assert.equal(paid.acquisition_channel, "paid_openai");
  assert.equal(paid.acquisition_evidence, "paid_utm");
  const referral = runPage({ url: "https://www.sunray-cleaning.com/?utm_source=chatgpt.com" }).attribution;
  assert.equal(referral.acquisition_channel, "ai_referral");
  assert.equal(referral.acquisition_evidence, "utm_source");
});

test("Google paid clicks replace AI latest touch and keep AI discovery evidence", () => {
  const ai = runPage({ url: "https://www.sunray-cleaning.com/", referrer: "https://perplexity.ai/search/private" });
  const google = runPage({
    url: "https://www.sunray-cleaning.com/?gclid=G2&utm_source=google&utm_medium=cpc",
    referrer: "https://chatgpt.com/",
    localStorage: ai.localStorage,
  }).attribution;
  assert.equal(google.first_touch_acquisition_channel, "ai_referral");
  assert.equal(google.first_touch_acquisition_source, "perplexity");
  assert.equal(google.acquisition_channel, "paid_google");
  assert.equal(google.acquisition_evidence, "google_click_id");
});

test("internal navigation and a direct return preserve the latest known AI referral", () => {
  const first = runPage({ url: "https://www.sunray-cleaning.com/", referrer: "https://claude.ai/" });
  for (const referrer of ["https://www.sunray-cleaning.com/", "https://sunray-cleaning.com/services/", ""]) {
    const next = runPage({ url: "https://www.sunray-cleaning.com/contact/", referrer, localStorage: first.localStorage }).attribution;
    assert.equal(next.acquisition_channel, "ai_referral");
    assert.equal(next.acquisition_source, "claude");
    assert.equal(next.latest_touch_at, first.attribution.latest_touch_at);
  }
});

test("guide taps only record public contact actions without private landing details", () => {
  const path = "https://www.sunray-cleaning.com/blog/guide/";
  const page = runPage({ url: path + "?utm_source=chatgpt.com&note=private#private", attributionOnly: true, guideContacts: true });
  assert.equal(page.clickListenerCount, 1);
  assert.equal(page.dataLayer.length, 0);
  for (const href of ["/contact/", "sms:+18016042189?body=private", "tel:+18016042189", "sms:+18016042189"]) {
    const link = { getAttribute: () => href, closest: () => null };
    page.click({ closest: selector => selector.includes('a[href="' + href + '"]') ? link : null });
  }
  assert.deepEqual(page.dataLayer.map(e => e.event), ["sunray_call_cta_click", "sunray_text_cta_click"]);
  for (const event of page.dataLayer) {
    assert.equal(event.page_location, path);
    assert.equal(event.conversion_value, undefined);
    assert.doesNotMatch(JSON.stringify(event), /private/);
  }
});

test("article entry keeps the original and latest ChatGPT or Google touch through contact", () => {
  const site = "https://www.sunray-cleaning.com";
  const cases = [
    ["/blog/kamas-oakley-recurring-kitchen-cleaning/?utm_source=chatgpt.com", "https://chatgpt.com/", "ai_referral", "chatgpt", "chatgpt.com"],
    ["/blog/wasatch-county-move-in-cleaning-summer-relocations/", "https://www.google.com/", "organic_search", "google", ""],
  ];
  let firstEntry;
  for (const [path, referrer, channel, source, tag] of cases) {
    const entry = runPage({ url: site + path, referrer, attributionOnly: true });
    firstEntry ||= entry;
    const contact = runPage({ url: site + "/contact/#quote-form", referrer: site + path, localStorage: entry.localStorage, sessionStorage: entry.sessionStorage });
    assert.equal(entry.clickListenerCount, 0);
    assert.equal(contact.clickListenerCount, 1);
    assert.deepEqual(entry.dataLayer, []);
    for (const touch of ["first_touch", "latest_touch"]) {
      assert.equal(contact.attribution[touch + "_landing_page"], site + path);
      assert.equal(contact.attribution[touch + "_referrer"], referrer);
      assert.equal(contact.attribution[touch + "_utm_source"] || "", tag);
    }
    assert.equal(contact.attribution.first_touch_acquisition_channel, channel);
    assert.equal(contact.attribution.acquisition_channel, channel);
    assert.equal(contact.attribution.acquisition_source, source);
  }
  const laterPath = site + cases[1][0];
  const later = runPage({ url: laterPath, referrer: cases[1][1], localStorage: firstEntry.localStorage, attributionOnly: true });
  const contact = runPage({ url: site + "/contact/", referrer: laterPath, localStorage: later.localStorage });
  assert.equal(contact.attribution.first_touch_landing_page, site + cases[0][0]);
  assert.equal(contact.attribution.first_touch_acquisition_channel, "ai_referral");
  assert.equal(contact.attribution.latest_touch_landing_page, laterPath);
  assert.equal(contact.attribution.acquisition_channel, "organic_search");
});

test("the article script handles mobile navigation once and leaves link navigation alone", () => {
  const listeners = { toggle: [], nav: [] };
  const toggle = { ...element("button"), addEventListener: (_name, cb) => listeners.toggle.push(cb) };
  const nav = { addEventListener: (_name, cb) => listeners.nav.push(cb) };
  const classes = new Set();
  const header = {
    querySelector: (selector) => selector === ".nav-toggle" ? toggle : nav,
    classList: {
      toggle(value) {
        if (classes.delete(value)) return false;
        classes.add(value);
        return true;
      },
      remove(value) { classes.delete(value); },
    },
  };
  const article = runPage({ url: "https://www.sunray-cleaning.com/blog/", attributionOnly: true, headers: [header] });
  assert.equal(listeners.toggle.length, 1);
  assert.equal(listeners.nav.length, 1);
  listeners.toggle[0]();
  assert.equal(toggle.getAttribute("aria-expanded"), "true");
  assert.ok(classes.has("is-menu-open"));
  listeners.nav[0]({ target: { closest: () => ({}) } });
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
  assert.equal(classes.size, 0);
  assert.equal(article.clickListenerCount, 0);
  assert.deepEqual(article.dataLayer, []);
});

test("lookalike hosts are ordinary referrals and missing evidence stays unknown", () => {
  for (const referrer of ["https://chatgpt.com.attacker.example/", "https://notchatgpt.com/", "https://attacker.example/?source=chatgpt.com"]) {
    const attribution = runPage({ url: "https://www.sunray-cleaning.com/", referrer }).attribution;
    assert.equal(attribution.acquisition_channel, "referral");
  }
  for (const referrer of ["", "not a URL", "javascript:alert(1)"]) {
    const attribution = runPage({ url: "https://www.sunray-cleaning.com/", referrer }).attribution;
    assert.equal(attribution.acquisition_channel, "direct_or_unknown");
  }
});

test("older stored referrer paths and queries are removed without changing first-touch marketing", () => {
  const localStorage = storage({ sunray_attribution_v2: JSON.stringify({
    first_touch_at: "2026-09-01T00:00:00.000Z", latest_touch_at: "2026-09-01T00:00:00.000Z",
    first_touch_referrer: "https://chatgpt.com/c/private?email=private@example.com",
    latest_touch_referrer: "https://www.google.com/search?q=private",
    referrer: "https://chatgpt.com/c/private?email=private@example.com",
    latest_touch_gclid: "G1", first_touch_utm_source: "chatgpt.com",
    attribution_expires_at: "2099-01-01T00:00:00.000Z",
  }) });
  const attribution = runPage({ url: "https://www.sunray-cleaning.com/contact/", localStorage }).attribution;
  assert.equal(attribution.first_touch_acquisition_channel, "ai_referral");
  assert.equal(attribution.acquisition_channel, "paid_google");
  assert.equal(attribution.first_touch_referrer, "https://chatgpt.com/");
  assert.ok(!JSON.stringify(attribution).includes("private"));
});

test("optional self-report submits separately from observed attribution and reaches the Lead ID event", async () => {
  const form = quoteForm();
  let submitted;
  const page = runPage({
    url: "https://www.sunray-cleaning.com/?gclid=G1&utm_source=google&utm_medium=cpc",
    forms: [form],
    fetch: async (_url, request) => {
      submitted = request.body.values;
      return { ok: true, json: async () => ({ ok: true, trackConversion: true, leadId: "sr_verified" }) };
    },
  });
  const selfReport = form.fields.get("how-heard");
  form.fields.set("service-type", { value: "Recurring cleaning" });
  assert.equal(selfReport.getAttribute("required"), null);
  assert.ok(selfReport.children.some((option) => option.value === "ChatGPT ad"));
  selfReport.value = "ChatGPT";
  form.listeners.submit({ currentTarget: form, preventDefault() {} });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(submitted["how-heard"], "ChatGPT");
  assert.equal(submitted.acquisition_channel, "paid_google");
  assert.equal(submitted.first_touch_acquisition_evidence, "google_click_id");
  const event = page.dataLayer.find((item) => item.event === "sunray_lead_form_submit");
  assert.equal(event.event_id, "sr_verified");
  assert.equal(event.self_reported_source, "ChatGPT");
  assert.equal(event.acquisition_channel, "paid_google");
  assert.equal(event.first_touch_acquisition_channel, "paid_google");
  assert.equal(event.first_touch_acquisition_source, "google");
  assert.equal(event.service_type, "Recurring cleaning");
  assert.equal(event.referrer, undefined);
});

test("keyboard submissions reveal corrections and receipts, and edits retire only the receipt", async () => {
  const form = quoteForm();
  const success = element("div"), error = element("div");
  const query = form.querySelector;
  form.querySelector = key => ({ ".form-success": success, ".form-error": error })[key] ?? query(key);
  const shown = [];
  for (const result of [error, success]) {
    result.getClientRects = () => [{}];
    result.focus = () => shown.push(result);
    result.scrollIntoView = options => assert.equal(options.block, "center");
  }
  let ok = false;
  runPage({ url: "https://www.sunray-cleaning.com/contact/", forms: [form],
    fetch: async () => ({ok, status: ok ? 200 : 422, json: async () => ({
      ok, trackConversion: false, message: ok ? "Received" : "Correct the entry"
    })})
  });
  const event = { currentTarget: form, preventDefault() {} };
  await form.listeners.submit(event);
  form.listeners.input(event);
  assert.equal(error.style.display, "block");
  ok = true;
  await form.listeners.submit(event);
  assert.deepEqual(shown, [error, success]);
  assert.equal(success.style.display, "block");
  form.listeners.change(event);
  assert.equal(success.style.display, "none");
  success.getClientRects = () => [];
  await form.listeners.submit(event);
  assert.equal(shown.length, 2);
});

test("a slow quote offers contact without interrupting the original submission", async () => {
  const form = quoteForm();
  const error = element("div");
  const success = element("div");
  const button = { disabled: false, textContent: "Request a quote" };
  const query = form.querySelector;
  form.querySelector = (selector) => ({
    ".form-error": error, ".form-success": success, 'button[type="submit"]': button,
  })[selector] ?? query(selector);
  let finish, notice, delay, cleared, sends = 0, resets = 0;
  form.reset = () => { resets++; };
  const page = runPage({
    url: "https://www.sunray-cleaning.com/contact/",
    forms: [form],
    timers: {
      setTimeout(fn, ms) { notice = fn; delay = ms; return 42; },
      clearTimeout(id) { cleared = id; },
    },
    fetch: async () => {
      sends++;
      return { ok: true, status: 200, json: () => new Promise(resolve => { finish = resolve; }) };
    },
  });
  const event = { currentTarget: form, preventDefault() {} };
  const pending = form.listeners.submit(event);
  await Promise.resolve();
  assert.equal(delay, 15000);
  notice();
  assert.match(error.textContent, /Still waiting for confirmation/);
  assert.equal(error.style.display, "block");
  assert.deepEqual(error.children[0].children.map(a => a.getAttribute("href")), ["tel:+18016042189", "sms:+18016042189"]);
  assert.equal(button.disabled, true);
  await form.listeners.submit(event);
  assert.equal(sends, 1);
  assert.equal(resets, 0);
  const conversions = () => page.dataLayer.filter(e => e.event === "sunray_lead_form_submit");
  assert.equal(conversions().length, 0);
  finish({ ok: true, trackConversion: true, leadId: "sr_slow" });
  await pending;
  assert.equal(cleared, 42);
  assert.equal(error.style.display, "none");
  assert.equal(success.style.display, "block");
  assert.equal(button.disabled, false);
  assert.equal(resets, 1);
  assert.equal(conversions().length, 1);
});

test("quote failures keep the draft and offer a single set of contact links until retry succeeds", async () => {
  const form = quoteForm();
  const success = element("div");
  const error = element("div");
  Object.defineProperty(error, "textContent", {
    get() { return this.text; },
    set(value) {
      this.text = value;
      this.children.length = 0;
    },
  });
  error.focus = () => { page.activeElement = error; };
  const submit = { textContent: "Request a quote", disabled: false };
  const query = form.querySelector;
  form.querySelector = (selector) => ({
    ".form-error": error,
    ".form-success": success,
    'button[type="submit"]': submit,
  })[selector] ?? query(selector);
  let resets = 0;
  form.reset = () => { resets += 1; };
  const answers = { "first-name": "Example", "service-type": "Recurring cleaning", notes: "Kitchen first." };
  for (const [name, value] of Object.entries(answers)) form.fields.set(name, { value });
  const requests = [];
  const validationMessage = "Please check the form details and try again.";
  const replies = [
    () => { throw new TypeError("Failed to fetch"); },
    () => new Response("<html>Bad Gateway</html>", { status: 502, headers: { "content-type": "text/html" } }),
    () => new Response('{"ok":', { headers: { "content-type": "application/json" } }),
    () => Response.json({ ok: "true", message: "Malformed payload" }),
    () => Response.json({ ok: false, message: "Internal forwarding detail" }, { status: 503 }),
    () => Response.json({ ok: false, message: validationMessage }, { status: 400 }),
    () => { throw new DOMException("Aborted", "AbortError"); },
    () => Response.json({ ok: true, message: "Quote received.", trackConversion: true, leadId: "sr_recovered" }),
  ];
  const page = runPage({
    url: "https://www.sunray-cleaning.com/service-location/park-city/?utm_source=chatgpt.com&utm_campaign=example",
    forms: [form],
    fetch: async (url, request) => {
      assert.equal(url, "/api/quote");
      assert.equal(submit.disabled, true);
      assert.deepEqual(error.children, []);
      requests.push(request.body.values);
      return replies.shift()();
    },
  });
  const event = { currentTarget: form, preventDefault() {} };
  const conversionEvents = () => page.dataLayer.filter((item) => item.event === "sunray_lead_form_submit");
  for (let index = 0; index < 7; index++) {
    await form.listeners.submit(event);
    assert.equal(requests.length, index + 1);
    assert.equal(submit.disabled, false);
    assert.equal(submit.textContent, "Request a quote");
    assert.equal(error.style.display, "block");
    if (index === 5) {
      assert.equal(error.textContent, validationMessage);
      assert.deepEqual(error.children, []);
    } else {
      assert.match(error.textContent, /couldn't confirm receipt.*Try again/);
      assert.deepEqual(error.children[0].children.map((link) => link.getAttribute("href")), [
        "tel:+18016042189", "sms:+18016042189",
      ]);
      assert.equal(error.children.length, 1);
      assert.equal(page.activeElement, error);
    }
    assert.equal(resets, 0);
    assert.equal(conversionEvents().length, 0);
    for (const [name, value] of Object.entries(answers)) assert.equal(form.fields.get(name).value, value);
  }
  await form.listeners.submit(event);
  assert.equal(error.style.display, "none");
  assert.deepEqual(error.children, []);
  assert.equal(success.textContent, "Quote received.");
  assert.equal(resets, 1);
  assert.deepEqual(conversionEvents().map((entry) => entry.event_id), ["sr_recovered"]);
  for (const request of requests) {
    assert.equal(request.first_touch_acquisition_source, "chatgpt");
    assert.equal(request.latest_touch_utm_campaign, "example");
    assert.equal(request.notes, answers.notes);
  }
});

test("Google AI self-report is optional and leaves observed Google attribution intact", async () => {
  const googleAi = "Google AI Overview or AI Mode";
  const cases = [
    ...["Google Search", "Google Maps", "Ask Maps (Google AI)", "Google (not sure which)"].flatMap(answer => [
      { query: "", answer, channel: "organic_search", evidence: "referrer" },
      { query: "?gclid=G1", answer, channel: "paid_google", evidence: "google_click_id" },
    ]),
    { query: "", answer: googleAi, channel: "organic_search", evidence: "referrer" },
    { query: "", answer: "", channel: "organic_search", evidence: "referrer" },
    { query: "?gclid=G1", answer: googleAi, channel: "paid_google", evidence: "google_click_id" },
  ];
  for (const { query, answer, channel, evidence } of cases) {
    const form = quoteForm();
    let submitted;
    const page = runPage({
      url: "https://www.sunray-cleaning.com/contact/" + query,
      referrer: "https://www.google.com/",
      forms: [form],
      fetch: async (_url, request) => {
        submitted = request.body.values;
        return { ok: true, json: async () => ({ ok: true, trackConversion: true, leadId: "sr_google" }) };
      },
    });
    const field = form.fields.get("how-heard");
    assert.equal(field.getAttribute("required"), null);
    assert.equal(field.value, "");
    assert.deepEqual(Array.from(field.children, (option) => option.value), [
      "", "Google Search", "Google Maps", googleAi, "Ask Maps (Google AI)", "Google ad",
      "Google (not sure which)", "ChatGPT", "ChatGPT ad",
      "Gemini", "Claude", "Perplexity", "Copilot", "Brave Search", "Facebook or Instagram", "Referral", "Other",
    ]);
    if (answer) field.value = answer;
    form.listeners.submit({ currentTarget: form, preventDefault() {} });
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(submitted["how-heard"], answer);
    for (const prefix of ["first_touch_", "latest_touch_"]) {
      assert.equal(submitted[prefix + "acquisition_channel"], channel);
      assert.equal(submitted[prefix + "acquisition_source"], "google");
      assert.equal(submitted[prefix + "acquisition_evidence"], evidence);
      assert.equal(submitted[prefix + "gclid"], query ? "G1" : "");
    }
    const events = page.dataLayer.filter((item) => item.event === "sunray_lead_form_submit");
    assert.equal(events.length, 1);
    assert.equal(events[0].event_id, "sr_google");
    assert.equal(events[0].self_reported_source, answer || undefined);
    assert.equal(events[0].acquisition_channel, channel);
  }
});

test("quote clicks require a direct quote action and omit private URL details", () => {
  const page = runPage({ url: "https://www.sunray-cleaning.com/blog/example/?note=private#private" });
  function click(textContent, href, modal = false) {
    const link = {
      tagName: "A", textContent, closest: () => null,
      getAttribute: key => key === "href" ? href : null,
      hasAttribute: key => modal && key === "data-open-quote",
    };
    page.click({ closest: () => link });
  }
  click("Recurring cleaning schedule", "../../services/recurring-cleaning/");
  click("Contact", "../../contact/");
  click("Get a quote", "https://example.org/contact/");
  click("Quote worksheet", "/blog/compare/");
  click("Get a cleaning quote", "../../contact/?note=private#private");
  click("Get a Quote", "/contact/");
  click("Contact", "#quote-form");
  click("Both prices", "#", true);
  assert.deepEqual(page.dataLayer.map(e => e.event), Array(4).fill("sunray_quote_cta_click"));
  assert.doesNotMatch(JSON.stringify(page.dataLayer), /private/);
});
