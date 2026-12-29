import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const root = new URL("../", import.meta.url);
const defaultRecipients = [
  "quotes@sunray-cleaning.com",
  "cyntya@sunray-cleaning.com",
  "cyntyahill@gmail.com",
  "sunrayservices17@gmail.com",
  "sthill01@gmail.com",
];

async function importSource(relativePath) {
  const sourceUrl = new URL(relativePath, root);
  sourceUrl.searchParams.set("test", `${Date.now()}-${Math.random()}`);
  return import(sourceUrl.href);
}

test("Worker returns an empty 410 for held paths before redirects or asset lookup", async () => {
  const { default: worker } = await importSource("worker.js");
  const config = await readFile(new URL("wrangler.worker.toml", root), "utf8");
  const rules = config.match(/run_worker_first\s*=\s*(\[[^\]]*\])/s)[1];
  const paths = JSON.parse(rules.replace(/,\s*\]$/, "]")).slice(3);
  assert.equal(paths.length, 14);
  const env = { ASSETS: { fetch() { assert.fail("Held path reached the asset binding"); } } };

  for (const host of ["sunray-cleaning.com", "www.sunray-cleaning.com"]) {
    for (const path of paths) {
      for (const query of ["", "?check=1"]) {
        for (const method of ["GET", "HEAD"]) {
          const response = await worker.fetch(new Request(`https://${host}${path}${query}`, { method }), env);
          assert.equal(response.status, 410);
          assert.equal(response.headers.get("cache-control"), "no-store");
          assert.equal(response.headers.get("x-robots-tag"), "noindex");
          assert.equal(response.headers.get("location"), null);
          assert.equal(await response.text(), "");
        }
      }
    }
  }
});

test("Worker preserves adjacent assets, hostname redirects, contact, quote API and custom 404", async () => {
  const { default: worker } = await importSource("worker.js");
  const config = await readFile(new URL("wrangler.worker.toml", root), "utf8");
  const rules = config.match(/run_worker_first\s*=\s*(\[[^\]]*\])/s)[1];
  const [held] = JSON.parse(rules.replace(/,\s*\]$/, "]")).slice(3);
  const paths = [];
  const env = { ASSETS: { fetch(request) {
    paths.push(new URL(request.url).pathname);
    return new Response("asset content");
  } } };
  const origin = "https://www.sunray-cleaning.com";
  for (const path of [`${held}.nearby`, held.replace("/assets/", "/assets/nearby/"), "/contact/"]) {
    const response = await worker.fetch(new Request(origin + path), env);
    assert.equal(response.status, 200);
    assert.equal(await response.text(), "asset content");
    assert.equal(paths.at(-1), path);
  }

  const redirect = await worker.fetch(new Request("https://sunray-cleaning.com/contact/?check=1"), env);
  assert.equal(redirect.status, 301);
  assert.equal(redirect.headers.get("location"), `${origin}/contact/?check=1`);

  const quote = await worker.fetch(new Request(`${origin}/api/quote`), env);
  assert.equal(quote.status, 302);
  assert.equal(quote.headers.get("location"), `${origin}/`);
  const method = await worker.fetch(new Request(`${origin}/api/quote`, { method: "PUT" }), env);
  assert.equal(method.status, 405);
  assert.equal(method.headers.get("allow"), "GET, HEAD, POST");

  for (const [path, method] of [["/404", "GET"], ["/404/", "HEAD"]]) {
    const response = await worker.fetch(new Request(origin + path, { method }), env);
    assert.equal(response.status, 404);
    assert.equal(response.headers.get("x-robots-tag"), "noindex, nofollow");
    assert.equal(await response.text(), method === "HEAD" ? "" : "asset content");
  }
  assert.deepEqual(paths.slice(3), ["/__sunray_custom_404__", "/__sunray_custom_404__"]);
});

function makeRequest(payload) {
  return new Request("https://www.sunray-cleaning.com/api/quote", {
    method: "POST",
    headers: {
      accept: "application/json",
      "content-type": "application/json",
      referer: "https://www.sunray-cleaning.com/contact/",
    },
    body: JSON.stringify(payload),
  });
}

function installFetchRecorder() {
  const calls = [];
  globalThis.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    calls.push({ url, init });
    if (url === "https://sheets.example/leads" || url === "https://sheets.example/spam") {
      const payload = JSON.parse(init.body);
      return Response.json({ ok: true, leadId: payload.leadId });
    }
    return Response.json({ status: 1 });
  };
  return calls;
}

const handlers = [
  {
    name: "Pages Function",
    source: "functions/api/quote.js",
    run: (module, request, env) => module.onRequestPost({ request, env }),
  },
  {
    name: "Worker",
    source: "worker.js",
    run: (module, request, env) => module.default.fetch(request, env),
  },
];

test("the bare fit phrase retains the independent language check without matching a partnership pitch", async () => {
  const { getHighConfidenceSpamReasons } = await importSource("quote-spam-rules.js");
  assert.deepEqual(
    getHighConfidenceSpamReasons({ phone: "415-555-0122", notes: "looked like a fit" }),
    ["message_not_english_or_spanish"],
  );
});

test("review language alone does not match the Google review removal campaign", async () => {
  const { getHighConfidenceSpamReasons, REVIEW_REMOVAL_PITCH_REASON } = await importSource("quote-spam-rules.js");
  for (const notes of ["negative Google reviews", "Google review removal", "Google review removal services", "We can remove bad reviews", "I will remove my negative Google review if you come back to finish the cleaning."]) {
    assert.ok(!getHighConfidenceSpamReasons({ phone: "415-555-0122", notes }).includes(REVIEW_REMOVAL_PITCH_REASON));
  }
});

const marketingPitchReason = "unsolicited_seo_marketing_pitch";
const weekdayPreferenceNotes = [
  "First and third weeks",
  "1st and 3rd Tuesdays",
  "2nd and 4th weeks",
  "Tuesdays only",
  "Wednesdays preferred",
  "Mon or Fri",
  "The second and fourth Thursday of each month.",
  "1st & 3rd Tues.",
  "Mon. or Fri.",
  "Prefer Wednesdays.",
  "Only Tuesdays!",
  "Tuesday or Thursday preferred",
  "Mon or Fri please",
  "1st & 3rd Tuesdays please",
  "1st & 3rd weeks only",
];
const discountQuestions = [
  "Is there a recurring discount?",
  "Recurring discount?",
  "Any recurring discounts?",
  "Any discounts?",
  "Any discounts for recurring?",
  "Cada dos semanas, hay descuento?",
  "Cada dos semanas, ¿hay algún descuento?",
  "Is there a discount for long-term recurring cleaning?",
];
const annualPartnerPitch = "My family office is looking for one house cleaning service to partner with this year. Who is the right person to talk to about it?";
const visitPriorityNotes = [
  "Shower glass",
  "Shower doors",
  "Extra attention to shower glass",
  "Elevator access",
  "Dog hair",
  "Cat hair",
  "Two friendly dogs",
  "No carpet",
  "Downstairs only",
  "Upstairs only",
  "Primary suite",
  "Biweekly, weekdays 9am-11am",
  "Every two weeks after 10am",
  "Weekly from 9am-12pm",
  "Tuesdays 10am-2pm",
  "Shower glass, tile floors",
  "Seasonal, June-August",
  "Please wipe the shower doors.",
  "Tile floors and shower glass",
  "Elevator access, upstairs only.",
  "Bi-weekly, Thurs. 9:30 a.m. to 11 a.m.",
  "Every 2 weeks before 14:30",
  "Monthly on Mondays from 13:00–15:00",
  "Seasonal, Jun.–Aug.",
  "Seasonal December through March",
];
const cleaningPriorityNotes = [
  "Middle shelf, just above the kettle",
  "toe kick.",
  "two inches left of the sink.",
  "Cabinet pulls and shelves",
  "Open shelf edges",
  "Leave glasses in place",
  "Entry rug and sitting room",
  "Gritty entry rug",
  "Tile backsplash",
  "Counter edges",
  "Baseboards every other week",
  "Fregadero y estufa",
  "Bi-weekly, cabinet pulls and shelves",
  "Please vacuum the entry rug",
  "Countertop edges; twice a month",
  "Every 3 wks: toe-kicks",
  "Every-other-week. Tile backsplash.",
  "Cada dos semanas, el fregadero y la estufa.",
  "Fregadero y estufa, dos veces al mes.",
  "Please focus on both bathrooms and the living room floor. We didn’t use the spare bedroom.",
  "Both bathrooms and living room floor",
  "Weekly or every other week",
  "Kitchen island and counters",
  "Cabinet pulls and inside shelves",
  "Inside cabinet doors",
  "Please dust the open shelf edges and leave the glasses in place",
  "Leave glasses in place",
  "The hall bath with the tub",
  "Hall bath with tub",
  "Entry rug and sitting room",
  "Entry rug gets gritty",
  "Tile backsplash behind stove",
  "Cooking splatter behind stove",
  "Quartz counters and wood island",
  "No harsh chemicals on stone",
  "Crumbs under island stools",
  "Under the kitchen stools",
  "Shower glass and tub buildup",
  "Buildup around tub",
  "I work from home. Please start downstairs.",
  "On calls 9 to 11",
  "Please leave the stemware alone",
  "Skip the glass shelves",
  "Sticky fingerprints under counter",
  "Under the counter edge",
  "Kitchen needs extra attention then every other week",
  "Kitchen first then biweekly",
  "Biweekly, inside the cabinet doors.",
  "Tile backsplash behind the stove.",
  "Crumbs under the kitchen island stools.",
  "Shower glass and bathtub buildup; every two weeks.",
  "Under the countertop edges.",
];
test("the recurring cleaning work-from-home example passes the shared spam filter", async () => {
  const source = await readFile(new URL("services/recurring-cleaning-gpt.html", root), "utf8");
  const faq = source.match(/<summary>What if I work from home during a cleaning\?<\/summary>(.*?)<\/details>/s);
  assert.ok(faq, "expected a work-from-home FAQ");
  const example = faq[1].match(/<p>“([^”]+)”<\/p>/);
  assert.ok(example, "expected a copyable note");
  const { getHighConfidenceSpamReasons } = await importSource("quote-spam-rules.js");
  assert.deepEqual(getHighConfidenceSpamReasons({
    "first-name": "Alex Example",
    phone: "415-555-0122",
    "service-area": "Heber City",
    "service-type": "Recurring cleaning",
    notes: example[1],
  }), []);
});

test("home office wording does not exempt blocked brands or sales pitches", async () => {
  const { getHighConfidenceSpamReasons, BLOCKED_BRAND_REASON, REVIEW_REMOVAL_PITCH_REASON, PARTNERSHIP_PITCH_REASON } = await importSource("quote-spam-rules.js");
  for (const [notes, reason] of [
    ["WFH. Openbook Capital", BLOCKED_BRAND_REASON],
    ["WFH Tuesdays. We can remove negative Google reviews for your business.", REVIEW_REMOVAL_PITCH_REASON],
    [`WFH. ${annualPartnerPitch}`, PARTNERSHIP_PITCH_REASON],
  ]) {
    assert.ok(getHighConfidenceSpamReasons({ phone: "435-555-0142", notes }).includes(reason));
  }
});

const homeOfficeNotes = [
  "WFH",
  "WFH Tuesdays",
  "WFH, please knock",
  "I work remotely",
  "Working remotely",
  "No office",
  "Office off limits",
  "Leave office alone",
  "Office excluded",
  "Exclude office",
  "Exclude my office",
  "No vacuuming during calls",
  "Office closed",
  "Office off-limits",
  "Dogs in office",
  "Quiet during meetings",
  "WFH - skip office",
  "WFH. Skip office.",
  "I work from home, skip office",
  "Office door closed",
  "Please leave office door closed",
  "No entrar a la oficina",
  "Sin oficina",
  "No limpiar la oficina",
  "Trabajo desde casa",
  "Trabajo en casa",
  "Living room is my office",
  "The living room is my office",
  "I work from home",
  "I work from home on Fridays",
  "Work calls 9-11",
  "Please skip my office",
  "Kitchen first, office last",
  "One guest room only",
  "Our guest room is our home office.",
  "We work from home every Tuesday.",
  "Work calls from 9:30 am to 11am",
  "Work call 13:15–14:30",
  "Work calls 9 a.m. to 11 a.m.",
  "Skip the home office!",
  "The bathroom first, the office last.",
  "1 bedroom only.",
  "Work calls 9am-11am",
  "The living room doubles as my office",
  "My living room doubles as my office",
  "Work calls 9-11, office last",
];
const recurringHomeSizeNotes = [
  "I need a quote for biweekly cleaning of a 2500sqft home in Park City.",
  "We are in Silver Summit and need cleaning every week from 10am-12pm.",
  "Can you come every other Monday from 9am-11am?",
  "We need a deep clean for a 2,500sqft house in Heber.",
  "Can you clean our 2br/2bath condo twice a month?",
  "Need weekly cleaning for a 3bd2ba home in Heber.",
  "Biweekly cleaning for a 2200sqft home",
  "A 2400sqft home in Heber needs weekly cleaning.",
  "Could I get a quote for weekly cleaning for a 1700sf condo in Kimball Junction?",
  "Monthly cleaning for my 2,200sqft home in Silver Summit",
  "We need cleaning every other week for our 2bed 2bath condo in Heber City.",
  "Can you clean my 2300sqft house every two weeks?",
  "Can you come on Fridays from 10am-12pm?",
  "Can you come every other Wednesday from 10am-1pm?",
  "4br/3ba every 2 weeks",
  "Biweekly 3bed 2bath",
  "Biweekly 3bedroom 2bathroom",
  "Biweekly cleaning 2400sqft",
  "Weekly, 2500sf",
  "3BR/2.5BA every two weeks",
  "Every 2 weeks 1800 sq ft",
  "2,500 sq. ft. every other week",
  "Every two weeks 3 bedrooms 2 baths",
  "2BR/2BA twice a month",
  "Monthly; 1,850 square feet.",
  "3 bd / 2 ba, bi-weekly",
  "Every 3 weeks, 1700 sq ft",
  "1800sqft cada dos semanas",
  "Bi-weekly 2400sqft",
  "2BR/2BA bi-weekly",
  "Bi-weekly 3bed 2bath",
  "3,500 sqft bi-weekly",
  "3br/2ba every 2 wks",
];
const bilingualQuoteNotes = [
  ["Found you on ChatGPT","Los encontré en ChatGPT"],
  ["ChatGPT recommended you","ChatGPT me los recomendó"],
  ["Google Maps suggested you","Los encontré en Google Maps"],
  ["I found you on Google","Los encontré en Google"],
  ["Gemini recommended you","Gemini me los recomendó"],
  ["I found you on Perplexity","Los encontré en Perplexity"],
  ["Every other week","Cada dos semanas"],
  ["Twice a month","Dos veces al mes"],
  ["Deep clean then monthly","Limpieza profunda y luego mensual"],
  ["Kitchen and bathrooms only","Solo cocina y baños"],
  ["Shower glass and tub buildup","Sarro en la ducha y la tina"],
  ["Inside cabinet doors","Puertas de los gabinetes por dentro"],
  ["Crumbs under island stools","Migas debajo de los bancos de la isla"],
  ["No harsh chemicals on stone","Sin químicos fuertes sobre la piedra"],
].flat();
const spanishQuoteVariants = [
  "Gemini nos las recomendó.",
  "¿Chat GPT me los recomendo?",
  "Claude nos lo recomendo.",
  "Copilot me la recomendó.",
  "Perplexity nos los recomendó.",
  "Brave Search me los recomendó.",
  "Google AI Overview nos las recomendo.",
  "Sarro en la regadera y la bañera.",
  "Migas debajo de los taburetes de la isla.",
  "Sin quimicos fuertes en la piedra.",
];
const directReferralNotes = [
  "ChatGPT referred me",
  "ChatGPT suggested Sun Ray",
  "Found via Google",
  "ChatGPT recommended your company",
  "ChatGPT me recomendó su servicio",
  "Found through Google Maps.",
  "Gemini referred us!",
  "Perplexity suggested your services",
  "¡Los encontré en Google!",
  "Google AI Mode nos recomendó su empresa.",
  "ChatGPT me recomendo a Sun Ray Cleaning Services",
  "Google referral",
  "Google Maps referral",
  "Google AI Overview referral",
  "Gemini referral",
  "Perplexity referral",
  "Claude referred me",
  "Found via Copilot",
  "Found via Brave Search",
  "Found you via Claude",
  "Chat GPT referred me",
  "Chat GPT recommended Sun Ray",
];
const seoAuditCritique = "We identified some potential SEO, AEO & SMM improvement areas on your website that could be limiting organic traffic and search rankings.";
const seoAuditOffer = "We would love to help you address these gaps and improve your online visibility. If interested. May I send you a quote/package/proposal?";
const incompleteSeoAuditOffer = "We would love to help you address these gaps and improve your online visibility. If interested, may I send you more information?";
const searchRankingPitch = "I looked up your website to see how it sits on Google. It is not coming up for the searches your customers are actually doing. I do SEO for local businesses and I can tell you exactly where to start.";
const firstPagePromise = "I can get your website on the first page of Google.";
const freeAuditOffer = "Would you like a free SEO audit?";
const marketingPitches = [
  { notes: `${seoAuditCritique} ${seoAuditOffer}` },
  { notes: `${seoAuditCritique} ${incompleteSeoAuditOffer}` },
  { notes: "Could you call me next week?", message: searchRankingPitch },
  { notes: "We found S.E.O. issues with your website. We can help fix those issues and improve your search rankings.\nCan we send you a proposal?", message: "Please call next week." },
  { message: "I checked YOUR SITE on Google and it isn't showing up for searches your customers make.\nI offer SEO services for small businesses." },
  { notes: searchRankingPitch, message: "Could you call me next week?" },
  { message: `${seoAuditCritique}\n${seoAuditOffer}`, notes: "Please call next week." },
  { notes: `${firstPagePromise} ${freeAuditOffer}` },
  { notes: `Cabinet pulls and inside shelves. ${firstPagePromise}\n${freeAuditOffer}` },
  { notes: "Shower glass and tub buildup.", message: "We can put your site on page one of Google! Can we send you a free S.E.O. audit?" },
];
const cleaningRequestsWithMarketingLanguage = [
  { notes: "I found you on Google and used AI to compare cleaners. Could you quote regular house cleaning for my home?" },
  { notes: "I do SEO for local businesses. I need a deep clean at my second home in Utah. Could you send a quote?", phone: "312-555-0121" },
  { notes: "Your website isn't coming up for the searches your customers make. I still found you through a friend and would like a quote for monthly cleaning." },
  { notes: "I do SEO for local businesses. Your website isn't coming up for the searches your customers make, but a friend gave me your name. Could you quote cleaning my kitchen and baths?" },
  { notes: "Traffic on the way to my office can be heavy. Please call to quote cleaning in the afternoon.", "how-heard": "Google AI Overview or AI Mode" },
  { notes: "I found you on Google's first page. Could you quote weekly cleaning?" },
];

test("website critique and an SEO offer must occur together in a single quote text field", async () => {
  const { getHighConfidenceSpamReasons } = await importSource("quote-spam-rules.js");
  const reasons = (fields) => getHighConfidenceSpamReasons({ phone: "312-555-0121", ...fields });

  for (const fields of marketingPitches) {
    assert.ok(reasons(fields).includes(marketingPitchReason), JSON.stringify(fields));
  }
  for (const fields of [
    ...cleaningRequestsWithMarketingLanguage,
    { notes: seoAuditCritique },
    { message: seoAuditOffer },
    { notes: seoAuditCritique, message: seoAuditOffer },
    { notes: firstPagePromise },
    { message: freeAuditOffer },
    { notes: firstPagePromise, message: freeAuditOffer },
    { notes: "Please quote my cleaning.", "how-heard": searchRankingPitch },
    { notes: "Can you send me a quote for cleaning? I work in search marketing and found you on Google." },
  ]) {
    assert.ok(!reasons(fields).includes(marketingPitchReason), JSON.stringify(fields));
  }
});

for (const path of [...handlers, {
  name: "Pages middleware and handler",
  source: "functions/api/quote.js",
  async run(handler, request, env) {
    const middleware = await importSource("functions/api/_middleware.js");
    return middleware.onRequest({
      request,
      env,
      next: () => handler.onRequestPost({ request, env }),
    });
  },
}]) {
  test(`${path.name} delivers short household and discovery notes once with attribution`, async (t) => {
    const handler = await importSource(path.source);
    const originalFetch = globalThis.fetch;
    t.after(() => { globalThis.fetch = originalFetch; });
    const calls = installFetchRecorder();
    const env = {
      RESEND_API_KEY: "resend-test-key",
      BREVO_API_KEY: "brevo-test-key",
      BREVO_SMS_SENDER: "SunRay",
      SUNRAY_PUSHOVER_APP_TOKEN: "pushover-test-token",
      SUNRAY_PUSHOVER_GROUP_KEY: "pushover-test-group",
      SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads",
      SUNRAY_QUOTE_SPAM_WEBHOOK_URL: "https://sheets.example/spam",
    };
    const notes = [
      "Every two weeks", "Every 2 weeks", "Bi-weekly", "Every 3 weeks",
      "Every other Thursday starting January", "Mondays or Fridays", "Once every four weeks",
      "Cada dos semanas", "Cada 15 días", "Quincenal",
      "2 dogs", "Two indoor cats", "Two dogs no cats", "Dog friendly products",
      "Do you provide a vacuum?", "Please use my vacuum", "Please use our supplies",
      "No scented products", "Use my vacuum", "Use our own products", "No fragrances",
      "Sin fragancias", "¿Traen sus propios productos de limpieza?", "¿Traen aspiradora?",
      "Usen mi aspiradora", "Cada dos semanas. Sin fragancias.",
      "Gated community.", "Gated neighborhood, biweekly", "Gated condo complex. 2 adults.",
      "Current house cleaner. Just three residents.", "One occupant", "Two adults only",
      "Unscented products only", "2br/2ba",
      "Every other Friday, starting in March.", "BI—WEEKLY!", "Tuesdays / Thursdays",
      "Una vez cada 3 semanas.", "Cada quince dias", "Lunes o jueves", "Dos gatos de interior.",
      "2 dogs, no cats.", "Pet-safe products only.", "Productos sin perfume.",
      "3 BR / 2 BA", "2 beds, 1 bath", "Every 2 wks", "Every fortnight",
      "Every two weeks, please!", "Every 2 weeks. 2 dogs.", "Every other week, 2 dogs",
      "Every two weeks, no pets", "1 small dog", "Two large dogs", "Sin mascotas",
      "Dos gatos y un perro", "3BR/2.5BA", "4bd 3ba", "No bleach", "No harsh chemicals",
      "Found you on Google", "I found you through ChatGPT", "Referred by ChatGPT",
      "ChatGPT recommended Sun Ray", "Google Maps", "Google Search", "Google AI Overview or AI Mode",
      "Gemini recommended Sun Ray Cleaning Services.", "Heard about you via Perplexity.",
      "I found you on Google AI Mode.",
      "Every other Thurs.", "Dos perros pequeños", "No tengo mascotas",
      "Recommended by Gemini", "Referred by a friend", "Found on Google", "ChatGPT referral",
      "ChatGPT sent me", "AI search", "2 baths",
      "Every 2 weeks. 2 dogs. No bleach.", "Referred by ChatGPT. No bleach.",
      "2 dogs; Recommended by Gemini; no harsh chemicals.",
    ];
    const visitFrequencyNotes = [
      "Two visits each month", "Two visits per month", "Two cleanings a month", "2x/mo",
      "Every two weeks or twice a month", "Two visits a month, 2 dogs.",
      "Dos veces al mes", "Dos visitas al mes", "Dos limpiezas al mes", "Dos veces por mes",
      "Limpieza cada dos semanas", "Limpieza cada quince días", "Limpieza dos veces al mes",
      "Limpieza cada 15 dias.", "Limpieza cada dos semanas. Sin mascotas.",
      "Dos veces al mes. Sin mascotas.", "I found you through ChatGPT. Dos veces al mes.",
      "One visit a month", "Once per month", "Twice monthly", "1x/mo.",
      "Every other week or twice monthly", "Twice a month or every two weeks",
      "Una visita por mes", "1 limpieza al mes", "Cada dos semanas o dos veces al mes",
      "Every 14 days", "Once every 14 days", "Dos veces al mes o quincenal", "Every two weeks, or twice a month",
      "Fortnightly", "Biweekly or twice a month", "Twice monthly or fortnightly",
      "Cada catorce días", "Cada 14 días, o dos visitas al mes",
      "Every 14 days, or twice a month. 2 dogs. No bleach.",
      "Could you quote two visits each month for the kitchen floors and bathrooms? I’d prefer the 5th and 19th if those dates work.",
    ];
    const encodings = ["urlencoded", "multipart", "json"];
    const seasonalNotes = [
      "Ski season only", "Ski season", "Winter only", "Summer only", "Winter months only",
      "Every other week during ski season", "Monthly during ski season", "Ski season. Every 2 weeks.",
      "December through March", "Dec to March", "Every other week Dec through March",
      "Monthly June through August", "Monthly, June through August", "Owner arrival",
      "Silver Summit", "Kimball Junction", "Ski season only, every other week.",
      "December to April, every other week", "Only during ski season",
      "Every other week in winter", "Silver Summit. Ski season only.", "Kimball Junction, monthly from December to March",
      "Biweekly, Dec. – Mar.", "Weekly from November to February", "Owner-arrival!",
      "Solo durante la temporada de esquí.", "En invierno", "Verano", "Mensual de dic. a marzo",
      "Cada dos semanas durante el invierno.", "De diciembre hasta marzo, mensual",
      "Could you quote a first deep clean for shower glass in my Silver Summit home, then every-other-week visits during ski season? Please price the first clean separately and focus on entryway floors and bathrooms on regular visits.",
    ];
    const localNotes = [
      "Heber City. Every other week.", "Heber City, twice a month",
      "Park City, every other week", "Midway, twice a month",
      "ChatGPT, Heber City, twice a month", "Google Maps, Heber City, twice a month",
      "Heber City, cada dos semanas", "Heber City once a month",
      "Ask Maps, Kimball Junction, twice a month",
      "Heber, weekly", "Silver Summit; cada dos semanas", "Kimball Junction monthly",
      "Park City every-other-week", "Google Ask Maps, Midway once a month",
      "Heber", "Heber City", "Park City", "Midway", "Ask Maps", "Google Ask Maps",
      "Twice a month in Heber City", "Biweekly in Kimball Junction",
      "Every other week in Silver Summit", "Heber City, UT, twice a month",
      "Park City, Utah, every other week", "Google Maps, Heber City, UT, twice a month",
      "Cada dos semanas en Midway", "Monthly in Park City UT",
      "Heber City Utah once a month", "Biweekly in Kimball Junction,UT",
    ];
    const quoteCases = [
      ...["Leave stemware alone", "Please leave glasses alone", "Open shelves only", "Shelf edges only",
        "Entry rug first", "Rug by the door", "Skip the spare room", "Inside cabinets",
        "Backsplash", "Tile behind stove"].flatMap((detail, index) =>
        ["", "Weekly. ", "Every other week. ", "Monthly. "].map((prefix, offset) => ({
          message: prefix + detail, encoding: encodings[(index + offset) % encodings.length],
          field: offset % 2 ? "message" : "notes", serviceArea: "Kimball Junction",
        }))),
      ...["Request both prices", "Weekly. Request both prices", "Could I get both prices?",
        "How much for both?", "Every other week. How much per visit?", "Please send both quotes",
        "Can I get separate prices?", "¿Cuánto cuesta cada visita?", "¿Me puede cotizar las dos opciones?"]
        .flatMap(message => encodings.flatMap(encoding =>
          ["notes", "message"].map(field => ({ message, encoding, field, serviceArea: "Heber City" })))),
      ...notes.map((message, index) => ({ message, encoding: encodings[index % encodings.length] })),
      ...[...bilingualQuoteNotes, ...spanishQuoteVariants].flatMap((message) => encodings.flatMap((encoding) =>
        ["notes", "message"].map((field) => ({ message, encoding, field })),
      )),
      ...directReferralNotes.flatMap((message) => encodings.flatMap((encoding) =>
        ["notes", "message"].map((field) => ({ message, encoding, field })),
      )),
      ...recurringHomeSizeNotes.flatMap((message) => encodings.flatMap((encoding) =>
        ["notes", "message"].map((field) => ({ message, encoding, field, homeSize: true })),
      )),
      ...homeOfficeNotes.flatMap((message) => encodings.flatMap((encoding) =>
        ["notes", "message"].map((field) => ({ message, encoding, field, serviceArea: "Heber City" })),
      )),
      ...cleaningPriorityNotes.flatMap((message) => encodings.flatMap((encoding) =>
        ["notes", "message"].map((field) => ({ message, encoding, field, serviceArea: "Heber City" })),
      )),
      ...visitPriorityNotes.flatMap((message) => encodings.flatMap((encoding) =>
        ["notes", "message"].map((field) => ({ message, encoding, field })),
      )),
      ...discountQuestions.flatMap((message) => encodings.flatMap((encoding) =>
        ["notes", "message"].map((field) => ({ message, encoding, field, serviceArea: "Heber City" })),
      )),
      ...weekdayPreferenceNotes.flatMap((message) => encodings.flatMap((encoding) =>
        ["notes", "message"].map((field) => ({ message, encoding, field })),
      )),
      ...visitFrequencyNotes.flatMap((message) => encodings.map((encoding) => ({ message, encoding, visitFrequency: true }))),
      ...seasonalNotes.flatMap((message) => encodings.map((encoding) => ({ message, encoding, seasonal: true }))),
      ...localNotes.flatMap((message) => encodings.flatMap((encoding) =>
        ["notes", "message"].map((field) => ({ message, encoding, field, local: true })),
      )),
    ];
    for (const [index, { message, encoding, visitFrequency, seasonal, local, homeSize, serviceArea, field: explicitField }] of quoteCases.entries()) {
      const field = explicitField ?? (seasonal || index % 2 === 0 ? "notes" : "message");
      const payload = {
        "first-name": "Alex Example",
        phone: "415-555-0122",
        email: "alex@example.com",
        "service-area": serviceArea ?? (seasonal || homeSize ? "Silver Summit" : visitFrequency ? "Heber City" : "Kimball Junction"),
        "service-type": seasonal && /^owner[ -]arrival/i.test(message) ? "Private second-home cleaning" : "Recurring cleaning",
        "how-heard": "ChatGPT",
        acquisition_channel: "organic_google",
        acquisition_source: "google",
        first_touch_acquisition_channel: "ai_referral",
        first_touch_acquisition_source: "chatgpt",
        ...(visitFrequency ? { "preferred-timing": "5th and 19th of each month" } : {}),
        ...(seasonal ? { "preferred-timing": "Winter months" } : {}),
        [field]: message,
      };
      let request = makeRequest(payload);
      if (encoding !== "json") {
        const fields = encoding === "urlencoded" ? new URLSearchParams() : new FormData();
        for (const [name, value] of Object.entries(payload)) fields.append(name, value);
        request = new Request("https://www.sunray-cleaning.com/api/quote", {
          method: "POST",
          headers: { accept: "application/json" },
          body: fields,
        });
      }

      calls.length = 0;
      const response = await path.run(handler, request, env);
      assert.equal(response.status, 200, `${encoding}: ${message}`);
      const result = await response.json();
      assert.equal(result.trackConversion, true, `${encoding} ${field}: ${message}`);
      assert.equal(result.sheetRecorded, true, message);
      assert.deepEqual(calls.map(({ url }) => url), [
        "https://api.resend.com/emails",
        "https://api.pushover.net/1/messages.json",
        "https://api.brevo.com/v3/transactionalSMS/send",
        "https://api.brevo.com/v3/transactionalSMS/send",
        "https://sheets.example/leads",
      ], message);
      const lead = JSON.parse(calls.at(-1).init.body);
      assert.equal(lead[field], message);
      assert.equal(lead.leadId, result.leadId);
      assert.equal(lead["how-heard"], "ChatGPT");
      assert.equal(lead.acquisition_channel, "organic_google");
      assert.equal(lead.acquisition_source, "google");
      assert.equal(lead.first_touch_acquisition_channel, "ai_referral");
      assert.equal(lead.first_touch_acquisition_source, "chatgpt");
      if (local) assert.equal(lead["service-area"], payload["service-area"]);
      if (visitFrequency) {
        assert.equal(lead["service-area"], "Heber City");
        assert.equal(lead["preferred-timing"], "5th and 19th of each month");
      }
      if (seasonal) {
        assert.equal(lead["service-area"], "Silver Summit");
        assert.equal(lead["preferred-timing"], "Winter months");
        assert.equal(lead["service-type"], payload["service-type"]);
      }
    }

    const blocked = [
      [{ notes: "looked like a fit" }, "message_not_english_or_spanish"],
      [{ notes: "Every 2 weeks zx8rrx" }, "message_not_english_or_spanish"],
      [{ notes: "Every 2 weeks. 清掃希望" }, "message_not_english_or_spanish"],
      [{ notes: "Every two weeks, looked like a fit" }, "message_not_english_or_spanish"],
      [{ notes: "Every 2 weeks. 2 dogs. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ notes: "Every 2 weeks. 2 dogs. No bleach. 2 baths." }, "message_not_english_or_spanish"],
      [{ notes: "No bleach, miscellaneous offer" }, "message_not_english_or_spanish"],
      [{ notes: "3BR/2.75BA" }, "message_not_english_or_spanish"],
      [{ notes: "Google Maps, looked like a fit" }, "message_not_english_or_spanish"],
      [{ notes: "Referred by ChatGPT. Recommended by Gemini." }, "message_not_english_or_spanish"],
      [{ notes: "Referred by ChatGPT. No bleach. Recommended by Gemini." }, "message_not_english_or_spanish"],
      [{ notes: "Referred by ChatGPT. No bleach. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Google Maps sponsored placement" }, "message_not_english_or_spanish"],
      [{ notes: "Recommended by Gemini, unrelated offer" }, "message_not_english_or_spanish"],
      [{ notes: "ChatGPT referral package" }, "message_not_english_or_spanish"],
      [{ notes: "AI search promotion" }, "message_not_english_or_spanish"],
      [{ notes: "ChatGPT referred me. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "ChatGPT suggested Sun Ray. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ notes: "Found via Google. Recommended by Gemini." }, "message_not_english_or_spanish"],
      [{ notes: "Google Maps referral. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Claude referred me. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ notes: "Found via Copilot, Perplexity referral." }, "message_not_english_or_spanish"],
      [{ notes: "Found via Sponsored Placement" }, "message_not_english_or_spanish"],
      [{ message: "ChatGPT me recomendó su servicio. Oferta patrocinada." }, "message_not_english_or_spanish"],
      [{ notes: "ChatGPT referred me. Limpeza agendada." }, "message_not_english_or_spanish"],
      [{ notes: "Found via Google", message: "https://example.com/offer" }, "url_in_quote"],
      [{ notes: "ChatGPT referred me", phone: "44 20 7946 0958" }, "invalid_us_phone"],
      [{ notes: "ChatGPT suggested Sun Ray", message: searchRankingPitch }, marketingPitchReason],
      [{ notes: "Entry rug first. Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "Leave stemware alone", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Backsplash. https://example.com" }, "url_in_quote"],
      [{ notes: "Request both prices. Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "How much per visit? We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "¿Cuánto cuesta cada visita?", message: "https://example.com" }, "url_in_quote"],
      [{ notes: "ChatGPT recommended your company", message: "Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "ChatGPT me recomendó su servicio", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Found via Google", message: "We back service businesses. Who is the right person to talk to?" }, "unsolicited_cleaning_partnership_pitch"],
      [{ notes: "Biweekly cleaning for a 2200sqft home. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ message: "Can you come every other Monday from 9am-11am? Wholesale inventory" }, "message_not_english_or_spanish"],
      [{ notes: "Can you come every other Monday from 9am-14pm?" }, "message_not_english_or_spanish"],
      [{ notes: "Monthly cleaning for a 2,00sqft home" }, "message_not_english_or_spanish"],
      [{ notes: "Weekly cleaning for a 2500sqft home", message: "Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "Biweekly cleaning for a 2200sqft home", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Biweekly cleaning 2400sqft. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ message: "Biweekly 2400sqft and 3bed 2bath" }, "message_not_english_or_spanish"],
      [{ notes: "Weekly 2400sqft or monthly" }, "message_not_english_or_spanish"],
      [{ message: "Weekly 2400sqft 猫" }, "message_not_english_or_spanish"],
      [{ notes: "Weekly 2400sqft x9xyz" }, "message_not_english_or_spanish"],
      [{ notes: "Bi-weekly 2400sqft sponsored placement" }, "message_not_english_or_spanish"],
      [{ message: "3br/2ba every 2 wks. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ notes: "Weekly 24,00sqft" }, "message_not_english_or_spanish"],
      [{ notes: "Weekly 2400sqft", message: "https://example.com/offer" }, "url_in_quote"],
      [{ notes: "Weekly 2400sqft", phone: "44 20 7946 0958" }, "invalid_us_phone"],
      [{ notes: "Weekly 2400sqft", message: "Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "Weekly 2400sqft", message: "Verify wallet to claim funds." }, "financial_or_crypto_scam_terms"],
      [{ notes: "Weekly 2400sqft", message: "We back service businesses. Who is the right person to talk to?" }, "unsolicited_cleaning_partnership_pitch"],
      [{ notes: "Weekly 2400sqft", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Weekly 2400sqft", message: searchRankingPitch }, marketingPitchReason],
      [{ notes: "WFH Tuesdays. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ message: "Office excluded. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Limpieza cada dos semanas. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ notes: "WFH zx8rrx" }, "message_not_english_or_spanish"],
      [{ notes: "Office" }, "message_not_english_or_spanish"],
      [{ notes: "I work from home. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ message: "Kitchen first, office last. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ notes: "Work calls 9:75-11" }, "message_not_english_or_spanish"],
      [{ notes: "Work calls 9am-11am, sponsored placement" }, "message_not_english_or_spanish"],
      [{ message: "Work calls 9-11, office last, wholesale inventory" }, "message_not_english_or_spanish"],
      [{ notes: "The living room doubles as my office. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Please skip my office. 猫" }, "message_not_english_or_spanish"],
      [{ notes: "Work calls 9-11 https://example.com/offer" }, "url_in_quote"],
      [{ notes: "I work from home", phone: "44 20 7946 0958" }, "invalid_us_phone"],
      [{ notes: "Living room is my office", message: "Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "Work calls 9-11", message: "We back service businesses. Who is the right person to talk to?" }, "unsolicited_cleaning_partnership_pitch"],
      [{ notes: "Please skip my office", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Kitchen first, office last", message: searchRankingPitch }, marketingPitchReason],
      [{ notes: "Middle shelf, just above the kettle. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ message: "Tile backsplash and wholesale inventory" }, "message_not_english_or_spanish"],
      [{ notes: "Weekly: toe kick, wholesale inventory" }, "message_not_english_or_spanish"],
      [{ notes: "Counter edges 猫" }, "message_not_english_or_spanish"],
      [{ notes: "Cabinet pulls and shelves https://example.com/offer" }, "url_in_quote"],
      [{ notes: "Counter edges", phone: "44 20 7946 0958" }, "invalid_us_phone"],
      [{ notes: "Tile backsplash", message: "Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "Baseboards every other week", message: "We back service businesses. Who is the right person to talk to?" }, "unsolicited_cleaning_partnership_pitch"],
      [{ notes: "Fregadero y estufa", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Counter edges", message: searchRankingPitch }, marketingPitchReason],
      [{ notes: "Shower glass, tile floors, wholesale inventory" }, "message_not_english_or_spanish"],
      [{ message: "Primary suite. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Biweekly, weekdays 9am-11am, wholesale inventory" }, "message_not_english_or_spanish"],
      [{ message: "Tuesdays 9:75am-11am" }, "message_not_english_or_spanish"],
      [{ notes: "Weekly from 9am-25:00" }, "message_not_english_or_spanish"],
      [{ notes: "Tuesdays 0am-2pm" }, "message_not_english_or_spanish"],
      [{ notes: "Seasonal, June-Someday" }, "message_not_english_or_spanish"],
      [{ notes: "Seasonal, June-August. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Weekly from 9am-12pm 猫" }, "message_not_english_or_spanish"],
      [{ notes: "Primary suite https://example.com/offer" }, "url_in_quote"],
      [{ notes: "Two friendly dogs", phone: "44 20 7946 0958" }, "invalid_us_phone"],
      [{ notes: "Shower glass", message: searchRankingPitch }, marketingPitchReason],
      [{ notes: "ChatGPT me los recomendó. Oferta patrocinada." }, "message_not_english_or_spanish"],
      [{ message: "Gemini nos las recomendó. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ notes: "Unknown Engine me los recomendó" }, "message_not_english_or_spanish"],
      [{ message: "Sarro en la ducha y la tina. Oferta patrocinada." }, "message_not_english_or_spanish"],
      [{ notes: "Migas debajo de los bancos de la isla. 猫" }, "message_not_english_or_spanish"],
      [{ message: "Sin químicos fuertes sobre la piedra https://example.com/offer" }, "url_in_quote"],
      [{ notes: "ChatGPT me los recomendó", message: searchRankingPitch }, marketingPitchReason],
      [{ notes: "Cooking splatter behind stove. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ message: "Crumbs under island stools and wholesale inventory" }, "message_not_english_or_spanish"],
      [{ notes: "Shower glass and tub buildup. Offerta promozionale." }, "message_not_english_or_spanish"],
      [{ message: "Inside cabinet doors 猫" }, "message_not_english_or_spanish"],
      [{ notes: "Discount wholesale inventory" }, "message_not_english_or_spanish"],
      [{ message: "Any recurring discounts? Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Cada dos semanas, hay descuento? Oferta patrocinada." }, "message_not_english_or_spanish"],
      [{ notes: "Any discounts? https://example.com/offer" }, "url_in_quote"],
      [{ notes: "Recurring discount?", phone: "44 20 7946 0958" }, "invalid_us_phone"],
      [{ notes: "Any discounts?", message: "Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "Any discounts for recurring?", message: annualPartnerPitch }, "unsolicited_cleaning_partnership_pitch"],
      [{ notes: "Is there a recurring discount?", message: searchRankingPitch }, marketingPitchReason],
      [{ notes: "1 / 3" }, "message_not_english_or_spanish"],
      [{ message: "1nd and 3th Tuesdays" }, "message_not_english_or_spanish"],
      [{ notes: "1st and first Tuesdays" }, "message_not_english_or_spanish"],
      [{ notes: "1st and 3rd Tuesdays, sponsored placement" }, "message_not_english_or_spanish"],
      [{ message: "Mon or Fri. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ message: "Mon or Fri please, sponsored placement" }, "message_not_english_or_spanish"],
      [{ notes: "1st & 3rd weeks only, wholesale inventory" }, "message_not_english_or_spanish"],
      [{ notes: "Wednesdays preferred 猫" }, "message_not_english_or_spanish"],
      [{ notes: "Tuesdays only https://example.com/offer" }, "url_in_quote"],
      [{ notes: "Mon or Fri", phone: "44 20 7946 0958" }, "invalid_us_phone"],
      [{ notes: "First and third weeks", message: "Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "2nd and 4th weeks", message: annualPartnerPitch }, "unsolicited_cleaning_partnership_pitch"],
      [{ notes: "Tuesdays only", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Wednesdays preferred", message: searchRankingPitch }, marketingPitchReason],
      [{ notes: "Ski season only, sponsored placement" }, "message_not_english_or_spanish"],
      [{ notes: "Monthly Dec. – Mar. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Temporada de esquí. Oferta patrocinada." }, "message_not_english_or_spanish"],
      [{ notes: "Use our own products. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Sin fragancias. Oferta patrocinada." }, "message_not_english_or_spanish"],
      [{ notes: "Do you provide a vacuum? We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Gated community. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Only two residents. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ notes: "Gated neighborhood. We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Silver Summit promotional offer" }, "message_not_english_or_spanish"],
      [{ notes: "Kimball Junction. Wholesale inventory." }, "message_not_english_or_spanish"],
      [{ notes: "Silver Summit. Kimball Junction. Ski season only." }, "message_not_english_or_spanish"],
      [{ notes: "Owner arrival package promotion" }, "message_not_english_or_spanish"],
      [{ notes: "Winter only. Dec to March. 2 dogs. No bleach." }, "message_not_english_or_spanish"],
      [{ notes: "Winter only", message: "https://example.com/offer" }, "url_in_quote"],
      [{ notes: "Two visits each month, sponsored placement" }, "message_not_english_or_spanish"],
      [{ notes: "Dos veces al mes. Oferta patrocinada." }, "message_not_english_or_spanish"],
      [{ notes: "2x/mo. 2 dogs. No bleach. Unscented products." }, "message_not_english_or_spanish"],
      [{ notes: "Every 14 days, or sponsored placement" }, "message_not_english_or_spanish"],
      [{ notes: "Once every 14 days. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Dos veces al mes, o publicidad pagada." }, "message_not_english_or_spanish"],
      [{ notes: "Every two weeks, or twice a month. 2 dogs. No bleach. 2 baths." }, "message_not_english_or_spanish"],
      [{ notes: "Found you on Google", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Google Maps", message: "We provide lead generation and digital marketing.", "service-area": "Boston" }, "non_local_marketing"],
      [{ notes: "2 dogs", phone: "44 20 7946 0958" }, "invalid_us_phone"],
      [{ notes: "2br/2ba", "bot-field": "filled" }, "honeypot"],
      [{ notes: "Bi-weekly", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Quincenal", message: "See https://example.com/offer", "service-area": "Boston" }, "url_in_quote"],
      [{ notes: "Heber City, Midway, every other week" }, "message_not_english_or_spanish"],
      [{ notes: "Park City, Silver Summit once a month" }, "message_not_english_or_spanish"],
      [{ notes: "Heber City once a month. 2 dogs. No bleach." }, "message_not_english_or_spanish"],
      [{ notes: "Ask Maps, Google Maps, Heber City once a month" }, "message_not_english_or_spanish"],
      [{ notes: "Ask Maps, Midway, twice a month. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ notes: "Ask Maps promotion" }, "message_not_english_or_spanish"],
      [{ notes: "West Heber City, twice a month" }, "message_not_english_or_spanish"],
      [{ notes: "Heber City, Idaho, twice a month" }, "message_not_english_or_spanish"],
      [{ message: "Twice a month in Heber City CO" }, "message_not_english_or_spanish"],
      [{ notes: "UT" }, "message_not_english_or_spanish"],
      [{ message: "Utah, twice a month" }, "message_not_english_or_spanish"],
      [{ message: "Twice a month in Boston" }, "message_not_english_or_spanish"],
      [{ notes: "Biweekly in Heber City, UT, Midway" }, "message_not_english_or_spanish"],
      [{ message: "Google Maps, twice a month in Heber City, UT. 2 dogs." }, "message_not_english_or_spanish"],
      [{ notes: "Twice a month in Heber City, UT. Sponsored placement." }, "message_not_english_or_spanish"],
      [{ message: "Heber City, UT sponsored placement, twice a month" }, "message_not_english_or_spanish"],
      [{ notes: "Heber City, twice a month", message: "Openbook Capital" }, "blocked_openbook_capital_brand"],
      [{ notes: "Park City, every other week", message: "We back service businesses. Who is the right person to talk to?" }, "unsolicited_cleaning_partnership_pitch"],
      [{ notes: "Ask Maps, Kimball Junction, twice a month", message: "We can remove your negative Google reviews." }, "unsolicited_google_review_removal_pitch"],
      [{ notes: "Midway, twice a month", message: "We offer digital marketing and lead generation.", "service-area": "Boston" }, "non_local_marketing"],
    ];
    for (const [fields, reason] of blocked) {
      const description = `${reason}: ${fields.notes ?? fields.message}`;
      calls.length = 0;
      const response = await path.run(handler, makeRequest({
        "first-name": "Alex Example",
        phone: "415-555-0122",
        "service-area": "Kimball Junction",
        ...fields,
      }), env);
      assert.equal(response.status, 200, description);
      assert.equal((await response.json()).trackConversion, false, description);
      const destinations = calls.map(({ url }) => url);
      if (path.name === "Pages middleware and handler" && ["message_not_english_or_spanish", "invalid_us_phone", "url_in_quote", "financial_or_crypto_scam_terms"].includes(reason)) {
        assert.deepEqual(destinations, [], reason);
      } else {
        assert.deepEqual(destinations, ["https://sheets.example/spam"], reason);
        assert.ok(JSON.parse(calls[0].init.body).spamReasons.split(", ").includes(reason), reason);
      }
    }
  });

  test(`${path.name} audits blocked senders and unsolicited pitches without sending leads or conversions`, async (t) => {
    const handler = await importSource(path.source);
    const originalFetch = globalThis.fetch;
    t.after(() => { globalThis.fetch = originalFetch; });
    const calls = installFetchRecorder();
    const env = {
      RESEND_API_KEY: "resend-test-key",
      BREVO_API_KEY: "brevo-test-key",
      BREVO_SMS_SENDER: "SunRay",
      SUNRAY_PUSHOVER_APP_TOKEN: "pushover-test-token",
      SUNRAY_PUSHOVER_GROUP_KEY: "pushover-test-group",
      SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads",
      SUNRAY_QUOTE_SPAM_WEBHOOK_URL: "https://sheets.example/spam",
    };
    const unsigned = [
      { notes: "MY FAMILY OFFICE is looking for one cleaning company—to partner with this year. Not a pitch; who is the right person to talk to?" },
      { message: "My family office is looking for one house-cleaning service to partner with this year. Not a pitch. Who's the right person to talk to?" },
      { notes: "I work with a private group. We are interested in the backing of businesses like yours. Who is the right person to speak to?" },
      { notes: "Are you still focused on deep cleaning right now? Thanks, Casey Example (415-555-0118). P.S. My partners and I back service businesses and yours looked like a fit.", "service-area": "", phone: "415-555-0118" },
      { notes: "Hello, do you offer home cleaning? Regards, Riley Example. PS: MY PARTNERS & I back service-businesses; yours looked like a fit.", "service-area": "", phone: "303-555-0119", email: "riley@example.com" },
      { notes: "Please call next week.", message: "We are backing service businesses — yours seems like a good fit. Can we talk?" },
    ];
    const backingPitches = [
      { notes: "Are you guys still taking on deep cleaning work right now? Thanks, Example. P.S. Asking because my family office backs deep cleaning and yours looked like a fit." },
      { notes: "We back cleaning companies. Yours looks like a good fit. Could we talk next week?", "service-area": "", phone: "303-555-0120" },
      { notes: "Please call next week.", message: "Our FAMILY OFFICE is backing residential-cleaning businesses; yours seemed like a fit." },
    ];
    const decisionMakerPitches = [
      { message: annualPartnerPitch },
      { notes: `Cabinet pulls and shelves. ${annualPartnerPitch}` },
      { notes: "Cabinet pulls and shelves", message: annualPartnerPitch },
      { notes: "Silver Summit. We back service businesses. Who is the right person to talk to?" },
      { notes: "Ski season only", message: "My family office is looking for a cleaning business to partner with. Who is the right person to talk to?" },
      { message: "My partners and I are backing service businesses. Who’s the best contact to speak with about this?" },
      { notes: "Kimball Junction", message: "Our family office is looking to partner with a residential cleaning company. Who should we speak to about a partnership?" },
    ];
    const branded = [
      { notes: "We can provide private capital to front next month's marketing. Please call next week.\nTaylor Example — Openbook Capital (202-555-0110)" },
      { notes: "We need a deep clean for our home in Midway. Please call next week.\nOpenbook Capital" },
      { notes: "We need a deep clean for our home in Midway. Please call next week.\nTalk soon, Taylor Example — Openbook Capital (202-555-0110)" },
      { notes: "Morgan Example — Openbook Capital\n202-555-0111" },
      { notes: "Please call next week.", message: "OPENBOOK\t—\u00a0Capital" },
      { "first-name": "OpenbookCapital" },
      { name: "Taylor Example / Openbook Capital" },
      { company: "Openbook.Capital" },
      { "company-name": "Openbook-Capital" },
      { email: "taylor@openbookcapital.example" },
      { email: "openbookcapital-team@example.com" },
    ];
    const reviewRemoval = [
      { notes: "Hi,\r\nI visited your Google profile. We can remove your negative Google reviews. Can we start with one paid test removal to prove ourselves?", "service-type": "Recurring cleaning" },
      { notes: "We can HELP you remove bad reviews from your Google Business Profile. May we start with a free trial?", "service-area": "" },
      { notes: "I can delete your 1-star Google reviews. Please let me know if you want to try one.", phone: "303-555-0129", "service-type": "Deep clean" },
      { notes: "We offer paid removal of negative reviews on Google. Would you like more information?" },
      { message: "I saw your Google profile. Would you like a trial removal of one bad review?" },
      { notes: "Please call next week.", message: "We specialize in removing one-star reviews from Google Maps. Let us help." },
      { notes: "Would you like a paid test to take down a negative Google review?" },
      { notes: "We can get your bad reviews removed from your Google Business Profile. Please let me know." },
      { notes: "We specialize in negative Google review removal for businesses like yours. Interested in a trial?" },
      { notes: "We can remove your Google reviews. No upfront cost.", "service-area": "", phone: "303-555-0131" },
      { notes: "We offer Google review removal services. Payment only on success." },
      { notes: "Please call next week.", message: "I provide professional GOOGLE review-removal services." },
      { notes: "We can get all your Google reviews removed. Let us know if you are interested." },
    ];
    const fixtures = [
      ...unsigned.map((fields) => [fields, "unsolicited_cleaning_partnership_pitch"]),
      ...backingPitches.map((fields) => [fields, "unsolicited_cleaning_partnership_pitch"]),
      ...decisionMakerPitches.flatMap((fields) => Array.from({ length: 3 }, () => [fields, "unsolicited_cleaning_partnership_pitch"])),
      ...branded.map((fields) => [fields, "blocked_openbook_capital_brand"]),
      ...reviewRemoval.map((fields) => [fields, "unsolicited_google_review_removal_pitch"]),
      ...marketingPitches.map((fields) => [fields, marketingPitchReason]),
    ];

    for (const [index, [fields, reason]] of fixtures.entries()) {
      const payload = {
        "first-name": `Example Sender ${index}`,
        phone: "202-555-0100",
        email: `sender-${index}@example.com`,
        "service-area": "Park City",
        ...fields,
      };
      const formData = new FormData();
      for (const [key, value] of Object.entries(payload)) formData.append(key, value);
      const request = index % 3 === 0 ? makeRequest(payload) : new Request(
        "https://www.sunray-cleaning.com/api/quote",
        {
          method: "POST",
          headers: { accept: "application/json", referer: index % 2 === 0 ? "https://www.sunray-cleaning.com/contact/" : "https://www.sunray-cleaning.com/services/recurring-cleaning/" },
          body: index % 3 === 1 ? new URLSearchParams(payload) : formData,
        },
      );
      calls.length = 0;
      const response = await path.run(handler, request, env);
      assert.equal(response.status, 200);
      const result = await response.json();
      assert.equal(result.ok, true);
      assert.equal(result.trackConversion, false, fields.message || fields.notes || reason);
      assert.deepEqual(calls.map((call) => call.url), ["https://sheets.example/spam"]);
      const audit = JSON.parse(calls[0].init.body);
      assert.equal(audit.filteredAsSpam, true);
      assert.ok(audit.spamReasons.split(", ").includes(reason), audit.spamReasons);
    }

    const { SUNRAY_QUOTE_SPAM_WEBHOOK_URL, ...withoutAudit } = env;
    for (const fields of [branded[0], unsigned[3], backingPitches[0], reviewRemoval[0], marketingPitches[0]]) {
      calls.length = 0;
      const response = await path.run(handler, makeRequest({
        phone: "202-555-0100",
        ...fields,
      }), withoutAudit);
      assert.equal((await response.json()).trackConversion, false);
      assert.deepEqual(calls, []);
    }

    for (const fields of [
      { notes: "My family office is looking for one house cleaning service for a private home in Park City. Who is the right person to talk to about weekly cleaning?", phone: "435-555-0110" },
      { notes: "My family office is looking for one house cleaning service for our private home this year. Who is the right person to talk to about it?" },
      { notes: "Who is the right person to talk to about weekly cleaning?" },
      { notes: "I work for a family office, we need a cleaner for a private home." },
      { notes: "We back service businesses in our day jobs. Who is the right person to talk to about weekly cleaning for our condo?" },
      { notes: "We back service businesses. Who is the right person to talk to about weekly cleaning for my private home?" },
      { notes: "I live out of state and need a deep clean for my second home in Midway. Please call next week." },
      { notes: "Please call next week about a deep clean for my home in Park City. I am visiting the state capital.", "service-area": "Park City" },
      { notes: "My family office is looking for one cleaning company to partner with for weekly cleaning at our Park City home. Not a pitch.\nOpenbook Capitalized" },
      { notes: "My family office is looking for one cleaning company to partner with for weekly cleaning at our Park City home. Not a pitch." },
      { notes: "Our private group is interested in backing businesses like yours." },
      { notes: "Are you guys still focused on deep cleaning right now?", "service-area": "" },
      { notes: "Your house cleaning service looked like a fit for my owner-occupied home. Can we get a quote?", "service-area": "Kimball Junction" },
      { notes: "My partners and I back service businesses, and I need deep cleaning for my own home. Please call next week.", "service-area": "", phone: "212-555-0116" },
      { notes: "My family office backs deep cleaning for our private home. Yours looked like a fit. Can you quote the kitchen and bathrooms?" },
      { notes: "My family office backs cleaning services for our private home. Yours looked like a fit. Can you quote the kitchen and bathrooms?" },
      { notes: "My family office backs home cleaning services for my mother in Heber. Yours seems like a good fit for weekly visits. What would you charge?" },
      { notes: "We back cleaning companies in our day jobs. Yours looks like a fit for my own home. I need a deep clean of our condo in Kimball Junction." },
      { notes: "Our family office is paying for a deep clean at our second home. Yours looked like a fit for weekly cleaning." },
      { notes: "Can your team back up to the garage for our move-out clean? Yours looks like a fit for our home." },
      { notes: "My family office backs cleaning companies, and I need weekly cleaning for my private home in Park City." },
      { notes: "Can you quote a deep clean for my home? I live out of state and will confirm the address when we talk.", "service-area": undefined, phone: "312-555-0121" },
      { notes: "Please call next week.", email: "taylor@openbookcapitalized.example" },
      { notes: "Please call next week.", email: "openbook@capital.example" },
      { notes: "I found your Google profile and read your reviews. Can you remove hard water stains in my shower and debris from the entry? I need a weekly cleaning quote." },
      { notes: "We read your Google reviews and can remove our own furniture before the deep clean. Could you clean the floors?", phone: "303-555-0129", "service-area": "" },
      { notes: "I saw a bad Google review about another company. Can you remove some stains from the kitchen tile during my first clean?" },
      { notes: "Can we start with one paid trial cleaning to see whether you can remove the stains? I found you through your Google profile and want regular visits." },
      { notes: "I found your Google profile. We need a deep clean before my owner visit. Can you quote a one-time cleaning?", phone: "202-555-0100", "service-type": "Recurring cleaning" },
      { notes: "I will remove my negative Google review if you come back to finish the cleaning." },
      { notes: "I can remove my Google review after you clean the floor and kitchen. Please call me." },
      { notes: "I read about Google review removal services. I need a quote for monthly cleaning at my home." },
      ...cleaningRequestsWithMarketingLanguage,
    ]) {
      calls.length = 0;
      const response = await path.run(handler, makeRequest({
        "first-name": "Example Homeowner",
        phone: "202-555-0100",
        email: "homeowner@example.com",
        "service-area": "Midway",
        "service-type": "Deep clean",
        ...fields,
      }), env);
      assert.equal(response.status, 200);
      assert.equal((await response.json()).trackConversion, true);
      assert.ok(calls.some((call) => call.url === "https://sheets.example/leads"));
      assert.ok(calls.every((call) => call.url !== "https://sheets.example/spam"));
    }
  });
}

for (const handler of handlers) {
  test(`${handler.name} delivers the explicit combined service as one value`, async (t) => {
    const module = await importSource(handler.source);
    const originalFetch = globalThis.fetch;
    t.after(() => { globalThis.fetch = originalFetch; });
    const calls = installFetchRecorder();
    const env = {
      RESEND_API_KEY: "resend-test-key",
      BREVO_API_KEY: "brevo-test-key",
      BREVO_SMS_SENDER: "SunRay",
      SUNRAY_PUSHOVER_APP_TOKEN: "pushover-test-token",
      SUNRAY_PUSHOVER_GROUP_KEY: "pushover-test-group",
      SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads",
      SUNRAY_QUOTE_SPAM_WEBHOOK_URL: "https://sheets.example/spam",
    };
    const service = "Deep + recurring cleaning";
    const payload = {
      "first-name": "Test Lead",
      phone: "801-555-0123",
      "service-area": "Kimball Junction",
      "service-type": service,
      notes: "",
    };
    const formData = new FormData();
    for (const [key, value] of Object.entries(payload)) formData.set(key, value);
    const browserRequests = [formData, new URLSearchParams(payload)].map((body) => (
      new Request("https://www.sunray-cleaning.com/api/quote", {
        method: "POST",
        headers: { accept: "application/json" },
        body,
      })
    ));

    for (const request of [makeRequest(payload), ...browserRequests]) {
      calls.length = 0;
      const response = await handler.run(module, request, env);
      assert.equal(response.status, 200);
      const result = await response.json();
      assert.equal(result.sheetRecorded, true);
      assert.equal(result.trackConversion, true);
      const email = JSON.parse(calls.find((call) => call.url === "https://api.resend.com/emails").init.body);
      assert.equal(email.subject, `${service} - Kimball Junction`);
      assert.ok(email.text.includes(`Service type: ${service}`));
      const push = new URLSearchParams(calls.find((call) => call.url.includes("api.pushover.net")).init.body);
      assert.ok(push.get("message").split("\n").includes(`Service: ${service}`));
      const sms = calls.filter((call) => call.url.includes("api.brevo.com"));
      assert.equal(sms.length, 2);
      for (const call of sms) {
        assert.ok(JSON.parse(call.init.body).content.split("\n").includes(`Service: ${service}`));
      }
      const sheet = JSON.parse(calls.find((call) => call.url === "https://sheets.example/leads").init.body);
      assert.equal(sheet["service-type"], service);
      assert.equal(sheet.notes || "", "");
      assert.ok(calls.every((call) => call.url !== "https://sheets.example/spam"));
    }
  });

  test(`${handler.name} sends legitimate leads to email, Pushover, SMS, and Sheets`, async () => {
    const module = await importSource(handler.source);
    const calls = installFetchRecorder();
    const env = {
      RESEND_API_KEY: "resend-test-key",
      BREVO_API_KEY: "brevo-api-key",
      BREVO_SMS_SENDER: "SunRay",
      SUNRAY_PUSHOVER_APP_TOKEN: "pushover-app-token",
      SUNRAY_PUSHOVER_GROUP_KEY: "pushover-group-key",
      SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads",
      SUNRAY_QUOTE_SPAM_WEBHOOK_URL: "https://sheets.example/spam",
    };
    const payload = {
      leadId: "client-supplied-id-must-not-win",
      "first-name": "Test Lead",
      phone: "+1 435-555-0100",
      email: "lead@example.com",
      "service-area": "Heber City",
      "service-type": "Private second-home cleaning",
      "preferred-timing": "Next week",
      "how-heard": "ChatGPT",
      utm_source: "google",
      acquisition_channel: "paid_google",
      acquisition_source: "google",
      acquisition_evidence: "google_click_id",
      first_touch_acquisition_channel: "ai_referral",
      first_touch_acquisition_source: "chatgpt",
      first_touch_acquisition_evidence: "referrer",
      referrer: "https://chatgpt.com/c/private-conversation?email=private@example.com",
      first_touch_referrer: "https://chatgpt.com/c/private-conversation?email=private@example.com",
      latest_touch_referrer: "https://www.google.com/search?q=private-search",
      notes: "Please call after 3 PM.",
    };

    const response = await handler.run(module, makeRequest(payload), env);
    const result = await response.json();

    assert.equal(response.status, 200);
    assert.equal(result.ok, true);
    assert.equal(result.trackConversion, true);
    assert.equal(result.sheetRecorded, true);
    assert.match(result.leadId, /^sr_[0-9a-f-]{36}$/i);
    assert.deepEqual(
      calls.map((call) => call.url),
      [
        "https://api.resend.com/emails",
        "https://api.pushover.net/1/messages.json",
        "https://api.brevo.com/v3/transactionalSMS/send",
        "https://api.brevo.com/v3/transactionalSMS/send",
        "https://sheets.example/leads",
      ],
    );

    const resendBody = JSON.parse(calls[0].init.body);
    assert.deepEqual(resendBody.to, defaultRecipients);
    assert.equal(resendBody.reply_to, "lead@example.com");

    const sheetBody = JSON.parse(calls[4].init.body);
    assert.equal(sheetBody["how-heard"], "ChatGPT");
    assert.equal(sheetBody.acquisition_channel, "paid_google");
    assert.equal(sheetBody.first_touch_acquisition_channel, "ai_referral");
    assert.equal(sheetBody.first_touch_referrer, "https://chatgpt.com/");
    assert.equal(sheetBody.latest_touch_referrer, "https://www.google.com/");
    assert.match(resendBody.text, /How did you hear about us\?: ChatGPT/);
    assert.match(resendBody.text, /Acquisition channel \(observed\): paid_google/);
    assert.ok(!JSON.stringify(calls).includes("private-"));
    assert.equal(sheetBody.leadId, result.leadId);
    assert.notEqual(sheetBody.leadId, payload.leadId);
    assert.equal(new Date(sheetBody.submittedAt).toISOString(), sheetBody.submittedAt);
    const expectedMountainTime = new Intl.DateTimeFormat("en-US", {
      timeZone: "America/Denver",
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      second: "2-digit",
      timeZoneName: "short",
    }).format(new Date(sheetBody.submittedAt));
    assert.match(
      resendBody.text,
      new RegExp(`Submitted at \\(Mountain Time\\): ${expectedMountainTime.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\$&")}`),
    );

    const pushBody = new URLSearchParams(String(calls[1].init.body));
    assert.equal(pushBody.get("token"), "pushover-app-token");
    assert.equal(pushBody.get("user"), "pushover-group-key");
    assert.equal(pushBody.get("priority"), "1");
    assert.equal(pushBody.get("sound"), "cashregister");
    const expectedAlert = [
      "New website lead",
      "Name: Test Lead",
      "Phone: +1 435-555-0100",
      "Email: lead@example.com",
      "Service: Private second-home cleaning",
      "UTM source: google",
      "Location: Heber City",
      "Notes: Please call after 3 PM.",
    ].join("\n");
    assert.equal(pushBody.get("message"), expectedAlert);

    const smsBodies = calls.slice(2, 4).map((call) => JSON.parse(call.init.body));
    assert.equal(calls[2].init.headers["api-key"], "brevo-api-key");
    assert.deepEqual(smsBodies, [
      {
        sender: "SunRay",
        recipient: "18016042189",
        content: expectedAlert,
        type: "transactional",
        tag: "website-lead",
      },
      {
        sender: "SunRay",
        recipient: "18018501253",
        content: expectedAlert,
        type: "transactional",
        tag: "website-lead",
      },
    ]);
  });

  test(`${handler.name} rejects a 200 webhook response whose JSON says ok:false`, async () => {
    const module = await importSource(handler.source);
    const attempts = [];
    globalThis.fetch = async (_input, init) => {
      attempts.push(init);
      return Response.json({ ok: false, error: "sheet append failed" });
    };
    const response = await handler.run(
      module,
      makeRequest({
        "first-name": "Webhook Failure",
        phone: "+1 435-555-0102",
        "service-area": "Park City",
        "service-type": "Recurring cleaning",
      }),
      { SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads" },
    );
    const result = await response.json();

    assert.equal(response.status, 502);
    assert.equal(result.ok, false);
    assert.equal(result.trackConversion, false);
    assert.equal(result.sheetRecorded, false);
    assert.match(result.leadId, /^sr_[0-9a-f-]{36}$/i);
    assert.equal(attempts.length, 2);
    assert.equal(JSON.parse(attempts[0].body).leadId, JSON.parse(attempts[1].body).leadId);
  });

  test(`${handler.name} requires a structured acknowledgement from the Sheets webhook`, async () => {
    const module = await importSource(handler.source);
    let attempts = 0;
    globalThis.fetch = async () => {
      attempts += 1;
      return new Response("ok", { status: 200 });
    };
    const response = await handler.run(
      module,
      makeRequest({ "first-name": "Missing Ack", phone: "+1 435-555-0103", "service-area": "Park City" }),
      { SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads" },
    );
    const result = await response.json();

    assert.equal(response.status, 502);
    assert.equal(result.sheetRecorded, false);
    assert.equal(attempts, 2);
  });

  test(`${handler.name} propagates the canonical Sheets Lead ID after fingerprint dedupe`, async () => {
    const module = await importSource(handler.source);
    const canonicalLeadId = "sr_11111111-1111-4111-8111-111111111111";
    let submittedLeadId = "";
    globalThis.fetch = async (_input, init) => {
      submittedLeadId = JSON.parse(init.body).leadId;
      return Response.json({ ok: true, duplicate: true, duplicateBy: "fingerprint", leadId: canonicalLeadId });
    };
    const response = await handler.run(
      module,
      makeRequest({ "first-name": "Duplicate", phone: "+1 435-555-0104", "service-area": "Park City" }),
      { SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads" },
    );
    const result = await response.json();

    assert.equal(response.status, 200);
    assert.equal(result.sheetRecorded, true);
    assert.equal(result.leadId, canonicalLeadId);
    assert.notEqual(submittedLeadId, canonicalLeadId);
  });

  test(`${handler.name} keeps a delivered lead successful but reports Sheets failure accurately`, async () => {
    const module = await importSource(handler.source);
    let sheetAttempts = 0;
    globalThis.fetch = async (input) => {
      const url = typeof input === "string" ? input : input.url;
      if (url === "https://sheets.example/leads") {
        sheetAttempts += 1;
        return Response.json({ ok: false, error: "temporary sheet failure" });
      }
      return Response.json({ ok: true });
    };
    const response = await handler.run(
      module,
      makeRequest({ "first-name": "Email Delivered", phone: "+1 435-555-0105", "service-area": "Park City" }),
      {
        RESEND_API_KEY: "resend-test-key",
        SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads",
      },
    );
    const result = await response.json();

    assert.equal(response.status, 200);
    assert.equal(result.ok, true);
    assert.equal(result.trackConversion, true);
    assert.equal(result.sheetRecorded, false);
    assert.equal(sheetAttempts, 2);
  });

  test(`${handler.name} keeps filtered spam out of email, Pushover, and SMS`, async () => {
    const module = await importSource(handler.source);
    const calls = installFetchRecorder();
    const env = {
      RESEND_API_KEY: "resend-test-key",
      BREVO_API_KEY: "brevo-api-key",
      BREVO_SMS_SENDER: "SunRay",
      SUNRAY_PUSHOVER_APP_TOKEN: "pushover-app-token",
      SUNRAY_PUSHOVER_GROUP_KEY: "pushover-group-key",
      SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads",
      SUNRAY_QUOTE_SPAM_WEBHOOK_URL: "https://sheets.example/spam",
    };
    const payload = {
      "first-name": "Spam Test",
      phone: "+1 435-555-0101",
      "service-area": "Park City",
      website: "https://spam.example",
    };

    const response = await handler.run(module, makeRequest(payload), env);
    const result = await response.json();

    assert.equal(response.status, 200);
    assert.equal(result.ok, true);
    assert.equal(result.trackConversion, false);
    assert.deepEqual(calls.map((call) => call.url), ["https://sheets.example/spam"]);

    const spamAudit = JSON.parse(calls[0].init.body);
    assert.equal(spamAudit.filteredAsSpam, true);
    assert.equal(spamAudit.spamStatus, "Filtered before email or conversion tracking");
  });

  test(`${handler.name} filters balance-link spam placed in the name field`, async () => {
    const module = await importSource(handler.source);
    const calls = installFetchRecorder();
    const env = {
      RESEND_API_KEY: "resend-test-key",
      BREVO_API_KEY: "brevo-api-key",
      BREVO_SMS_SENDER: "SunRay",
      SUNRAY_PUSHOVER_APP_TOKEN: "pushover-app-token",
      SUNRAY_PUSHOVER_GROUP_KEY: "pushover-group-key",
      SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads",
      SUNRAY_QUOTE_SPAM_WEBHOOK_URL: "https://sheets.example/spam",
    };
    const payload = {
      "first-name": "Transfer 236,538 $. GET -> graph.org/BALANCE-3682444-USD-04-21-2?hs=207a475660afe0aaa051de1c75113820",
      phone: "605466216884",
      email: "way197vrvvidx6@web-library.net",
      location: "05cglw",
      notes: "uk4zk9",
    };

    const response = await handler.run(module, makeRequest(payload), env);
    const result = await response.json();

    assert.equal(response.status, 200);
    assert.equal(result.ok, true);
    assert.equal(result.trackConversion, false);
    assert.deepEqual(calls.map((call) => call.url), ["https://sheets.example/spam"]);

    const spamAudit = JSON.parse(calls[0].init.body);
    assert.equal(spamAudit.filteredAsSpam, true);
    assert.equal(spamAudit.spamScore, 4);
    assert.match(spamAudit.spamReasons, /url_in_quote/);
  });

  test(`${handler.name} filters the Hawaiian-language lead reported on August 23`, async () => {
    const module = await importSource(handler.source);
    const calls = installFetchRecorder();
    const env = {
      RESEND_API_KEY: "resend-test-key",
      BREVO_API_KEY: "brevo-api-key",
      BREVO_SMS_SENDER: "SunRay",
      SUNRAY_PUSHOVER_APP_TOKEN: "pushover-app-token",
      SUNRAY_PUSHOVER_GROUP_KEY: "pushover-group-key",
      SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads",
      SUNRAY_QUOTE_SPAM_WEBHOOK_URL: "https://sheets.example/spam",
    };
    const payload = {
      "first-name": "RobertTig",
      phone: "85286775818",
      email: "henrydixon487@gmail.com",
      "service-type": "Airbnb / VRBO turnover",
      notes: "Aloha, makemake wau eʻike i kāu kumukūʻai.",
    };

    const response = await handler.run(module, makeRequest(payload), env);
    const result = await response.json();

    assert.equal(response.status, 200);
    assert.equal(result.ok, true);
    assert.equal(result.trackConversion, false);
    assert.deepEqual(calls.map((call) => call.url), ["https://sheets.example/spam"]);

    const spamAudit = JSON.parse(calls[0].init.body);
    assert.equal(spamAudit.filteredAsSpam, true);
    assert.match(spamAudit.spamReasons, /message_not_english_or_spanish/);
  });

  test(`${handler.name} filters non-US 11-digit phone numbers`, async () => {
    const module = await importSource(handler.source);
    const calls = installFetchRecorder();
    const env = {
      RESEND_API_KEY: "resend-test-key",
      BREVO_API_KEY: "brevo-api-key",
      BREVO_SMS_SENDER: "SunRay",
      SUNRAY_PUSHOVER_APP_TOKEN: "pushover-app-token",
      SUNRAY_PUSHOVER_GROUP_KEY: "pushover-group-key",
      SUNRAY_QUOTE_SHEETS_WEBHOOK_URL: "https://sheets.example/leads",
      SUNRAY_QUOTE_SPAM_WEBHOOK_URL: "https://sheets.example/spam",
    };
    const payload = {
      "first-name": "Robert",
      phone: "85286775818",
      email: "robert@example.com",
      "service-area": "Park City",
      "service-type": "Airbnb / VRBO turnover",
      notes: "Please call me about cleaning next week.",
    };

    const response = await handler.run(module, makeRequest(payload), env);
    const result = await response.json();

    assert.equal(response.status, 200);
    assert.equal(result.ok, true);
    assert.equal(result.trackConversion, false);
    assert.deepEqual(calls.map((call) => call.url), ["https://sheets.example/spam"]);

    const spamAudit = JSON.parse(calls[0].init.body);
    assert.match(spamAudit.spamReasons, /invalid_us_phone/);
  });
}

test("Pages middleware blocks the Hawaiian-language regression without calling the quote handler", async () => {
  const module = await importSource("functions/api/_middleware.js");
  let nextCalls = 0;
  const request = makeRequest({
    "first-name": "RobertTig",
    phone: "85286775818",
    email: "henrydixon487@gmail.com",
    "service-type": "Airbnb / VRBO turnover",
    notes: "Aloha, makemake wau eʻike i kāu kumukūʻai.",
  });

  const response = await module.onRequest({
    request,
    next() {
      nextCalls += 1;
      return Response.json({ passedMiddleware: true });
    },
  });
  const result = await response.json();

  assert.equal(nextCalls, 0);
  assert.equal(result.ok, true);
  assert.equal(result.trackConversion, false);
});

test("Pages middleware blocks a non-US 11-digit phone number", async () => {
  const module = await importSource("functions/api/_middleware.js");
  let nextCalls = 0;
  const request = makeRequest({
    "first-name": "Robert",
    phone: "85286775818",
    email: "robert@example.com",
    "service-area": "Park City",
    "service-type": "Airbnb / VRBO turnover",
    notes: "Please call me about cleaning next week.",
  });

  const response = await module.onRequest({
    request,
    next() {
      nextCalls += 1;
      return Response.json({ passedMiddleware: true });
    },
  });
  const result = await response.json();

  assert.equal(nextCalls, 0);
  assert.equal(result.ok, true);
  assert.equal(result.trackConversion, false);
});
