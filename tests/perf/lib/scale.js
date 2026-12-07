/**
 * Shared by the S-05-T11 scale scenarios (tests/perf/scale-*.js), run against the
 * make_scale_practice fixture (S-05-T10: 500 organisations × 100,000 lines) on a staging-sized
 * server: sign in once per virtual user (CSRF + allauth browser login; the session cookie is
 * kept between iterations), list the practice's organisations, sample some, and date helpers.
 */
import http from "k6/http";
import { fail } from "k6";

export const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";
export const EMAIL = __ENV.EMAIL || "scale-admin@example.com";
export const PASSWORD = __ENV.PASSWORD || "";
const [THINK_MIN, THINK_MAX] = (__ENV.THINK || "0.5-1.5").split("-").map(Number);

export const JSON_HEADERS = { Accept: "application/json" };

export function requirePassword() {
  if (!PASSWORD) fail("Set PASSWORD (make_scale_practice --password).");
}

export function signIn() {
  const csrf = http.get(`${BASE_URL}/api/v1/auth/csrf`, { tags: { endpoint: "auth" } });
  const token = csrf.json("csrfToken");
  const login = http.post(
    `${BASE_URL}/_allauth/browser/v1/auth/login`,
    JSON.stringify({ email: EMAIL, password: PASSWORD }),
    {
      headers: { "Content-Type": "application/json", "X-CSRFToken": token, Referer: BASE_URL },
      tags: { endpoint: "auth" },
    },
  );
  if (login.status !== 200) fail(`sign-in failed (${login.status}): ${login.body}`);
}

/** Every organisation of the signed-in practice user (the directory's full list). */
export function organisations() {
  const response = http.get(`${BASE_URL}/api/v1/practice/orgs?page_size=2000`, {
    headers: JSON_HEADERS,
    tags: { endpoint: "setup" },
  });
  if (response.status !== 200) fail(`directory failed (${response.status})`);
  const ids = (response.json("results") || [])
    .map((row) => row.id || row.public_id || row.organisation)
    .filter(Boolean);
  if (!ids.length) fail("No organisations: run make_scale_practice first.");
  return ids;
}

/** A deterministic sample of `count` organisations (spread over the list, not the first N). */
export function sample(ids, count) {
  const step = Math.max(1, Math.floor(ids.length / count));
  const picked = [];
  for (let i = 0; i < ids.length && picked.length < count; i += step) picked.push(ids[i]);
  return picked;
}

export function pick(list) {
  return list[Math.floor(Math.random() * list.length)];
}

export function day(offset) {
  return new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10);
}

/** The last 12 months: the report period the S-06 target is about. */
export function twelveMonths() {
  return `date_from=${day(-364)}&date_to=${day(0)}`;
}

export function think() {
  return THINK_MIN + Math.random() * (THINK_MAX - THINK_MIN);
}

export const TREND_STATS = ["avg", "med", "p(90)", "p(95)", "p(99)", "max"];
