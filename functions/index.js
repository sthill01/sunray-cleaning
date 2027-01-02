const DISCOVERY_LINKS = [
  '</llms.txt>; rel="alternate"; type="text/markdown"; title="Sun Ray Cleaning LLM summary"',
  '</.well-known/agent-resources.json>; rel="service-desc"; type="application/json"',
  '</.well-known/api-catalog>; rel="api-catalog"; type="application/linkset+json"',
  '</auth.md>; rel="authorization-server"; type="text/markdown"',
  '</.well-known/mcp/server-card.json>; rel="service-desc"; type="application/json"; title="MCP server card"',
  '</.well-known/agent-card.json>; rel="service-desc"; type="application/json"; title="A2A agent card"',
  '</.well-known/agent-skills/index.json>; rel="service-desc"; type="application/json"; title="Agent skills index"'
].join(", ");

const HOME_MARKDOWN = `# Sun Ray Cleaning Services

Sun Ray Cleaning Services offers weekly, biweekly, and monthly recurring residential cleaning and one-time deep cleaning for homes and condos in Silver Summit and Kimball Junction. The female-owned company serves Park City, Heber City, Midway, Summit County, Wasatch County, and nearby Utah mountain communities.

## Services

- [Recurring house cleaning](https://www.sunray-cleaning.com/services/recurring-cleaning/)
- [One-time deep cleaning](https://www.sunray-cleaning.com/services/deep-cleaning/)
- Residential move-in and move-out cleaning
- Private second-home cleaning
- Short-term rental turnover cleaning is a lowest-priority fill-in when route and schedule capacity allow, especially during slower periods; recurring residential cleaning comes first, followed by one-time deep cleaning. [Turnover details](https://www.sunray-cleaning.com/services/short-term-rental-cleaning/)
- Specific eco-friendly or pet-safe product options are not guaranteed. Product and surface preferences are confirmed before the first visit.

Pricing is quote-only and specific to the property. If you want an optional first deep clean followed by recurring visits, [request separate first-clean and per-visit prices](https://www.sunray-cleaning.com/services/recurring-cleaning/#combined-cleaning-prices) in one quote.

## Service Areas

- Park City, including [Silver Summit](https://www.sunray-cleaning.com/service-location/park-city/#combined-cleaning-prices), [Kimball Junction](https://www.sunray-cleaning.com/service-location/kimball-junction/), Old Town, Deer Valley, Canyons Village, Park Meadows, Prospector, Pinebrook, Jeremy Ranch, and Promontory
- Heber City and Heber Valley, including Red Ledges, Jordanelle, Timber Lakes, Old Town Heber, and Center Creek
- Midway, Kamas, Oakley, Coalville, Daniel, Summit County, and Wasatch County mountain-home communities

## Agent Resources

- [llms.txt](https://www.sunray-cleaning.com/llms.txt)
- [Agent resources](https://www.sunray-cleaning.com/.well-known/agent-resources.json)
- [API catalog](https://www.sunray-cleaning.com/.well-known/api-catalog)
- [auth.md](https://www.sunray-cleaning.com/auth.md)
- [Sitemap](https://www.sunray-cleaning.com/sitemap.xml)

## Contact

- Quote page: [Get a cleaning quote](https://www.sunray-cleaning.com/contact/)
- Phone or SMS: (801) 604-2189
`;

export async function onRequest(context) {
  const { request, env } = context;
  const url = new URL(request.url);
  const method = request.method.toUpperCase();
  const accept = request.headers.get("accept") || "";

  if (url.pathname === "/" && (method === "GET" || method === "HEAD") && wantsMarkdown(accept)) {
    const headers = discoveryHeaders("text/markdown; charset=utf-8");
    headers.set("vary", "Accept");
    headers.set("x-markdown-source", "/");
    headers.set("x-markdown-tokens", String(Math.ceil(HOME_MARKDOWN.length / 4)));
    return new Response(method === "HEAD" ? null : HOME_MARKDOWN, { status: 200, headers });
  }

  const response = await env.ASSETS.fetch(request);
  const headers = new Headers(response.headers);
  addDiscoveryHeaders(headers);
  return new Response(method === "HEAD" ? null : response.body, {
    status: response.status,
    statusText: response.statusText,
    headers
  });
}

function wantsMarkdown(accept) {
  const markdownIndex = accept.indexOf("text/markdown");
  if (markdownIndex === -1) return false;

  const htmlIndex = accept.indexOf("text/html");
  return htmlIndex === -1 || markdownIndex < htmlIndex;
}

function discoveryHeaders(contentType) {
  const headers = new Headers({
    "content-type": contentType,
    "x-content-type-options": "nosniff",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=()"
  });
  addDiscoveryHeaders(headers);
  return headers;
}

function addDiscoveryHeaders(headers) {
  headers.set("link", DISCOVERY_LINKS);
}
