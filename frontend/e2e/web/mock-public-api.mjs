#!/usr/bin/env node
/**
 * Stand-in for the backend's public website API in the website Playwright suite (Q-01): answers
 * `GET /api/public/v1/catalogue/` with `fixtures/catalogue.json` (sample packages — labelled as
 * samples, never real prices) in English or French from `Accept-Language`, and `/healthz`.
 *
 * CMS content (Q-03 public content API, read by the website pages of Q-01-T10/T19): the pages, FAQ
 * items and blog articles of the REAL initial page set the backend ships
 * (`backend/numo9/website_cms/seed/initial_pages.json`, imported by `manage.py cms_import`), served
 * the way `numo9.website_cms.public` serves them — published only, drafts 404 — plus
 * `fixtures/cms-extra.json` (one legal page published, to exercise the legal template).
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

const seed = JSON.parse(
  readFileSync(
    join(here, "..", "..", "..", "backend", "numo9", "website_cms", "seed", "initial_pages.json"),
    "utf8",
  ),
);
const extra = JSON.parse(readFileSync(join(here, "fixtures", "cms-extra.json"), "utf8"));
const PUBLISHED_AT = "2026-12-01T14:00:00+00:00";

const faqItems = [...seed.faq, ...extra.faq].filter((f) => f.status === "published");
const posts = [...seed.blog, ...extra.blog]
  .filter((p) => p.status === "published")
  .sort((a, b) => (b.published_at ?? "").localeCompare(a.published_at ?? ""));

/** `numo9.website_cms.public.page_body` for the published locales of the page set. */
const pages = new Map();
for (const page of [...seed.pages, ...extra.pages]) {
  for (const l of page.locales) {
    if (!l.published) continue;
    const topics = {};
    for (const block of l.blocks) {
      if (block.type === "faq" && block.data.source === "topic") {
        topics[block.data.topic] = faqItems
          .filter((f) => f.locale === l.locale && f.topic === block.data.topic)
          .sort((a, b) => a.position - b.position)
          .map(({ topic, question, answer, position }) => ({ topic, question, answer, position }));
      }
    }
    pages.set(`${l.locale}/${l.slug}`, {
      key: page.key,
      kind: page.kind,
      locale: l.locale,
      slug: l.slug,
      title: l.title,
      meta_title: l.meta_title || l.title,
      meta_description: l.meta_description,
      blocks: l.blocks,
      version: 1,
      published_at: PUBLISHED_AT,
      alternates: [],
      media: {},
      faq_topics: topics,
    });
  }
}

const summary = (p) => ({
  slug: p.slug,
  title: p.title,
  excerpt: p.excerpt,
  author_name: p.author_name,
  topic: p.topic,
  published_at: p.published_at,
  cover: null,
});

function cms(path, query) {
  let match = /^\/api\/public\/v1\/cms\/pages\/([a-z-]+)\/([a-z0-9-]+)\/$/.exec(path);
  if (match) return pages.get(`${match[1]}/${match[2]}`) ?? null;
  match = /^\/api\/public\/v1\/cms\/blog\/([a-z-]+)\/$/.exec(path);
  if (match) {
    const topic = query.get("topic");
    const rows = posts.filter((p) => p.locale === match[1] && (!topic || p.topic === topic));
    const page = Math.max(1, Number(query.get("page") ?? 1) || 1);
    return {
      count: rows.length,
      page,
      pages: Math.max(1, Math.ceil(rows.length / 12)),
      results: rows.slice((page - 1) * 12, page * 12).map(summary),
    };
  }
  match = /^\/api\/public\/v1\/cms\/blog\/([a-z-]+)\/([a-z0-9-]+)\/$/.exec(path);
  if (match) {
    const post = posts.find((p) => p.locale === match[1] && p.slug === match[2]);
    return post
      ? {
          ...summary(post),
          locale: post.locale,
          body: post.body,
          meta_description: post.meta_description || post.excerpt,
          alternates: [],
        }
      : null;
  }
  return undefined;
}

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
  const content = url.pathname.startsWith("/api/public/v1/cms/")
    ? cms(url.pathname, url.searchParams)
    : undefined;
  if (content) {
    response
      .writeHead(200, { "Content-Type": "application/json", "Cache-Control": "public, max-age=60" })
      .end(JSON.stringify(content));
    return;
  }
  response.writeHead(404, { "Content-Type": "application/json" }).end('{"detail":"Not found."}');
}).listen(port, "127.0.0.1", () => console.log(`mock public API on ${port}`));
