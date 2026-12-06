/**
 * Code samples of the developer portal (W-01-T32). Code is not translated; the prose around it
 * is (messages in DeveloperPortal). Every sample targets the real public API v1 contract
 * (ADR-0019) and the webhook signature algorithm the backend tests verify
 * (`backend/tests/test_public_api_webhook_replay.py`).
 */

export const BASE = "https://app.numo9.ca/api/public/v1";

export const QUICK_START = {
  curl: `curl ${BASE}/organisation \\
  -H "Authorization: Bearer n9_live_XXXXXXXX_your-secret"`,
  python: `import requests

API = "${BASE}"
headers = {"Authorization": "Bearer n9_live_XXXXXXXX_your-secret"}

org = requests.get(f"{API}/organisation", headers=headers, timeout=10).json()
print(org["name"])

# Lists are keyset-paginated: follow next_cursor until has_more is false.
cursor = None
while True:
    params = {"limit": 100, **({"cursor": cursor} if cursor else {})}
    page = requests.get(f"{API}/invoices", headers=headers, params=params, timeout=10).json()
    for invoice in page["data"]:
        print(invoice["number_display"], invoice["total"])
    if not page["has_more"]:
        break
    cursor = page["next_cursor"]`,
  javascript: `const API = "${BASE}";
const headers = { Authorization: "Bearer n9_live_XXXXXXXX_your-secret" };

const org = await fetch(\`\${API}/organisation\`, { headers }).then((r) => r.json());
console.log(org.name);

// Writes: send an Idempotency-Key so a retry never creates a second record.
const response = await fetch(\`\${API}/contacts\`, {
  method: "POST",
  headers: { ...headers, "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
  body: JSON.stringify({ display_name: "Harbour Café", roles: ["customer"] }),
});
if (!response.ok) console.error(await response.json()); // RFC 9457 problem+json`,
};

export const OAUTH = {
  authorize: `GET /oauth/authorize/?response_type=code
  &client_id=YOUR_CLIENT_ID
  &redirect_uri=https://yourapp.example/callback
  &scope=accounting:read
  &code_challenge=BASE64URL(SHA256(verifier))&code_challenge_method=S256
  &state=RANDOM`,
  token: `curl https://app.numo9.ca/oauth/token/ \\
  -d grant_type=authorization_code -d code=THE_CODE \\
  -d redirect_uri=https://yourapp.example/callback \\
  -d client_id=YOUR_CLIENT_ID -d code_verifier=THE_VERIFIER`,
  clientCredentials: `curl https://app.numo9.ca/oauth/token/ \\
  -u YOUR_CLIENT_ID:YOUR_CLIENT_SECRET \\
  -d grant_type=client_credentials -d scope=accounting:read`,
};

export const PROBLEM = `HTTP/1.1 402 Payment Required
Content-Type: application/problem+json

{
  "type": "https://numo9.ca/problems/product_not_in_package",
  "title": "Product not in package",
  "status": 402,
  "detail": "This organisation's package does not include Payroll.",
  "code": "product_not_in_package",
  "product": "payroll",
  "packages": [{"code": "complete", "name": "Complete"}],
  "instance": "urn:numo9:request:5f0c2a9e1b"
}`;

export const VERIFY = {
  python: `import hashlib, hmac, json, time

def verify(header: str, body: bytes, secret: str, tolerance: int = 300) -> bool:
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    stamp = next((int(v) for k, v in parts if k == "t" and v.isdigit()), None)
    signatures = [v for k, v in parts if k == "v1"]
    if stamp is None or not signatures or abs(time.time() - stamp) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in signatures)

# In your handler: verify the RAW body, then deduplicate on the event id.
if not verify(request.headers["Numo9-Signature"], request.body, SECRET):
    return 400
event = json.loads(request.body)
if already_processed(event["id"]):
    return 200
enqueue(event)
return 200`,
  javascript: `import crypto from "node:crypto";

export function verify(header, rawBody, secret, tolerance = 300) {
  const parts = header.split(",").map((p) => p.split("="));
  const t = Number(parts.find(([k]) => k === "t")?.[1]);
  const signatures = parts.filter(([k]) => k === "v1").map(([, v]) => v);
  if (!t || !signatures.length || Math.abs(Date.now() / 1000 - t) > tolerance) return false;
  const expected = crypto.createHmac("sha256", secret).update(\`\${t}.\`).update(rawBody).digest("hex");
  return signatures.some(
    (s) => s.length === expected.length && crypto.timingSafeEqual(Buffer.from(s), Buffer.from(expected)),
  );
}`,
};

export const DELIVERY = `POST /your/webhook HTTP/1.1
Content-Type: application/json
Numo9-Event-Id: 3f1c9a52-7d0e-4c43-9b8e-2f6a1e0d5b71
Numo9-Event-Type: invoice.revised
Numo9-Delivery-Attempt: 1
Numo9-Signature: t=1793718000,v1=5d2c41f0e9…

{"id":"3f1c9a52-…","type":"invoice.revised","created":"2026-11-02T15:00:00Z",
 "api_version":"1","organisation":{"id":"…"},"data":{"number_display":"101-1","total":"1017.00",…}}`;

export const VERSION_HEADERS = `Numo9-Api-Version: 1
Deprecation: @1830297600
Sunset: Tue, 01 Jun 2027 00:00:00 GMT
Link: <https://app.numo9.ca/developers/changelog>; rel="deprecation"`;
