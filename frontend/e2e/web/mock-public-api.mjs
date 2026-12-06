#!/usr/bin/env node
/**
 * Stand-in for the backend's public website API in the website Playwright suite (Q-01): answers
 * `GET /api/public/v1/catalogue/` with `fixtures/catalogue.json` (sample packages — labelled as
 * samples, never real prices) in English or French from `Accept-Language`, and `/healthz`.
 *
 *   node e2e/web/mock-public-api.mjs 3199
 */
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const fixtures = JSON.parse(readFileSync(join(here, "fixtures", "catalogue.json"), "utf8"));
const port = Number(process.argv[2] ?? 3199);

createServer((request, response) => {
  const url = new URL(request.url ?? "/", "http://localhost");
  if (url.pathname === "/healthz") {
    response.writeHead(200, { "Content-Type": "text/plain" }).end("ok");
    return;
  }
  if (url.pathname === "/api/public/v1/catalogue/") {
    const french = (request.headers["accept-language"] ?? "").toLowerCase().startsWith("fr");
    const body = french ? fixtures.fr : fixtures.en;
    response
      .writeHead(200, { "Content-Type": "application/json", "Cache-Control": "public, max-age=60" })
      .end(JSON.stringify({ ...body, generated_at: new Date().toISOString() }));
    return;
  }
  response.writeHead(404, { "Content-Type": "application/json" }).end('{"detail":"Not found."}');
}).listen(port, "127.0.0.1", () => console.log(`mock public API on ${port}`));
