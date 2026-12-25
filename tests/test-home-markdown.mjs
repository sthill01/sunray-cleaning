import assert from "node:assert/strict";
import test from "node:test";
import { onRequest } from "../functions/index.js";

const origin = "https://www.sunray-cleaning.com";
const discoveryPaths = [
  "/llms.txt", "/.well-known/agent-resources.json", "/.well-known/api-catalog",
  "/auth.md", "/.well-known/mcp/server-card.json", "/.well-known/agent-card.json",
  "/.well-known/agent-skills/index.json",
];

test("homepage negotiates the current residential Markdown summary for GET and HEAD", async () => {
  const env = { ASSETS: { fetch() { assert.fail("Markdown must bypass the HTML asset"); } } };
  const headers = { accept: "text/markdown, text/html" };
  const get = await onRequest({ request: new Request(origin, { headers }), env });
  const body = await get.text();
  assert.equal(get.status, 200);
  assert.equal(get.headers.get("content-type"), "text/markdown; charset=utf-8");
  assert.equal(get.headers.get("vary"), "Accept");
  assert.equal(get.headers.get("x-markdown-source"), "/");
  assert.equal(Number(get.headers.get("x-markdown-tokens")), Math.ceil(body.length / 4));
  assert.match(body, /weekly, biweekly, and monthly recurring residential cleaning and one-time deep cleaning for homes and condos in Silver Summit and Kimball Junction/);
  assert.match(body, /Residential move-in and move-out cleaning/);
  assert.match(body, /Private second-home cleaning/);
  assert.match(body, /Park City, Heber City, Midway/);
  assert.match(body, /Pricing is quote-only/);
  assert.doesNotMatch(body, /Airbnb|VRBO|turnover|\$\s*\d/i);
  for (const path of [
    "/service-location/park-city/#combined-cleaning-prices", "/service-location/kimball-junction/",
    "/services/recurring-cleaning/", "/services/deep-cleaning/",
    "/services/recurring-cleaning/#combined-cleaning-prices", "/contact/",
  ]) {
    assert.ok(body.includes(`(${origin}${path})`), path);
  }
  for (const path of discoveryPaths) assert.ok(get.headers.get("link").includes(`<${path}>`), path);
  const head = await onRequest({ request: new Request(origin, { method: "HEAD", headers }), env });
  assert.equal(head.status, get.status);
  assert.deepEqual([...head.headers], [...get.headers]);
  assert.equal(await head.text(), "");
});

test("HTML preference, ordinary HEAD and non-home requests still use the asset binding", async () => {
  const html = "<!doctype html><title>Sun Ray Cleaning</title>";
  for (const [method, path, accept] of [
    ["GET", "/", "text/html, text/markdown"],
    ["GET", "/", "*/*"],
    ["HEAD", "/", "text/html"],
    ["GET", "/contact/", "text/markdown"],
  ]) {
    const request = new Request(origin + path, { method, headers: { accept } });
    let calls = 0;
    const response = await onRequest({
      request,
      env: { ASSETS: { fetch(input) {
        assert.equal(input, request);
        calls++;
        return new Response(html, { headers: { "content-type": "text/html", vary: "Accept-Encoding" } });
      } } },
    });
    assert.equal(calls, 1);
    assert.equal(response.status, 200);
    assert.equal(response.headers.get("content-type"), "text/html");
    assert.equal(response.headers.get("vary"), "Accept-Encoding");
    assert.equal(response.headers.get("x-markdown-source"), null);
    assert.equal(await response.text(), method === "HEAD" ? "" : html);
    for (const path of discoveryPaths) assert.ok(response.headers.get("link").includes(`<${path}>`), path);
  }
});
