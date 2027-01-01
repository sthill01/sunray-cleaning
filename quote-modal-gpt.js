(function () {
  var guideContacts = document.currentScript && document.currentScript.hasAttribute("data-guide-contacts");
  var attributionOnly = document.currentScript && document.currentScript.hasAttribute("data-quote-attribution-only");
  var ctaEventNames = {
    quote: "sunray_quote_cta_click",
    call: "sunray_call_cta_click",
    text: "sunray_text_cta_click",
    submit: "sunray_quote_submit_click",
  };
  var attributionStorageKey = "sunray_attribution_v2";
  var legacyAttributionStorageKey = "sunray_attribution_v1";
  var attributionSessionStorageKey = "sunray_attribution_session_v1";
  var attributionTtlMs = 90 * 24 * 60 * 60 * 1000;
  var clickIdFieldNames = ["gclid", "gbraid", "wbraid", "msclkid", "fbclid", "ttclid", "li_fat_id"];
  var utmFieldNames = ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id"];
  var valueTrackFieldNames = [
    "campaign_id",
    "ad_group_id",
    "asset_group_id",
    "creative_id",
    "match_type",
    "network",
    "device",
  ];
  var marketingFieldNames = clickIdFieldNames.concat(utmFieldNames, valueTrackFieldNames);
  var acquisitionFieldNames = ["acquisition_channel", "acquisition_source", "acquisition_evidence"];
  var firstTouchMarketingFieldNames = marketingFieldNames.map(function (fieldName) {
    return "first_touch_" + fieldName;
  });
  var latestTouchMarketingFieldNames = marketingFieldNames.map(function (fieldName) {
    return "latest_touch_" + fieldName;
  });
  var attributionFieldNames = marketingFieldNames.concat(firstTouchMarketingFieldNames, latestTouchMarketingFieldNames,
    acquisitionFieldNames,
    acquisitionFieldNames.map(function (fieldName) { return "first_touch_" + fieldName; }),
    acquisitionFieldNames.map(function (fieldName) { return "latest_touch_" + fieldName; }), [
    "first_landing_page",
    "landing_page",
    "referrer",
    "attribution_updated_at",
    "attribution_session_id",
    "attribution_expires_at",
    "first_touch_landing_page",
    "first_touch_referrer",
    "first_touch_at",
    "latest_touch_landing_page",
    "latest_touch_referrer",
    "latest_touch_at",
  ]);
  var modal;
  var lastFocused;
  var currentAttribution = {};
  var quoteIntent;

  function setupQuoteIntent(form) {
    if (!form) return null;
    var service = form.querySelector('select[name="service-type"]');
    var notes = form.querySelector('textarea[name="notes"]');
    if (!service || !notes) return null;

    var recurringService = "Recurring cleaning";
    var combinedService = "Deep + recurring cleaning";
    if (!Array.prototype.some.call(service.options, function (option) {
      return option.value === combinedService;
    })) combinedService = recurringService;
    var defaultNotes = "Please quote the first deep clean and the price per recurring visit separately.";
    var serviceTouched = false;
    var notesTouched = false;
    var automaticService = "";
    var notesDefaulted = false;
    var activeIntent = "";

    function clearDefaultNotes() {
      if (notesDefaulted && notes.value === defaultNotes) notes.value = "";
      notesDefaulted = false;
    }

    function clearDefaults() {
      if (automaticService && service.value === automaticService) service.value = "";
      automaticService = "";
      clearDefaultNotes();
    }

    function onServiceEdit() {
      serviceTouched = true;
      automaticService = "";
      if (service.value !== combinedService) clearDefaultNotes();
    }

    function onNotesEdit() {
      notesTouched = true;
      notesDefaulted = false;
    }

    service.addEventListener("input", onServiceEdit);
    service.addEventListener("change", onServiceEdit);
    notes.addEventListener("input", onNotesEdit);
    notes.addEventListener("change", onNotesEdit);
    form.addEventListener("reset", function () {
      serviceTouched = false;
      notesTouched = false;
      automaticService = "";
      notesDefaulted = false;
      activeIntent = "";
    });

    return {
      open: function (trigger) {
        var intent = "";
        if (trigger && trigger.hasAttribute("data-quote-recurring")) intent = "recurring";
        if (trigger && trigger.hasAttribute("data-quote-both-prices")) intent = "both";
        if (trigger && trigger.hasAttribute("data-quote-deep-clean")) intent = "deep";
        if (intent !== activeIntent) {
          clearDefaults();
          activeIntent = intent;
        }
        if (!intent || serviceTouched || notesTouched || service.value || notes.value) return;
        var defaultService = intent === "deep" ? "Deep clean" : intent === "both" ? combinedService : recurringService;
        service.value = defaultService;
        if (service.value !== defaultService) return;
        automaticService = defaultService;
        if (intent === "both") {
          notes.value = defaultNotes;
          notesDefaulted = true;
        }
      },
    };
  }

  function getFocusable(container) {
    var controls = container.querySelectorAll("a[href], button, input, select, textarea, [tabindex]");
    return Array.prototype.filter.call(controls, function (control) {
      return control.tabIndex >= 0 &&
        control.type !== "hidden" &&
        !control.matches(":disabled") &&
        !control.closest('[hidden], [inert], [aria-hidden="true"]') &&
        control.getClientRects().length > 0 &&
        window.getComputedStyle(control).visibility === "visible";
    });
  }

  function openModal(event) {
    if (!modal) return;
    if (event) event.preventDefault();
    var locationField = modal.querySelector('input[name="service-area"]');
    var locationMatch = window.location.pathname.match(/^\/service-location\/([^/]+)\/?$/i);
    if (locationField && locationMatch && !locationField.value.trim()) {
      locationField.value = locationMatch[1].split("-").map(function (part) {
        return part.charAt(0).toUpperCase() + part.slice(1);
      }).join(" ");
    }
    if (quoteIntent) quoteIntent.open(event && event.currentTarget);
    lastFocused = document.activeElement;
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("modal-open");
    var dialog = modal.querySelector(".quote-modal");
    if (dialog) dialog.scrollTop = 0;
    var content = modal.querySelector(".quote-modal-inner");
    if (content) content.scrollTop = 0;
    var closeButton = modal.querySelector("[data-close-quote]");
    if (closeButton) closeButton.focus();
  }

  function closeModal() {
    if (!modal) return;
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    document.body.classList.remove("modal-open");
    if (lastFocused && typeof lastFocused.focus === "function") lastFocused.focus();
  }

  function trapFocus(event) {
    if (!modal || !modal.classList.contains("is-open") || event.key !== "Tab") return;
    var focusable = getFocusable(modal);
    if (!focusable.length) return;
    var active = document.activeElement;
    var current = focusable.indexOf(active);
    // Let Tab move from the focused result to the adjacent actions.
    if (current === -1 && active && (active.matches(".form-error") || active.matches(".form-success")) && modal.contains(active)) return;
    if (event.shiftKey && current <= 0) {
      event.preventDefault();
      focusable[focusable.length - 1].focus();
    } else if (!event.shiftKey && (current === -1 || current === focusable.length - 1)) {
      event.preventDefault();
      focusable[0].focus();
    }
  }

  function setFormState(form, type, message) {
    var success = form.querySelector(".form-success");
    var error = form.querySelector(".form-error");
    if (success) success.style.display = type === "success" ? "block" : "none";
    if (error) error.style.display = type === "error" ? "block" : "none";
    if (type === "success" && success && message) success.textContent = message;
    if (error) error.textContent = type === "error" ? message : "";
  }

  function revealQuoteResult(result) {
    if (!result || !result.getClientRects().length) return;
    result.setAttribute("tabindex", "-1");
    result.focus({ preventScroll: true });
    result.scrollIntoView({ block: "center", behavior: "instant" });
  }

  function clearPreviousReceipt(event) {
    var success = event.currentTarget.querySelector(".form-success");
    if (success) success.style.display = "none";
  }

  function showQuoteRecovery(form, pending) {
    setFormState(form, "error", pending
      ? "Still waiting for confirmation. Please keep this page open. You can call or text to check whether we received your request."
      : "We couldn't confirm receipt of your quote request. Try again, or call or text (801) 604-2189.");
    var error = form.querySelector(".form-error");
    if (!error) return;

    var actions = document.createElement("span");
    actions.style.display = "flex";
    actions.style.flexWrap = "wrap";
    actions.style.columnGap = "16px";
    [["tel:", "Call Sun Ray"], ["sms:", "Text Sun Ray"]].forEach(function (action) {
      var link = document.createElement("a");
      link.setAttribute("href", action[0] + "+18016042189");
      link.textContent = action[1];
      link.style.display = "inline-flex";
      link.style.alignItems = "center";
      link.style.minHeight = "44px";
      link.style.textDecoration = "underline";
      actions.appendChild(link);
    });
    error.appendChild(actions);
    error.setAttribute("tabindex", "-1");
    if (!pending) error.focus();
  }

  function isValidUsPhoneNumber(value) {
    var digits = String(value || "").replace(/\D/g, "");
    return digits.length === 10 || (digits.length === 11 && digits.charAt(0) === "1");
  }

  function validatePhoneField(form) {
    var phone = form.querySelector('input[name="phone"]');
    if (!phone) return true;

    phone.setCustomValidity("");
    if (isValidUsPhoneNumber(phone.value)) return true;

    var message = "Please enter a 10-digit U.S. phone number.";
    phone.setCustomValidity(message);
    phone.reportValidity();
    setFormState(form, "error", message);
    return false;
  }

  function cleanText(element) {
    if (!element) return "";
    var text = element.getAttribute("aria-label") || element.textContent || element.value || "";
    return text.replace(/\s+/g, " ").trim().slice(0, 120);
  }

  function createEventId(prefix) {
    return prefix + "_" + Date.now() + "_" + Math.random().toString(36).slice(2, 10);
  }

  function sanitizeAttributionValue(value, maxLength) {
    return String(value || "")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, maxLength || 1000);
  }

  function referrerOrigin(value) {
    try {
      var parsed = new URL(value);
      // Conversation paths and query strings may contain private information.
      return /^https?:$/.test(parsed.protocol) ? parsed.origin + "/" : "";
    } catch (error) {
      return "";
    }
  }

  function referrerHost(value) {
    try {
      return new URL(referrerOrigin(value)).hostname.toLowerCase().replace(/^www\./, "");
    } catch (error) {
      return "";
    }
  }

  function isExternalReferrer(value) {
    var host = referrerHost(value);
    return Boolean(host && host !== referrerHost(window.location.href) && host !== "sunray-cleaning.com");
  }

  function aiSource(value) {
    var source = String(value || "").toLowerCase().replace(/^www\./, "");
    var sources = {
      "chatgpt": "chatgpt", "chatgpt.com": "chatgpt", "chat.openai.com": "chatgpt",
      "openai": "chatgpt", "openai.com": "chatgpt",
      "perplexity": "perplexity", "perplexity.ai": "perplexity",
      "claude": "claude", "claude.ai": "claude",
      "gemini": "gemini", "gemini.google.com": "gemini",
      "copilot": "copilot", "copilot.microsoft.com": "copilot",
    };
    return Object.prototype.hasOwnProperty.call(sources, source) ? sources[source] : "";
  }

  function classifyAcquisition(marketing, referrer) {
    var source = String(marketing.utm_source || "").toLowerCase();
    var medium = String(marketing.utm_medium || "").toLowerCase();
    var paid = /^(cpc|ppc|paid|paidsearch|paid_search|paid_social|paidsocial|display|cpm|cpa|cpv|retargeting)$/.test(medium);
    var ai = aiSource(source);
    var google = /^(google|google\.com|googleads|google_ads|adwords)$/.test(source);
    var safeSource = /^[a-z0-9][a-z0-9_.-]{0,99}$/.test(source) ? source : "other";
    var result = function (channel, provider, evidence) {
      return { acquisition_channel: channel, acquisition_source: provider, acquisition_evidence: evidence };
    };

    // A Google click ID is stronger paid evidence than the referring website.
    if (marketing.gclid || marketing.gbraid || marketing.wbraid) return result("paid_google", "google", "google_click_id");
    if (paid) {
      if (ai === "chatgpt") return result("paid_openai", "chatgpt", "paid_utm");
      if (google) return result("paid_google", "google", "paid_utm");
      return result("paid_other", ai || safeSource, "paid_utm");
    }
    if (ai) return result("ai_referral", ai, "utm_source");
    if (google && medium === "organic") return result("organic_search", "google", "utm_source_medium");
    if (Object.keys(marketing).some(function (key) { return Boolean(marketing[key]); })) {
      return result("tagged_other", safeSource, "campaign_parameters");
    }
    if (isExternalReferrer(referrer)) {
      var host = referrerHost(referrer);
      var referringAi = aiSource(host);
      if (referringAi) return result("ai_referral", referringAi, "referrer");
      var searchSources = {
        "google.com": "google", "bing.com": "bing", "search.yahoo.com": "yahoo",
        "duckduckgo.com": "duckduckgo", "search.brave.com": "brave",
      };
      if (Object.prototype.hasOwnProperty.call(searchSources, host)) return result("organic_search", searchSources[host], "referrer");
      return result("referral", host, "referrer");
    }
    return result("direct_or_unknown", "unknown", "none");
  }

  function populateAcquisition(attribution) {
    ["first_touch_", "latest_touch_"].forEach(function (prefix) {
      var marketing = {};
      marketingFieldNames.forEach(function (fieldName) { marketing[fieldName] = attribution[prefix + fieldName] || ""; });
      attribution[prefix + "referrer"] = referrerOrigin(attribution[prefix + "referrer"]);
      var classification = classifyAcquisition(marketing, attribution[prefix + "referrer"]);
      acquisitionFieldNames.forEach(function (fieldName) {
        attribution[prefix + fieldName] = classification[fieldName];
        if (prefix === "latest_touch_") attribution[fieldName] = classification[fieldName];
      });
    });
  }

  function readStoredAttribution() {
    try {
      var serialized =
        window.localStorage.getItem(attributionStorageKey) ||
        window.localStorage.getItem(legacyAttributionStorageKey) ||
        "{}";
      var stored = JSON.parse(serialized) || {};
      var expiryValue = stored.attribution_expires_at;
      var updatedAt = Date.parse(stored.attribution_updated_at || "");
      var expiresAt = Date.parse(expiryValue || "");

      if (!Number.isFinite(expiresAt) && Number.isFinite(updatedAt)) {
        expiresAt = updatedAt + attributionTtlMs;
        stored.attribution_expires_at = new Date(expiresAt).toISOString();
      }

      if (Number.isFinite(expiresAt) && expiresAt <= Date.now()) {
        window.localStorage.removeItem(attributionStorageKey);
        window.localStorage.removeItem(legacyAttributionStorageKey);
        return {};
      }

      return stored;
    } catch (error) {
      return {};
    }
  }

  function writeStoredAttribution(attribution) {
    try {
      window.localStorage.setItem(attributionStorageKey, JSON.stringify(attribution));
      window.localStorage.removeItem(legacyAttributionStorageKey);
    } catch (error) {
      // Storage can be unavailable in private or restricted browser contexts.
    }
  }

  function getAttributionSessionId() {
    try {
      var sessionId = window.sessionStorage.getItem(attributionSessionStorageKey);
      if (!sessionId) {
        sessionId = createEventId("session");
        window.sessionStorage.setItem(attributionSessionStorageKey, sessionId);
      }
      return sessionId;
    } catch (error) {
      return createEventId("session");
    }
  }

  function updateAttributionFromPage() {
    var stored = readStoredAttribution();
    var params = new URLSearchParams(window.location.search || "");
    var pageMarketing = {};
    var hasNewClickData = false;
    var now = Date.now();
    var nowIso = new Date(now).toISOString();
    var currentPage = sanitizeAttributionValue(window.location.href, 1000);
    var currentReferrer = referrerOrigin(document.referrer);
    var sessionId = getAttributionSessionId();

    marketingFieldNames.forEach(function (fieldName) {
      var value = sanitizeAttributionValue(params.get(fieldName), 500);
      if (value) {
        pageMarketing[fieldName] = value;
        hasNewClickData = true;
      }
    });

    if (!stored.first_touch_at) {
      stored.first_touch_at = stored.attribution_updated_at || nowIso;
      stored.first_touch_landing_page = stored.first_landing_page || currentPage;
      stored.first_touch_referrer = stored.referrer || currentReferrer;
      marketingFieldNames.forEach(function (fieldName) {
        stored["first_touch_" + fieldName] = sanitizeAttributionValue(
          stored["first_touch_" + fieldName] || stored[fieldName] || pageMarketing[fieldName],
          500
        );
      });
    }

    if (!stored.latest_touch_at) {
      stored.latest_touch_at = stored.attribution_updated_at || stored.first_touch_at || nowIso;
      stored.latest_touch_landing_page = stored.landing_page || stored.first_touch_landing_page || currentPage;
      stored.latest_touch_referrer = stored.referrer || currentReferrer;
      marketingFieldNames.forEach(function (fieldName) {
        var legacyValue = sanitizeAttributionValue(stored[fieldName], 500);
        stored["latest_touch_" + fieldName] = legacyValue;
      });
    }

    if (hasNewClickData || isExternalReferrer(currentReferrer)) {
      stored.latest_touch_at = nowIso;
      stored.latest_touch_landing_page = currentPage;
      stored.latest_touch_referrer = currentReferrer;
      marketingFieldNames.forEach(function (fieldName) {
        var latestValue = sanitizeAttributionValue(pageMarketing[fieldName], 500);
        stored["latest_touch_" + fieldName] = latestValue;
        // Keep the original flat fields as latest-touch aliases for compatibility.
        // Assigning every field clears stale values that are absent from the new click.
        stored[fieldName] = latestValue;
      });
      stored.attribution_expires_at = new Date(now + attributionTtlMs).toISOString();
    } else if (!stored.attribution_expires_at) {
      stored.attribution_expires_at = new Date(now + attributionTtlMs).toISOString();
    }

    stored.first_landing_page = stored.first_touch_landing_page || currentPage;
    stored.landing_page = currentPage;
    populateAcquisition(stored);
    stored.referrer = referrerOrigin(stored.first_touch_referrer || currentReferrer);
    stored.attribution_updated_at = nowIso;
    stored.attribution_session_id = sessionId;
    currentAttribution = stored;
    writeStoredAttribution(stored);
    return stored;
  }

  function isQuoteForm(form) {
    if (!form) return false;
    var formName = [
      form.getAttribute("name"),
      form.getAttribute("data-name"),
      form.getAttribute("id"),
      form.className,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();

    return formName.indexOf("quote") !== -1 || formName.indexOf("lead") !== -1;
  }

  function ensureLeadSourceField(form) {
    if (!isQuoteForm(form) || form.querySelector('[name="how-heard"]')) return;
    var grid = form.querySelector(".field-grid");
    if (!grid) return;
    var label = document.createElement("label");
    label.className = "field full";
    label.appendChild(document.createTextNode("Where did you first hear about Sun Ray? (optional)"));
    var select = document.createElement("select");
    select.setAttribute("name", "how-heard");
    [
      ["", "Choose one"],
      ["Google Search", "Google Search"],
      ["Google Maps", "Google Maps"],
      ["Google AI Overview or AI Mode", "Google AI Overview or AI Mode"],
      ["Ask Maps (Google AI)", "Ask Maps (Google AI)"],
      ["Google ad", "Google ad"],
      ["Google (not sure which)", "Google (not sure which)"],
      ["ChatGPT", "ChatGPT"],
      ["ChatGPT ad", "ChatGPT ad"],
      ["Gemini", "Gemini"],
      ["Claude", "Claude"],
      ["Perplexity", "Perplexity"],
      ["Copilot", "Copilot"],
      ["Brave Search", "Brave Search"],
      ["Facebook or Instagram", "Facebook or Instagram"],
      ["Referral", "Referral"],
      ["Other", "Other"],
    ].forEach(function (optionData) {
      var option = document.createElement("option");
      option.value = optionData[0];
      option.textContent = optionData[1];
      select.appendChild(option);
    });
    label.appendChild(select);
    grid.appendChild(label);
  }

  function ensureSpamTrapFields(form) {
    if (!isQuoteForm(form)) return;

    if (!form.querySelector('input[name="website"]')) {
      var trap = document.createElement("label");
      trap.setAttribute("aria-hidden", "true");
      trap.style.cssText = "position:absolute;left:-10000px;top:auto;width:1px;height:1px;overflow:hidden;";
      trap.textContent = "Website";

      var trapInput = document.createElement("input");
      trapInput.setAttribute("type", "text");
      trapInput.setAttribute("name", "website");
      trapInput.setAttribute("tabindex", "-1");
      trapInput.setAttribute("autocomplete", "off");
      trap.appendChild(trapInput);
      form.appendChild(trap);
    }

    if (!form.querySelector('input[name="form-started-at"]')) {
      var startedAt = document.createElement("input");
      startedAt.setAttribute("type", "hidden");
      startedAt.setAttribute("name", "form-started-at");
      startedAt.value = String(Date.now());
      form.appendChild(startedAt);
    }

    if (!form.querySelector('input[name="submission-elapsed-ms"]')) {
      var elapsed = document.createElement("input");
      elapsed.setAttribute("type", "hidden");
      elapsed.setAttribute("name", "submission-elapsed-ms");
      form.appendChild(elapsed);
    }
  }

  function ensureHiddenField(form, fieldName) {
    var field = form.querySelector('input[name="' + fieldName + '"]');
    if (!field) {
      field = document.createElement("input");
      field.setAttribute("type", "hidden");
      field.setAttribute("name", fieldName);
      form.appendChild(field);
    }
    return field;
  }

  function ensureAttributionFields(form) {
    if (!isQuoteForm(form)) return;
    attributionFieldNames.forEach(function (fieldName) {
      ensureHiddenField(form, fieldName);
    });
    populateAttributionFields(form);
  }

  function populateAttributionFields(form) {
    if (!isQuoteForm(form)) return;
    var attribution = currentAttribution && Object.keys(currentAttribution).length ? currentAttribution : updateAttributionFromPage();

    attributionFieldNames.forEach(function (fieldName) {
      var field = ensureHiddenField(form, fieldName);
      field.value = sanitizeAttributionValue(attribution[fieldName], 1000);
    });
  }

  function updateSpamTrapTiming(form) {
    var startedAt = form.querySelector('input[name="form-started-at"]');
    var elapsed = form.querySelector('input[name="submission-elapsed-ms"]');
    if (!startedAt || !elapsed) return;

    var startedAtMs = Number.parseInt(startedAt.value || "0", 10);
    if (!startedAtMs) {
      startedAt.value = String(Date.now());
      elapsed.value = "";
      return;
    }

    elapsed.value = String(Math.max(0, Date.now() - startedAtMs));
  }

  function getSectionLabel(element) {
    var section = element.closest("header, footer, section, nav, [data-section], .hero-actions, .cta-actions, .form-actions");
    if (!section) return "";

    return (
      section.getAttribute("data-section") ||
      section.getAttribute("aria-label") ||
      (typeof section.className === "string" ? section.className.split(/\s+/).slice(0, 3).join(" ") : "") ||
      section.tagName.toLowerCase()
    );
  }

  function getCtaType(element) {
    var href = (element.getAttribute("href") || "").toLowerCase();
    var text = cleanText(element).toLowerCase();
    var type = (element.getAttribute("type") || "").toLowerCase();
    var form = element.form || element.closest("form");

    if ((type === "submit" || element.tagName.toLowerCase() === "button") && isQuoteForm(form)) {
      return "submit";
    }

    if (href.indexOf("tel:") === 0) return "call";
    if (href.indexOf("sms:") === 0) return "text";
    if (element.hasAttribute("data-open-quote") || href === "#quote-form") return "quote";
    if (!href || !/\bquote\b/.test(text)) return "";
    try {
      var target = new URL(element.getAttribute("href"), window.location.href);
      if (target.origin === window.location.origin && /^\/contact\/?$/.test(target.pathname)) return "quote";
    } catch (_) {
      return "";
    }

    return "";
  }

  function pushTrackingEvent(eventName, payload, eventId) {
    var data = {
      event: eventName,
      event_id: sanitizeAttributionValue(eventId, 200) || createEventId(eventName),
      event_timeout: 1500,
    };

    Object.keys(payload || {}).forEach(function (key) {
      data[key] = payload[key];
    });

    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push(data);
  }

  function trackCtaClick(element, ctaType) {
    pushTrackingEvent(ctaEventNames[ctaType], {
      cta_type: ctaType,
      cta_text: cleanText(element),
      cta_url: (element.getAttribute("href") || "").split("?")[0].split("#")[0],
      cta_section: getSectionLabel(element),
      page_location: window.location.origin + window.location.pathname,
      page_title: document.title,
      conversion_value: 1,
      currency: "USD",
    });
  }

  function handleGuideContact(event) {
    if (!event.target || typeof event.target.closest !== "function") return;
    var link = event.target.closest('a[href="tel:+18016042189"], a[href="sms:+18016042189"]');
    if (!link) return;
    var href = link.getAttribute("href");
    var type = href.indexOf("tel:") === 0 ? "call" : "text";
    pushTrackingEvent(ctaEventNames[type], {
      cta_type: type,
      cta_text: type === "call" ? "Call Sun Ray" : "Text Sun Ray",
      cta_url: href,
      cta_section: getSectionLabel(link) || "article",
      page_location: window.location.origin + window.location.pathname,
      page_title: document.title,
    });
  }

  function handleCtaClick(event) {
    if (!event.target || typeof event.target.closest !== "function") return;

    var element = event.target.closest("a, button, input[type='submit']");
    if (!element) return;

    var ctaType = getCtaType(element);
    if (!ctaType || !ctaEventNames[ctaType]) return;

    trackCtaClick(element, ctaType);
  }

  function sendLeadConversionEvent(form, leadId) {
    var payload = {
      lead_id: leadId || "",
      form_name: "Sun Ray Quote Request",
      lead_type: "quote_form",
      page_location: window.location.href,
      page_title: document.title,
      conversion_value: 1,
      currency: "USD",
    };

    marketingFieldNames.concat(acquisitionFieldNames).forEach(function (fieldName) {
      var field = form ? form.querySelector('input[name="' + fieldName + '"]') : null;
      var value = field ? field.value : currentAttribution[fieldName];
      if (value) payload[fieldName] = value;
    });

    ["acquisition_channel", "acquisition_source"].forEach(function (fieldName) {
      var prefixedName = "first_touch_" + fieldName;
      var field = form ? form.querySelector('input[name="' + prefixedName + '"]') : null;
      var value = field ? field.value : currentAttribution[prefixedName];
      if (value) payload[prefixedName] = value;
    });

    var howHeard = form ? form.querySelector('[name="how-heard"]') : null;
    if (howHeard && howHeard.value) payload.self_reported_source = howHeard.value;
    var serviceType = form ? form.querySelector('[name="service-type"]') : null;
    var allowedServiceTypes = ["Recurring cleaning", "Deep clean", "Move-in / move-out", "Airbnb / VRBO turnover", "Not sure yet", "Deep + recurring cleaning"];
    if (serviceType && allowedServiceTypes.indexOf(serviceType.value) !== -1) payload.service_type = serviceType.value;
    pushTrackingEvent("sunray_lead_form_submit", payload, leadId);
  }

  async function handleQuoteSubmit(event) {
    var form = event.currentTarget;
    var action = form.getAttribute("action");
    if (!action || action === "#") return;

    event.preventDefault();
    var submitButton = form.querySelector('button[type="submit"]');
    if (submitButton && submitButton.disabled) return;
    if (!validatePhoneField(form)) return;
    ensureSpamTrapFields(form);
    ensureAttributionFields(form);
    updateSpamTrapTiming(form);
    populateAttributionFields(form);
    var previousText = submitButton ? submitButton.textContent : "";
    setFormState(form, "", "");

    if (submitButton) {
      submitButton.disabled = true;
      submitButton.textContent = "Sending...";
    }

    var response;
    var payload;
    // Keep the original request alive, including while reading a slow response body.
    var slowNotice = window.setTimeout(function () {
      showQuoteRecovery(form, true);
    }, 15000);
    try {
      response = await fetch(action, {
        method: "POST",
        body: new FormData(form),
        headers: {
          accept: "application/json",
        },
      });
      payload = await response.json();
    } catch (_) {
      showQuoteRecovery(form);
      return;
    } finally {
      window.clearTimeout(slowNotice);
      if (submitButton) {
        submitButton.disabled = false;
        submitButton.textContent = previousText;
      }
    }

    if ((response.status === 400 || response.status === 422) && payload && payload.ok === false &&
        typeof payload.message === "string" && payload.message.trim()) {
      setFormState(form, "error", payload.message);
      revealQuoteResult(form.querySelector(".form-error"));
      return;
    }
    if (!response.ok || !payload || payload.ok !== true ||
        (payload.message != null && typeof payload.message !== "string") ||
        (payload.trackConversion != null && typeof payload.trackConversion !== "boolean") ||
        (payload.leadId != null && typeof payload.leadId !== "string")) {
      showQuoteRecovery(form);
      return;
    }

    setFormState(form, "success", payload.message || "Thanks. Your quote request was received.");
    if (payload.trackConversion !== false) {
      sendLeadConversionEvent(form, payload.leadId);
    }
    form.reset();
    var startedAt = form.querySelector('input[name="form-started-at"]');
    if (startedAt) startedAt.value = String(Date.now());
    populateAttributionFields(form);
    revealQuoteResult(form.querySelector(".form-success"));
  }

  document.addEventListener("DOMContentLoaded", function () {
    updateAttributionFromPage();
    if (!attributionOnly) document.addEventListener("click", handleCtaClick, true);
    else if (guideContacts) document.addEventListener("click", handleGuideContact, true);

    document.querySelectorAll(".site-header").forEach(function (header) {
      var toggle = header.querySelector(".nav-toggle");
      var nav = header.querySelector(".nav-links");
      if (!toggle || !nav) return;

      toggle.addEventListener("click", function () {
        var isOpen = header.classList.toggle("is-menu-open");
        toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
        toggle.setAttribute("aria-label", isOpen ? "Close menu" : "Open menu");
      });

      nav.addEventListener("click", function (event) {
        if (!event.target.closest("a")) return;
        header.classList.remove("is-menu-open");
        toggle.setAttribute("aria-expanded", "false");
        toggle.setAttribute("aria-label", "Open menu");
      });
    });

    if (attributionOnly) return;
    modal = document.querySelector("[data-quote-modal]");
    document.querySelectorAll(".quote-form").forEach(function (form) {
      ensureLeadSourceField(form);
      ensureSpamTrapFields(form);
      ensureAttributionFields(form);
      var phone = form.querySelector('input[name="phone"]');
      if (phone) {
        phone.setAttribute("inputmode", "tel");
        phone.setAttribute("title", "Enter a 10-digit U.S. phone number");
        phone.addEventListener("input", function () {
          phone.setCustomValidity("");
        });
      }
      form.addEventListener("submit", handleQuoteSubmit);
      form.addEventListener("input", clearPreviousReceipt);
      form.addEventListener("change", clearPreviousReceipt);
    });

    if (!modal) return;

    if (document.querySelector("[data-quote-both-prices]") ||
        document.querySelector("[data-quote-deep-clean]") ||
        document.querySelector("[data-quote-recurring]")) {
      quoteIntent = setupQuoteIntent(modal.querySelector(".quote-form"));
    }

    document.querySelectorAll("[data-open-quote]").forEach(function (trigger) {
      trigger.addEventListener("click", openModal);
    });

    document.querySelectorAll("[data-close-quote]").forEach(function (trigger) {
      trigger.addEventListener("click", closeModal);
    });

    modal.addEventListener("click", function (event) {
      if (event.target === modal) closeModal();
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && modal.classList.contains("is-open")) closeModal();
      trapFocus(event);
    });
  });
})();
