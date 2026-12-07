import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { DevelopersScreen } from "./DevelopersScreen";

/**
 * W-01-T28 — Settings › Developers, flow F7: create an API key with the scope picker grouped by
 * product (Payroll out of the package is disabled), the key is revealed once with a curl quick
 * start, revoking needs the typed name; add a webhook endpoint, send a test event, the delivery
 * log shows 200 and redeliver keeps the event id; the request log lists calls.
 */
const ORG = "1b7c3e2a-4f1d-4c3b-9a8e-2d6f0e1a5b77";
const SCOPES = [
  {
    product: "accounting",
    product_name: "Accounting",
    in_package: true,
    scopes: [
      { name: "accounting:read", label: "Accounting — read", description: "Read", access: "read" },
      {
        name: "accounting:write",
        label: "Accounting — write",
        description: "Write",
        access: "write",
      },
    ],
  },
  {
    product: "payroll",
    product_name: "Payroll",
    in_package: false,
    scopes: [
      { name: "payroll:read", label: "Payroll — read", description: "Pay runs", access: "read" },
    ],
  },
];
const KEY = {
  id: "k1",
  name: "ERP sync",
  prefix: "n9_live_Ab3dE5fG…",
  scopes: ["accounting:read"],
  mode: "live",
  active: true,
  created_at: "2026-12-06T10:00:00Z",
  created_by: { id: "u1", name: "Dana Lee" },
  last_used_at: null,
  expires_at: null,
  revoked_at: null,
};
const ENDPOINT = {
  id: "w1",
  url: "https://erp.example.com/hooks",
  description: "",
  events: ["invoice.revised"],
  status: "active",
  failure_count: 0,
  failing_since: null,
  last_success_at: null,
  disabled_at: null,
  disabled_reason: "",
  rotating_until: null,
  created_at: "2026-12-06T10:00:00Z",
};
const DELIVERY = {
  id: "d1",
  event_id: "e-123",
  event_type: "webhook.test",
  attempt: 1,
  status: "succeeded",
  manual: true,
  scheduled_at: "2026-12-06T10:01:00Z",
  attempted_at: "2026-12-06T10:01:00Z",
  status_code: 200,
  latency_ms: 84,
  error: "",
  request_body: '{"id":"e-123","type":"webhook.test"}',
  response_excerpt: "ok",
};

function serve() {
  const state = { keys: [] as unknown[], endpoints: [] as unknown[], deliveries: [] as unknown[] };
  const calls: { url: string; method: string; body: unknown }[] = [];
  const fetcher = vi.fn(
    serveJson((url, init) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ url, method, body });
      const path = url.replace(`/api/v1/o/${ORG}/developers`, "");
      if (path === "/scopes") return { body: { results: SCOPES } };
      if (path === "/keys" && method === "POST") {
        state.keys = [KEY];
        return { status: 201, body: { ...KEY, key: "n9_live_Ab3dE5fG_secretvalue" } };
      }
      if (path === "/keys") return { body: { results: state.keys } };
      if (path === "/keys/k1/revoke") {
        if (body.confirm !== "ERP sync")
          return { status: 400, body: { confirm: ["Type the name exactly to confirm."] } };
        state.keys = [{ ...KEY, active: false }];
        return { body: { ...KEY, active: false } };
      }
      if (path === "/oauth-apps") return { body: { results: [] } };
      if (path === "/webhook-events")
        return {
          body: {
            results: [
              { type: "invoice.revised", label: "Invoice revised", description: "A new revision" },
              { type: "invoice.posted", label: "Invoice posted", description: "Approved" },
            ],
          },
        };
      if (path === "/webhooks" && method === "POST") {
        state.endpoints = [ENDPOINT];
        return { status: 201, body: { ...ENDPOINT, secret: "whsec_abc" } };
      }
      if (path === "/webhooks") return { body: { results: state.endpoints } };
      if (path === "/webhooks/w1/test") {
        state.deliveries = [DELIVERY];
        return { body: DELIVERY };
      }
      if (path === "/webhooks/w1/deliveries") return { body: { results: state.deliveries } };
      if (path === "/webhooks/w1/deliveries/d1") return { body: DELIVERY };
      if (path === "/webhooks/w1/deliveries/d1/redeliver") {
        const again = { ...DELIVERY, id: "d2", attempt: 2 };
        state.deliveries = [again, DELIVERY];
        return { body: again };
      }
      if (path.startsWith("/request-log"))
        return {
          body: {
            results: [
              {
                id: "r1",
                created_at: "2026-12-06T10:02:00Z",
                credential_kind: "api_key",
                credential_id: "k1",
                credential_name: "ERP sync",
                method: "GET",
                path: "/api/public/v1/invoices",
                status_code: 200,
                latency_ms: 41,
                request_id: "req-1",
              },
            ],
            has_more: false,
            next_before: null,
          },
        };
      return { status: 404, body: {} };
    }),
  );
  vi.stubGlobal("fetch", fetcher);
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe("DevelopersScreen (W-01-T28, flow F7)", () => {
  it("creates a key with product scopes, reveals it once and revokes with the typed name", async () => {
    const calls = serve();
    const user = userEvent.setup();
    const { container } = renderWithIntl(<DevelopersScreen org={ORG} />);
    await screen.findByText("No API keys yet. Create one to call the API from your own scripts.");
    await user.click(screen.getByRole("button", { name: "Create API key" }));
    await user.type(screen.getByLabelText("Name"), "ERP sync");
    const picker = container.querySelector("[data-scope-picker]") as HTMLElement;
    await waitFor(() => expect(within(picker).getByText("Accounting")).toBeInTheDocument());
    expect(within(picker).getByRole("checkbox", { name: /Payroll — read/ })).toBeDisabled();
    expect(within(picker).getByText(/Not in your package/)).toBeInTheDocument();
    await user.click(within(picker).getByRole("checkbox", { name: /Accounting — read/ }));
    await user.click(screen.getByRole("button", { name: "Create key" }));

    const reveal = await screen.findByText("Copy your key now");
    expect(reveal).toBeInTheDocument();
    expect(screen.getByText("n9_live_Ab3dE5fG_secretvalue")).toBeInTheDocument();
    expect(container.querySelector("[data-quick-start]")?.textContent).toContain(
      "/api/public/v1/organisation",
    );
    expect(calls.find((c) => c.method === "POST" && c.url.endsWith("/keys"))?.body).toEqual({
      name: "ERP sync",
      scopes: ["accounting:read"],
    });
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByText("n9_live_Ab3dE5fG_secretvalue")).not.toBeInTheDocument();
    expect(await screen.findByText("n9_live_Ab3dE5fG…")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Revoke" }));
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Revoke" });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByLabelText("Type ERP sync"), "ERP sync");
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    expect(await screen.findByText("Revoked")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("adds an endpoint, sends a test event, shows 200 in the delivery log and redelivers", async () => {
    const calls = serve();
    const user = userEvent.setup();
    renderWithIntl(<DevelopersScreen org={ORG} />);
    await user.click(screen.getByRole("tab", { name: "Webhooks" }));
    await user.click(await screen.findByRole("button", { name: "Add endpoint" }));
    await user.clear(screen.getByLabelText("Endpoint URL (HTTPS)"));
    await user.type(screen.getByLabelText("Endpoint URL (HTTPS)"), "https://erp.example.com/hooks");
    await user.click(await screen.findByRole("checkbox", { name: /Invoice revised/ }));
    await user.click(screen.getAllByRole("button", { name: "Add endpoint" }).at(-1) as HTMLElement);
    expect(await screen.findByText("whsec_abc")).toBeInTheDocument();
    await screen.findByText("https://erp.example.com/hooks");

    await user.click(screen.getByRole("button", { name: "Send test event" }));
    expect(await screen.findByText("Test event sent: 200")).toBeInTheDocument();
    const log = await waitFor(() => {
      const table = document.querySelector("[data-delivery-log]") as HTMLElement;
      expect(table).not.toBeNull();
      return table;
    });
    expect(within(log).getByText("Delivered · 200")).toBeInTheDocument();

    await user.click(within(log).getByRole("button", { name: "Details" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/Event ID e-123/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Close" }));

    await user.click(within(log).getByRole("button", { name: "Redeliver" }));
    await waitFor(() => expect(document.querySelectorAll("[data-delivery-status]").length).toBe(2));
    expect(calls.some((c) => c.url.endsWith("/deliveries/d1/redeliver"))).toBe(true);
  });

  it("lists the request log", async () => {
    serve();
    const user = userEvent.setup();
    renderWithIntl(<DevelopersScreen org={ORG} />);
    await user.click(screen.getByRole("tab", { name: "Request log" }));
    expect(await screen.findByText("GET /api/public/v1/invoices")).toBeInTheDocument();
    expect(screen.getByText("req-1")).toBeInTheDocument();
  });
});
