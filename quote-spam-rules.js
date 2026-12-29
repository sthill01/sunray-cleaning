const SCAM_TERMS = [
  "balance",
  "coinbase",
  "withdraw",
  "withdrawal",
  "crypto",
  "cryptocurrency",
  "bitcoin",
  "btc",
  "ethereum",
  "wallet",
  "claim funds",
  "claim reward",
  "claim bonus",
  "account balance",
  "available balance",
  "cash out",
  "cashout",
  "investment return",
  "investment profit",
  "payment pending",
  "verify account",
  "verify wallet",
  "airdrop",
  "usdt",
  "binance",
  "telegram",
  "telegra.ph",
];

const KNOWN_SPAM_EMAIL_DOMAINS = new Set(["emalupe.com"]);

export const PARTNERSHIP_PITCH_REASON = "unsolicited_cleaning_partnership_pitch";
export const BLOCKED_BRAND_REASON = "blocked_openbook_capital_brand";
export const REVIEW_REMOVAL_PITCH_REASON = "unsolicited_google_review_removal_pitch";
export const SEO_MARKETING_PITCH_REASON = "unsolicited_seo_marketing_pitch";

// Keep the email separator out of the match so openbook@capital.example is two identities.
const OPENBOOK_CAPITAL = /(?<![\p{L}\p{M}\p{N}])openbook(?:(?!@)[\s\p{P}])*capital(?![\p{L}\p{M}\p{N}])/iu;
const DECISION_MAKER_QUESTION = "(?:and )?(?:(?:who is|whos|who would be) the (?:right|best) (?:person|contact) to (?:talk|speak) (?:to|with)|who should (?:i|we) (?:talk|speak) (?:to|with))";
const DECISION_MAKER_SIGNOFF = "(?: thanks| thank you)?$";
const DECISION_MAKER_REQUEST = `${DECISION_MAKER_QUESTION}(?: about (?:this|a partnership|partnering))?${DECISION_MAKER_SIGNOFF}`;
const CLEANING_BUSINESS = "(?:(?:house|home|residential|deep) )?cleaning (?:business|company|service|firm)";
const BACKING_DECISION_MAKER_PITCH = new RegExp(
  `\\b(?:we|my partners? and i) (?:back|are backing) service businesses ${DECISION_MAKER_REQUEST}`,
);
const FAMILY_OFFICE_DECISION_MAKER_PITCH = new RegExp(
  `\\b(?:my|our) family office (?:is )?(?:looking for (?:a|one) ${CLEANING_BUSINESS} to partner with|looking to partner with (?:a|one) ${CLEANING_BUSINESS})(?: this year)? ${DECISION_MAKER_REQUEST}`,
);
const FAMILY_OFFICE_ANNUAL_PARTNER_PITCH = new RegExp(
  `\\b(?:my|our) family office (?:is )?looking for one ${CLEANING_BUSINESS} to partner with this year ${DECISION_MAKER_QUESTION} about it${DECISION_MAKER_SIGNOFF}`,
);

function isUnsolicitedCleaningPartnershipPitch(message) {
  const text = normalized(message).replace(/['’]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
  const asksForRightPerson = /\bright person\b/.test(text);

  const familyOfficePitch =
    /\bfamily office (?:is )?looking for one (?:house cleaning service|cleaning company) to partner with\b/.test(text) &&
    /\bnot a pitch\b/.test(text) && asksForRightPerson;
  const privateGroupPitch =
    /\bprivate group\b/.test(text) && /\bbacking (?:of )?businesses like yours\b/.test(text) && asksForRightPerson;
  const pitchesAFit = /\byours (?:looked|looks|seemed|seems) like a (?:good )?fit\b/.test(text);
  const serviceBusinessPitch =
    /\b(?:my partners? (?:and )?i|we) (?:back|are backing) service businesses\b/.test(text) && pitchesAFit;
  // Couple the new backing targets to the solicitation so unrelated funding and fit statements can coexist.
  const adjacentBackingPitch =
    /\b(?:(?:my|our) family office (?:backs|is backing)|(?:my partners? (?:and )?i|we) (?:back|are backing)) (?:service businesses|(?:(?:deep|house|home|residential) )?cleaning (?:companies|businesses|services|firms)|(?:deep|house|home|residential) cleaning) (?:and )?yours (?:looked|looks|seemed|seems) like a (?:good )?fit\b/.test(text);
  return familyOfficePitch || privateGroupPitch || serviceBusinessPitch || adjacentBackingPitch ||
    BACKING_DECISION_MAKER_PITCH.test(text) || FAMILY_OFFICE_DECISION_MAKER_PITCH.test(text) ||
    FAMILY_OFFICE_ANNUAL_PARTNER_PITCH.test(text);
}

const NEGATIVE_REVIEW = "(?:negative|bad|1 star|one star)";
const NEGATIVE_REVIEW_TARGET =
  `(?:(?:your|the|any|all|a|one|[0-9]+) ){0,2}(?:${NEGATIVE_REVIEW} (?:google )?|google ${NEGATIVE_REVIEW} )reviews?\\b`;
const REVIEW_TARGET = `(?:${NEGATIVE_REVIEW_TARGET}|(?:all |any )?your google reviews?\\b)`;
const REVIEW_REMOVAL =
  `(?:(?:remove|removing|delete|deleting|erase|erasing|take down|taking down|get rid of|removal of) ${REVIEW_TARGET}|(?:get|have) ${REVIEW_TARGET} (?:removed|deleted|taken down)\\b)`;
const REVIEW_REMOVAL_OFFER = new RegExp(
  `\\b(?:we|i) (?:(?:can|could|will|would|are able to|am able to) )?(?:help (?:you |businesses )?(?:with )?|offer (?:(?:to|paid|free) )?|speciali[sz]e in )?(?:permanently )?${REVIEW_REMOVAL}`,
);
const REVIEW_REMOVAL_ACTION = new RegExp(`\\b${REVIEW_REMOVAL}`);
const REVIEW_REMOVAL_SERVICE_OFFER = new RegExp(
  `\\b(?:we|i) (?:(?:can|could|will|would) )?(?:offer|provide|speciali[sz]e in) (?:(?:a|our|paid|free|professional) ){0,2}(?:${NEGATIVE_REVIEW} google|google(?: ${NEGATIVE_REVIEW})?) reviews? removal\\b`,
);

function isUnsolicitedGoogleReviewRemovalPitch(message) {
  const text = normalized(message).replace(/['’]/g, "").replace(/[^a-z0-9]+/g, " ");
  const googleContext = /\bgoogle (?:business )?(?:profile|maps|reviews?)\b|\b(?:on|from) google\b|\bgoogle (?:negative|bad|1 star|one star) reviews?\b/.test(text);
  const trialOffer = /\b(?:paid|free) (?:test|trial)\b|\b(?:test|trial) removal\b/.test(text);
  return googleContext && (
    REVIEW_REMOVAL_OFFER.test(text) ||
    REVIEW_REMOVAL_SERVICE_OFFER.test(text) ||
    (trialOffer && REVIEW_REMOVAL_ACTION.test(text))
  );
}

const SEO_TERM = "(?:seo|s e o|search engine optimi[sz]ation)";
const SEO_AUDIT_CRITIQUE = new RegExp(
  `\\b(?:i|we) (?:identified|found|noticed) (?:(?:some|potential|several|a few) ){0,3}${SEO_TERM}(?: (?:aeo|smm|a e o|s m m|and)){0,4} (?:improvement areas?|issues?|gaps?|problems?) (?:on|with|in) your (?:web ?site|site)\\b`,
);
const SEARCH_RANKING_CRITIQUE =
  /\byour (?:web ?site|site) (?:on google |to see how it (?:sits|ranks) on google )?(?:(?:and )?it )?(?:is not|isnt|does not|doesnt) (?:coming up|come up|showing up|show up|ranking|rank) (?:in google search results|(?:on google )?(?:for|in) (?:the )?searches (?:that )?your customers (?:are )?(?:actually )?(?:doing|do|make|run|use))\b/;
const DIRECT_SEO_OFFER = new RegExp(
  `\\b(?:i|we) (?:` +
    `(?:offer|provide|can offer|can provide) (?:professional |local )?${SEO_TERM} services?|` +
    `(?:do|speciali[sz]e in) ${SEO_TERM} for (?:local|small) businesses (?:and )?(?:i|we) can (?:tell|show) you` +
  `)\\b`,
);

const FIRST_PAGE_RANKING_PROMISE =
  /\b(?:i|we) (?:can|will) (?:get|put|rank) your (?:web ?site|site) (?:on|onto) (?:the first page|page (?:one|1)) (?:of|on) google\b/;
const FREE_SEO_AUDIT_OFFER = new RegExp(
  `\\b(?:would you like|(?:can|could|may) (?:i|we) (?:send|offer) you) a free ${SEO_TERM} audit\\b`,
);

function isUnsolicitedSeoMarketingPitch(message) {
  const text = normalized(message).replace(/['’]/g, "").replace(/[^a-z0-9]+/g, " ");
  if (FIRST_PAGE_RANKING_PROMISE.test(text) && FREE_SEO_AUDIT_OFFER.test(text)) return true;
  if (!SEO_AUDIT_CRITIQUE.test(text) && !SEARCH_RANKING_CRITIQUE.test(text)) return false;

  const offersToFixAuditFindings =
    /\b(?:i|we) (?:can|could|would love to|would like to) help (?:you )?(?:address|fix) (?:these|those) (?:gaps|issues|problems)\b/.test(text);
  const offersToSendProposal =
    /\b(?:may|can|could) (?:i|we) send you (?:a |an |our )?(?:quote|package|proposal)\b/.test(text);
  return DIRECT_SEO_OFFER.test(text) || (offersToFixAuditFindings && offersToSendProposal);
}

const ENGLISH_WORDS = new Set([
  "a", "about", "after", "afternoon", "and", "are", "asap", "at", "availability", "available", "basement",
  "bath", "bathroom", "bathrooms", "bed", "bedroom", "bedrooms", "before", "biweekly", "call", "can", "clean",
  "cleaning", "could", "deep", "estimate", "evening", "floor", "floors", "for", "friday", "garage", "have",
  "help", "hello", "home", "house", "i", "in", "interested", "is", "kitchen", "laundry", "like", "looking",
  "monday", "month", "monthly", "morning", "move", "my", "need", "next", "none", "of", "on", "one", "pet",
  "pets", "please", "pm", "price", "pricing", "quote", "regular", "saturday", "schedule", "scheduling", "service",
  "soon", "stairs", "sunday", "thank", "thanks", "the", "this", "thursday", "to", "today", "tomorrow",
  "tonight", "tuesday", "turnover", "want", "we", "wednesday", "week", "weekly", "what", "when", "with",
  "would", "you", "your"
]);

const SPANISH_WORDS = new Set([
  "a", "baño", "baños", "casa", "cita", "cocina", "con", "cotizacion", "cotización", "cuando", "cuándo", "de",
  "disponibilidad", "disponible", "el", "en", "esta", "este", "estimado", "favor", "gracias", "habitacion",
  "habitación", "habitaciones", "hola", "interesa", "interesado", "la", "las", "limpiar", "limpieza", "llamar",
  "los", "lunes", "mañana", "martes", "me", "miércoles", "miercoles", "mi", "mensual", "necesito", "para",
  "por", "precio", "profunda", "presupuesto", "que", "quiero", "quisiera", "sábado", "sabado", "saber",
  "semana", "semanal", "servicio", "si", "sí", "tarde", "una", "un", "viernes", "y", "yo"
]);

const SHORT_MESSAGE_ALLOWLIST = new Set([
  "asap", "call me", "text me", "need quote", "need cleaning", "deep clean", "move out", "move in", "weekly",
  "biweekly", "monthly", "hello", "thanks", "thank you", "no", "none", "n a", "na", "hola", "gracias",
  "limpieza", "cotizacion", "cotización", "si", "sí"
]);

const WEEKDAY = "(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)";
const SHORT_WEEKDAY = "(?:mon|tues?|wed|thurs?|fri|sat|sun)";
const SPANISH_WEEKDAY = "(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo)";
const SCHEDULE_WEEKDAY = String.raw`(?:${WEEKDAY}s?|${SHORT_WEEKDAY}\.?)`;
const WEEK_ORDINALS = ["(?:first|1st)", "(?:second|2nd)", "(?:third|3rd)", "(?:fourth|4th)", "(?:fifth|5th)"];
const WEEK_ORDINAL_PAIRS = WEEK_ORDINALS.flatMap((first, index) =>
  WEEK_ORDINALS.slice(index + 1).map((second) => `${first} (?:and|&) ${second}`),
).join("|");
const WEEKDAY_PREFERENCE_NOTE = new RegExp(`^(?:${[
  `(?:the )?(?:${WEEK_ORDINAL_PAIRS}) (?:weeks?|${SCHEDULE_WEEKDAY})(?: of (?:the|each) month)?(?: only)?`,
  `${SCHEDULE_WEEKDAY} (?:or|and|&) ${SCHEDULE_WEEKDAY}(?: only| preferred)?`,
  `${SCHEDULE_WEEKDAY} (?:only|preferred)`,
  `(?:only|prefer) ${SCHEDULE_WEEKDAY}`,
].join("|")})(?:,? please)?$`);
const MONTH = "(?:january|february|march|april|may|june|july|august|september|october|november|december)";
const ENGLISH_COUNT = "(?:[1-9]|1[0-2]|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)";
const MONTHLY_VISITS = "(?:(?:once|twice|(?:one|1) (?:visit|cleaning|time)|(?:two|2) (?:visits|cleanings|times)) (?:(?:a|each|per) month|monthly)|[12]x ?(?:mo|month))";
const ALTERNATE_WEEKS = "(?:(?:once )?every (?:other week|(?:two|2) weeks|(?:fourteen|14) days|fortnight)|fortnightly|bi ?weekly)";
const SPANISH_MONTHLY_VISITS = "(?:(?:una|1) (?:vez|visita|limpieza)|(?:dos|2) (?:veces|visitas|limpiezas)) (?:al|por) mes";
const SPANISH_ALTERNATE_WEEKS = "(?:cada (?:(?:dos|2) semanas|(?:catorce|14) d[ií]as)|quincenal)";
const MONTH_RANGE_NAME = `(?:${MONTH}|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec|ene|abr|ago|set|dic)`;
const MONTH_RANGE_MARKS = new RegExp(`\\b(${MONTH_RANGE_NAME})\\.?(?:\\s*[-–—]\\s*|\\s+(through|to|a|hasta)\\s+)(${MONTH_RANGE_NAME})\\b`, "g");
const SEASONAL_MONTH_RANGE = `(?:(?:from|de) )?${MONTH_RANGE_NAME} (?:through|to|a|hasta) ${MONTH_RANGE_NAME}`;
const SEASONAL_RANGE_NOTE = new RegExp(`^seasonal(?:, ?| )${SEASONAL_MONTH_RANGE}$`);
const ENGLISH_SEASON = "(?:(?:only )?(?:during|in) (?:the )?|the )?(?:ski season|(?:winter|spring|summer|fall|autumn)(?: months| season)?)(?: only)?";
const SPANISH_SEASON = "(?:(?:solo|sólo) )?(?:(?:en|durante) (?:el |la )?)?(?:temporada de esqu[ií]|(?:temporada de )?(?:invierno|primavera|verano|otoño))";
const SEASONAL_FREQUENCY = `(?:weekly|monthly|every week|semanal|mensual|cada semana|${ALTERNATE_WEEKS}|${MONTHLY_VISITS}|${SPANISH_ALTERNATE_WEEKS}|${SPANISH_MONTHLY_VISITS})`;
const LOCAL_PLACE = "(?:silver summit|kimball junction|heber(?: city)?|park city|midway)(?:(?:, ?| )(?:ut|utah))?";
const LOCAL_PLACE_NOTE = new RegExp(`^${LOCAL_PLACE}$`);
const LOCAL_PLACE_FIRST = new RegExp(`^(?<place>${LOCAL_PLACE}) (?<schedule>.+)$`);
const LOCAL_SCHEDULE_FIRST = new RegExp(`^(?<schedule>.+) (?:in|en) (?<place>${LOCAL_PLACE})$`);
const RECURRING_SCHEDULE_NOTE = new RegExp(`^${SEASONAL_FREQUENCY}$`);
const RECURRING_NOTE_CADENCE = `(?:${SEASONAL_FREQUENCY}|bi[-–—]weekly|(?:once )?every (?:${ENGLISH_COUNT} (?:weeks?|wks?)|month)|once a week)(?: cleaning)?`;
const ROOM_COUNT = String.raw`[1-9]\d? ?(?:br|bd|beds?|bedrooms?)(?: */ *| )[1-9]\d?(?:\.5)? ?(?:ba|baths?|bathrooms?)`;
const SQUARE_FOOTAGE = String.raw`(?:[1-9]\d{1,4}|[1-9]\d?,\d{3}) ?(?:sf|sq\.? ?ft\.?|square feet)`;
const HOME_SIZE = `(?:${ROOM_COUNT}|${SQUARE_FOOTAGE})`;
const HOME_SIZE_SEPARATOR = String.raw`(?: | *[,;] *|\. )`;
const RECURRING_HOME_SIZE_NOTE = new RegExp(
  `^(?:${RECURRING_NOTE_CADENCE}${HOME_SIZE_SEPARATOR}${HOME_SIZE}|${HOME_SIZE}${HOME_SIZE_SEPARATOR}${RECURRING_NOTE_CADENCE})[.!?]*$`,
);
const PET_COUNT = "(?:[1-9]|one|two|three|four|five|six|seven|eight|nine)";
const PET_DESCRIPTION = "(?:(?:indoor|outdoor|small|medium|large) )?(?:dogs?|cats?)";
const SPANISH_PET_COUNT = "(?:[1-9]|un[ao]?|dos|tres|cuatro|cinco|seis)";
const SPANISH_PET = "(?:perr[oa]s?|gat[oa]s?)";
const DISCOVERY_SOURCE = "(?:google(?: search| maps| ai(?: overviews?(?: or ai mode)?| mode)?)?|chatgpt|(?:google )?gemini|perplexity)";
const DISCOVERY_NOTE = new RegExp(`^(?:${[
  DISCOVERY_SOURCE,
  "(?:google )?ask maps",
  `(?:(?:i|we) )?(?:found you|heard about you) (?:on|through|via|from) ${DISCOVERY_SOURCE}`,
  `found on ${DISCOVERY_SOURCE}`,
  `referred by (?:${DISCOVERY_SOURCE}|a friend)`,
  `recommended by ${DISCOVERY_SOURCE}`,
  `${DISCOVERY_SOURCE} recommended (?:you|sun ray(?: cleaning(?: services)?)?)`,
  "chatgpt (?:referral|sent me)",
  "ai search",
].join("|")})$`);

// These referral variants only match a whole note, not a mixed-note fragment.
const DIRECT_REFERRAL_SOURCE = `(?:${DISCOVERY_SOURCE}|chat gpt|claude|copilot|brave search)`;
const REFERRAL_BUSINESS = "sun ray(?: cleaning(?: services)?)?";
const DIRECT_REFERRAL_NOTE = new RegExp(`^(?:${[
  `${DIRECT_REFERRAL_SOURCE} referral`,
  `(?:(?:i|we) )?found (?:you )?(?:on|via|through) ${DIRECT_REFERRAL_SOURCE}`,
  `${DIRECT_REFERRAL_SOURCE} referred (?:me|us)`,
  `${DIRECT_REFERRAL_SOURCE} (?:recommended|suggested) (?:you|your (?:company|services?)|${REFERRAL_BUSINESS})`,
  `${DIRECT_REFERRAL_SOURCE} (?:me|nos) recomend[oó] (?:su (?:empresa|servicios?)|(?:a )?${REFERRAL_BUSINESS})`,
  `${DIRECT_REFERRAL_SOURCE} (?:me|nos) (?:lo|la|los|las) recomend[oó]`,
  `(?:(?:los|las) )?encontr[eé] (?:en|por|a trav[eé]s de) ${DIRECT_REFERRAL_SOURCE}`,
].join("|")})$`);

const PRIORITY_ROOM = "(?:living room|guest room|bedroom|kitchen|bathroom|(?:home )?office)";
const MERIDIEM_TIME = String.raw`(?:0?[1-9]|1[0-2])(?::[0-5][0-9])? ?(?:[ap]m|[ap]\.m\.?)`;
const CLOCK_HOUR = "(?:[01]?[0-9]|2[0-3])";
const WORK_CALL_TIME = `(?:${MERIDIEM_TIME}|${CLOCK_HOUR}(?::[0-5][0-9])?)`;
const VISIT_CLOCK_TIME = `(?:${MERIDIEM_TIME}|${CLOCK_HOUR}:[0-5][0-9])`;
const VISIT_DAY = `(?:weekdays|${SCHEDULE_WEEKDAY})`;
const VISIT_WINDOW = `(?:(?:from )?${VISIT_CLOCK_TIME}(?: *[-–—] *| to )${VISIT_CLOCK_TIME}|(?:before|after) ${VISIT_CLOCK_TIME})`;
const VISIT_TIME_NOTE = new RegExp(
  `^(?:${RECURRING_NOTE_CADENCE}(?:(?:, ?| (?:on )?)${VISIT_DAY})?|${VISIT_DAY}) ${VISIT_WINDOW}[.!?]*$`,
);
// Keep compact measurements and times inside complete requests. Never discard
// unmatched text or exempt these tokens globally from the mixed-ID check.
const QUOTE_PREFIX = "(?:(?:(?:i |we )?need (?:a quote for )?|(?:can|could) (?:i|we) get a quote for ))?";
const CLEANING_REQUEST = `(?:${RECURRING_NOTE_CADENCE}|cleaning ${SEASONAL_FREQUENCY}|(?:a )?deep clean(?:ing)?)`;
const COMPACT_LAYOUT = String.raw`[1-9]\d?(?:bd|br)[1-9]\d?ba`;
const SIZED_HOME = `(?:a|an|my|our|the) (?:${HOME_SIZE}|${COMPACT_LAYOUT}) (?:house|home|condo|apartment)(?: in ${LOCAL_PLACE})?`;
const HOUSEHOLD_REQUEST = new RegExp(`^(?:${[
  `${QUOTE_PREFIX}${CLEANING_REQUEST} (?:for|of) ${SIZED_HOME}`,
  `${SIZED_HOME} needs ${CLEANING_REQUEST}`,
  `(?:can|could) you clean ${SIZED_HOME} ${SEASONAL_FREQUENCY}`,
  `(?:can|could) you come (?:on |every other )?${VISIT_DAY} ${VISIT_WINDOW}`,
  `(?:we are in ${LOCAL_PLACE} and need|we need|i need) ${CLEANING_REQUEST} ${VISIT_WINDOW}`,
].join("|")})[.!?]*$`);
const OFFICE_ROOM = "(?:(?:my|our|the) )?(?:home )?office";
const OFFICE_EXCLUSION = `(?:no (?:home )?office|(?:skip|exclude) ${OFFICE_ROOM}|leave ${OFFICE_ROOM} (?:alone|out))`;
const REMOTE_WORK = `(?:wfh|(?:i|we) work (?:from home|remotely)|working remotely)(?: (?:on )?${SCHEDULE_WEEKDAY})?`;
const HOME_OFFICE_NOTE = new RegExp(`^(?:${[
  `${REMOTE_WORK}(?:(?:[.,] | [-–—] | )(?:please )?${OFFICE_EXCLUSION})?`,
  `(?:please )?${OFFICE_EXCLUSION}`,
  `${OFFICE_ROOM} (?:excluded|off[ -]limits|closed)`,
  `(?:please )?(?:leave |keep )?${OFFICE_ROOM} door closed`,
  `(?:dogs?|cats?) in ${OFFICE_ROOM}`,
  "(?:no vacuuming|quiet) during (?:work )?(?:calls|meetings)",
  "(?:sin oficina|no entrar a (?:la |mi )?oficina|no limpiar (?:la |mi )?oficina)",
  "(?:the |my |our )?(?:living room|guest room|bedroom) (?:is|doubles as) (?:my|our) (?:home )?office",
  `(?:i|we) work from home(?: on ${WEEKDAY}s?| every ${WEEKDAY})?`,
  `work calls? (?:from )?${WORK_CALL_TIME}(?: *[-–—] *| to )${WORK_CALL_TIME}(?:, (?:the )?(?:home )?office last)?`,
  `(?:please )?skip (?:my |our |the )?${PRIORITY_ROOM}`,
  `(?:the )?${PRIORITY_ROOM} first,? (?:the )?${PRIORITY_ROOM} last`,
  `(?:one|1|the|my|our) ${PRIORITY_ROOM} only`,
].join("|")})$`);

const CABINET_DETAIL = "(?:cabinet|drawer) (?:pulls?|handles?|fronts?|shelves)";
const ENTRY_FLOOR_DETAIL = "(?:(?:gritty|dirty) )?(?:entry(?:way)?|door) (?:rugs?|mats?)";
const CLEANING_DETAIL = `(?:${CABINET_DETAIL}|${ENTRY_FLOOR_DETAIL}|toe[ -]?kicks?|baseboards?|(?:open )?shelf edges?|(?:tile|kitchen) backsplash(?:es)?|(?:counter|countertop) edges?)`;
const SPANISH_CLEANING_DETAIL = "(?:el |la |los )?(?:fregadero|estufa|z[oó]calos)";
const SURFACE_PRIORITIES = [
  `(?:${CABINET_DETAIL} and )?inside (?:the )?(?:cabinet (?:doors?|shelves)|cabinets|shelves)`,
  `(?:the )?${ENTRY_FLOOR_DETAIL} (?:gets?|is) (?:gritty|dirty)`,
  "(?:tile(?: backsplash)?|backsplash|cooking splatter) behind (?:the )?(?:stove|range)",
  "quartz (?:counters?|countertops?) and (?:the )?(?:wood|wooden) island",
  "no harsh chemicals on (?:the )?(?:stone|quartz)(?: counters?| countertops?)?",
  "(?:crumbs )?under (?:the )?(?:kitchen )?(?:island )?stools",
  "(?:shower glass and )?(?:tub|bathtub) buildup|buildup around (?:the )?(?:tub|bathtub)",
  "skip (?:the )?(?:glass shelves|spare (?:bedroom|room))",
  "backsplash|(?:open shelves|(?:open )?shelf edges?) only",
  `${ENTRY_FLOOR_DETAIL} (?:first|only)`,
  "(?:rug|mat) by (?:the )?door",
  "(?:sticky fingerprints )?under (?:the )?(?:kitchen )?(?:counter|countertop)(?: edges?)?",
];
const VISIT_SURFACE = "(?:shower (?:glass|doors?)|tile floors?)";
const VISIT_PRIORITY = `(?:${[
  `(?:(?:clean|wipe|focus on|extra attention to) (?:the )?)?${VISIT_SURFACE}(?: and (?:the )?${VISIT_SURFACE})?`,
  "elevator access|(?:dog|cat) hair|no carpets?|(?:downstairs|upstairs) only|primary suite",
  `${PET_COUNT} friendly (?:dogs?|cats?)`,
].join("|")})`;
const VISIT_PRIORITY_FRAGMENT = new RegExp(`^(?:please )?${VISIT_PRIORITY}$`);
const CLEANING_PRIORITY = `(?:please )?(?:${[
  `(?:(?:clean|wipe|dust|vacuum|focus on) (?:the )?)?${CLEANING_DETAIL}(?: and (?:${CLEANING_DETAIL}|shelves|sitting room))?`,
  "(?:the )?(?:top|middle|bottom) shelf(?:,? (?:just )?(?:above|below) (?:the )?(?:kettle|sink))?",
  `${ENGLISH_COUNT} inch(?:es)? (?:to the )?(?:left|right) of (?:the )?sink`,
  "leave (?:the )?(?:glasses|stemware) (?:alone|in place)",
  ...SURFACE_PRIORITIES,
  VISIT_PRIORITY,
  `${SPANISH_CLEANING_DETAIL}(?: y ${SPANISH_CLEANING_DETAIL})?`,
  "sarro en la (?:ducha|regadera) y la (?:tina|bañera)",
  "migas debajo de los (?:bancos|taburetes) de la isla",
  "sin qu[ií]micos fuertes (?:en|sobre) la piedra",
].join("|")})`;
const PRIORITY_CADENCE = `(?:${RECURRING_NOTE_CADENCE}|every[-–—]other[-–—]week)`;
const PRIORITY_SEPARATOR = String.raw`(?: | *[,;:] *|\. )`;
const CLEANING_PRIORITY_NOTE = new RegExp(
  `^(?:${PRIORITY_CADENCE}${PRIORITY_SEPARATOR}${CLEANING_PRIORITY}|${CLEANING_PRIORITY}(?:${PRIORITY_SEPARATOR}${PRIORITY_CADENCE})?)$`,
);
const DISCOUNT_QUESTION_NOTE = new RegExp(`^¿?(?:${[
  "(?:(?:is there a|are there any|any) )?recurring discounts?",
  "(?:is there a discount|are there any discounts|any discounts?)(?: for (?:long[- ]term )?recurring(?: cleaning)?)?",
  `(?:(?:semanal|mensual|cada semana|${SPANISH_ALTERNATE_WEEKS}|${SPANISH_MONTHLY_VISITS})(?:, ?| )¿?)?hay (?:alg[uú]n )?descuento`,
].join("|")})$`);

// Recognize complete household notes without adding generic words to the language dictionaries.
const HOUSEHOLD_SHORTHAND = [
  /^(?:(?:please )?(?:request|send|quote)|(?:can|could) i get) (?:both|separate) (?:prices|quotes)$/,
  /^how much (?:for both|per visit|for each visit)$/,
  /^cu[aá]nto cuesta cada visita$/,
  /^me puede cotizar las dos opciones$/,
  new RegExp(`^(?:${MONTHLY_VISITS}|${ALTERNATE_WEEKS}|${ALTERNATE_WEEKS}(?:, ?| )or ${MONTHLY_VISITS}|${MONTHLY_VISITS}(?:, ?| )or ${ALTERNATE_WEEKS})$`),
  new RegExp(`^(?:${SPANISH_MONTHLY_VISITS}|${SPANISH_ALTERNATE_WEEKS}|${SPANISH_ALTERNATE_WEEKS}(?:, ?| )o ${SPANISH_MONTHLY_VISITS}|${SPANISH_MONTHLY_VISITS}(?:, ?| )o ${SPANISH_ALTERNATE_WEEKS})$`),
  new RegExp(`^limpieza (?:${SPANISH_ALTERNATE_WEEKS}|${SPANISH_MONTHLY_VISITS}|cada (?:quince|15) d[ií]as|cada semana)$`),
  /^(?:weekly|monthly|semanal|mensual)$/,
  new RegExp(`^(?:${SEASONAL_FREQUENCY} )?(?:${ENGLISH_SEASON}|${SPANISH_SEASON}|${SEASONAL_MONTH_RANGE})$`),
  new RegExp(`^(?:once )?every (?:${ENGLISH_COUNT} (?:days?|weeks?|wks?|months?)|fortnight|other (?:week|${WEEKDAY}|${SHORT_WEEKDAY}))(?: starting (?:in )?${MONTH})?$`),
  new RegExp(`^${WEEKDAY}s?(?: (?:(?:or|and) )?${WEEKDAY}s?){1,2}$`),
  /^(?:una vez )?cada (?:[1-9]|[12][0-9]|30|un[ao]?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|quince) (?:d[ií]as?|semanas?|mes(?:es)?)$/,
  new RegExp(`^${SPANISH_WEEKDAY}s?(?: (?:(?:o|y) )?${SPANISH_WEEKDAY}s?){1,2}$`),
  /^(?:no (?:pets|dogs|cats)|sin mascotas|no tengo mascotas)$/,
  new RegExp(`^${PET_COUNT} ${PET_DESCRIPTION}(?: (?:and )?(?:no|${PET_COUNT}) ${PET_DESCRIPTION})?$`),
  new RegExp(`^${SPANISH_PET_COUNT} ${SPANISH_PET}(?: de (?:interior|exterior)| pequeñ[oa]s?| grandes?)?(?: (?:sin ${SPANISH_PET}|y ${SPANISH_PET_COUNT} ${SPANISH_PET}))?$`),
  /^(?:(?:dog|cat|pet) (?:friendly|safe)|unscented|fragrance free) (?:cleaning )?products?(?: only)?$/,
  /^productos? (?:de limpieza )?(?:sin (?:perfume|fragancia)|aptos? para mascotas)$/,
  /^do you (?:bring|provide) (?:a vacuum|your own vacuum|(?:your own )?cleaning supplies)$/,
  /^(?:please )?use (?:my|our) (?:own )?(?:vacuum|(?:cleaning )?(?:supplies|products))$/,
  /^no (?:fragrances?|scented (?:cleaning )?products)$/,
  /^sin fragancias?$/,
  /^¿?traen (?:aspiradora|(?:sus (?:propios )?)?productos de limpieza)$/,
  /^usen (?:mi|nuestra) aspiradora$/,
  /^gated (?:community|neighborhood|condo complex)$/,
  /^(?:current|previous) house cleaner$/,
  new RegExp(`^(?:(?:only|just) )?${ENGLISH_COUNT} (?:residents?|adults?|occupants?)(?: only)?$`),
  /^no (?:bleach|harsh chemicals)$/,
  /^\d{1,2} (?:beds?|bedrooms?|baths?|bathrooms?)$/,
  /^\d{1,2} ?(?:br|bd|beds?|bedrooms?) (?:and )?\d{1,2}(?:\.5)? ?(?:ba|baths?|bathrooms?)$/,
  /^\d{1,2} (?:rec[aá]maras?|habitaciones?|dormitorios?) (?:y )?\d{1,2} ba[nñ]os?$/,
];

function isRecognizedShortNote(text) {
  const note = text.replace(/[.!?]+$/g, "");
  if (WEEKDAY_PREFERENCE_NOTE.test(note)) return true;
  if (DISCOUNT_QUESTION_NOTE.test(note)) return true;
  if (CLEANING_PRIORITY_NOTE.test(note)) return true;
  if (DIRECT_REFERRAL_NOTE.test(note.replace(/^[¡¿]+/, ""))) return true;
  if (DISCOVERY_NOTE.test(note) || LOCAL_PLACE_NOTE.test(note) || /^owner[ -]arrival$/.test(note)) return true;

  const normalizedRange = note.replace(/(?:,\s*|\s+)(?:please|por favor)$/, "")
    .replace(MONTH_RANGE_MARKS, (_, first, connector, last) => `${first} ${connector || "to"} ${last}`);
  if (SEASONAL_RANGE_NOTE.test(normalizedRange)) return true;

  // Keep commas before a cadence alternative or a Utah suffix within their fragment.
  const fragments = normalizedRange
    .replace(/,\s*(?=starting )/g, " ").split(/,(?!\s*(?:(?:or|o) |(?:ut|utah)(?= |[.;,]|$)))|;|\.(?=\s)/)
    .flatMap((fragment) => {
      const trimmed = fragment.trim();
      const attached = LOCAL_PLACE_FIRST.exec(trimmed) || LOCAL_SCHEDULE_FIRST.exec(trimmed);
      if (!attached) return [fragment];
      const schedule = attached.groups.schedule.replace(/[-–—]+/g, " ").replace(/\s+/g, " ").trim();
      // Count the place and an attached schedule separately against the same limit.
      return RECURRING_SCHEDULE_NOTE.test(schedule) ? [attached.groups.place, schedule] : [fragment];
    });
  if (fragments.length > 3) return false;

  let hasReferral = false;
  let hasPlace = false;
  let hasHouseholdDetail = false;
  for (const fragment of fragments) {
    if (DISCOVERY_NOTE.test(fragment.trim())) {
      if (hasReferral) return false;
      hasReferral = true;
      continue;
    }
    if (LOCAL_PLACE_NOTE.test(fragment.trim())) {
      if (hasPlace) return false;
      hasPlace = true;
      continue;
    }

    const short = fragment.replace(/[^a-záéíóúüñ0-9.,]+/g, " ").trim();
    if (!VISIT_PRIORITY_FRAGMENT.test(fragment.trim()) && !HOUSEHOLD_SHORTHAND.some((pattern) => pattern.test(short))) return false;
    hasHouseholdDetail = true;
  }
  return hasHouseholdDetail;
}

export function getHighConfidenceSpamReasons(quote) {
  const reasons = [];
  const email = normalized(quote.email);
  const emailDomain = email.includes("@") ? email.split("@").pop() : "";

  if (KNOWN_SPAM_EMAIL_DOMAINS.has(emailDomain)) {
    reasons.push("known_spam_email_domain");
  }

  const customerFields = [
    quote["first-name"],
    quote.name,
    quote["service-area"],
    quote.city,
    quote.location,
    quote["service-type"],
    quote.service,
    quote["home-size"],
    quote["preferred-timing"],
    quote.notes,
    quote.message,
  ];

  const brandFields = [
    ...customerFields,
    quote.email,
    quote["last-name"],
    quote["full-name"],
    quote.company,
    quote["company-name"],
    quote.companyName,
  ];
  if (brandFields.some((value) => OPENBOOK_CAPITAL.test(String(value ?? "").normalize("NFKC")))) {
    reasons.push(BLOCKED_BRAND_REASON);
  }

  if (customerFields.some((value) => hasUrlOrDomain(String(value || "")))) {
    reasons.push("url_in_quote");
  }

  const combined = normalized(customerFields.join(" "));
  if (SCAM_TERMS.some((term) => combined.includes(term))) {
    reasons.push("financial_or_crypto_scam_terms");
  }

  const message = String(quote.notes || quote.message || "").trim();
  if ([quote.notes, quote.message].some(isUnsolicitedCleaningPartnershipPitch)) {
    reasons.push(PARTNERSHIP_PITCH_REASON);
  }
  if ([quote.notes, quote.message].some(isUnsolicitedGoogleReviewRemovalPitch)) {
    reasons.push(REVIEW_REMOVAL_PITCH_REASON);
  }
  if ([quote.notes, quote.message].some(isUnsolicitedSeoMarketingPitch)) {
    reasons.push(SEO_MARKETING_PITCH_REASON);
  }
  if (message && !looksLikeEnglishOrSpanish(message)) {
    reasons.push("message_not_english_or_spanish");
  }

  if (!isValidUsPhoneNumber(quote.phone)) {
    reasons.push("invalid_us_phone");
  }

  return [...new Set(reasons)];
}

export function isValidUsPhoneNumber(value) {
  const digits = String(value || "").replace(/\D/g, "");
  return digits.length === 10 || (digits.length === 11 && digits.startsWith("1"));
}

export function looksLikeEnglishOrSpanish(value) {
  const text = normalized(value);
  if (!text) return true;

  if (containsNonLatinScript(text)) return false;

  // Complete household notes can contain compact tokens like 2400sqft or 9am-11am.
  if (RECURRING_HOME_SIZE_NOTE.test(text)) return true;
  if (HOME_OFFICE_NOTE.test(text.replace(/[.!?]+$/g, ""))) return true;
  if (VISIT_TIME_NOTE.test(text) || HOUSEHOLD_REQUEST.test(text)) return true;

  const compact = text.replace(/[^a-záéíóúüñ0-9\s'-]/g, " ").replace(/\s+/g, " ").trim();
  if (!compact) return false;

  if (SHORT_MESSAGE_ALLOWLIST.has(compact)) return true;

  const words = compact.split(" ").filter(Boolean);
  const letterWords = words.filter((word) => /[a-záéíóúüñ]/i.test(word));
  if (!letterWords.length) return false;

  if (letterWords.some((word) => /\d/.test(word) && /[a-z]/i.test(word) && word.length >= 5)) return false;
  if (letterWords.some((word) => /^[bcdfghjklmnpqrstvwxyz]{5,}$/i.test(word))) return false;
  if (isRecognizedShortNote(text)) return true;

  let languageHits = 0;
  let meaningfulHits = 0;
  for (const rawWord of letterWords) {
    const word = rawWord.replace(/^[^a-záéíóúüñ]+|[^a-záéíóúüñ]+$/gi, "");
    if (ENGLISH_WORDS.has(word) || SPANISH_WORDS.has(word)) {
      languageHits += 1;
      if (word.length >= 3) meaningfulHits += 1;
    }
  }

  if (letterWords.length <= 3) {
    return meaningfulHits >= 1 || languageHits >= 2;
  }

  return meaningfulHits >= 2;
}

function containsNonLatinScript(value) {
  return /[\u0370-\u03FF\u0400-\u052F\u0590-\u08FF\u0900-\u0DFF\u0E00-\u0FFF\u1000-\u109F\u3040-\u30FF\u3400-\u9FFF\uAC00-\uD7AF]/u.test(value);
}

function normalized(value) {
  return String(value || "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

function hasUrlOrDomain(value) {
  return /(?:https?:\/\/|www\.|\b[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?\.(?:com|net|org|io|co|biz|info|ru|cn|xyz|top|site|online|click|link|me|ph)(?:\/|\?|#|\b))/i.test(value);
}
