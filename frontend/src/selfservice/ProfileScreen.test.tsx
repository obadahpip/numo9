import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import { me, meFr, ORG } from "./fixtures";
import { ProfileScreen, type Profile } from "./ProfileScreen";

vi.mock("@/files/upload", async (actual) => ({
  ...(await actual<typeof import("@/files/upload")>()),
  sendToBucket: vi.fn(async () => 204),
}));

/**
 * M-06-T05 (screen) — the profile: address and emergency contact saved at once (PATCH, server
 * errors under the field); direct deposit masked, the change with the void cheque upload sent to
 * HR; the TD1 change; when they apply (next pay run date) and whether HR approves first; your
 * changes with statuses and the rejection reason; never a full bank number; axe; French.
 */
afterEach(() => vi.unstubAllGlobals());

function profile(over: Partial<Profile> = {}): Profile {
  return {
    legal_name: "Maya Chen",
    sin: "*** *** 286",
    phone: "+14165550101",
    address: {
      line1: "120 Front St W",
      line2: "",
      city: "Toronto",
      province: "ON",
      postal_code: "M5J 2L7",
    },
    emergency_contact: { name: "", relationship: "", phone: "" },
    province_of_employment: "ON",
    direct_deposit: { account: "•••• 4521", status: "verified", pending: null },
    td1: {
      tax_year: 2026,
      forms: [
        {
          id: "f1",
          jurisdiction: "FED",
          tax_year: 2026,
          total_claim_amount: "16452.00",
          claim_code: "1",
        },
      ],
    },
    approvals: { bank: true, td1: true },
    next_effective: "2026-12-12",
    changes: [
      {
        id: "c1",
        kind: "td1",
        status: "rejected",
        values: {},
        effective_from: "2026-11-28",
        rejection_reason: "Amount too low",
      },
    ],
    ...over,
  };
}

type Call = { url: string; method: string; body: unknown };

function serve(
  who = me(),
  answer: (call: Call) => { status?: number; body: unknown } | null = () => null,
) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const call = {
          url,
          method: init?.method ?? "GET",
          body: init?.body ? JSON.parse(String(init.body)) : null,
        };
        calls.push(call);
        const special = answer(call);
        if (special) return special;
        if (url.endsWith(`/api/v1/o/${ORG}/me`)) return { body: who };
        if (url.endsWith("/me/profile")) return { body: profile() };
        if (url.endsWith("/me/uploads"))
          return {
            status: 201,
            body: {
              document: { id: "doc-1", name: "void.pdf" },
              upload: { url: "https://bucket.example/", fields: {} },
            },
          };
        if (url.endsWith("/uploads/doc-1/finalize"))
          return { body: { id: "doc-1", name: "void.pdf" } };
        if (url.endsWith("/me/profile/changes"))
          return {
            status: 201,
            body: {
              id: "c2",
              kind: "bank",
              status: "pending",
              values: {},
              effective_from: "2026-12-12",
              rejection_reason: "",
            },
          };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

describe("Self-service ProfileScreen", () => {
  it("shows your details, masked, with when changes apply", async () => {
    serve();
    const { container } = renderWithIntl(<ProfileScreen org={ORG} />);
    expect(await screen.findByRole("heading", { name: "My profile" })).toBeInTheDocument();
    expect(screen.getByText("SIN *** *** 286")).toBeInTheDocument();
    expect(screen.getByText("•••• 4521 · verified")).toBeInTheDocument();
    expect(screen.getByText("Federal 2026: 16452.00 (claim code 1)")).toBeInTheDocument();
    expect(screen.getAllByText(/HR checks the change first/)[0]).toHaveTextContent("(12 Dec 2026)");
    const rejected = container.querySelector("[data-change='rejected']") as HTMLElement;
    expect(rejected).toHaveTextContent("TD1 · ✕ Rejected · from 28 Nov 2026");
    expect(rejected).toHaveTextContent("Reason: Amount too low");
    await expectNoAxeViolations(container);
  });

  it("saves the emergency contact at once and shows server errors under the field", async () => {
    const calls = serve(me(), (call) =>
      call.method === "PATCH" && (call.body as Record<string, string>).postal_code === "V6B 1A1"
        ? { status: 400, body: { postal_code: ["This postal code isn't in Ontario."] } }
        : null,
    );
    const user = userEvent.setup();
    renderWithIntl(<ProfileScreen org={ORG} />);
    const section = await screen.findByRole("region", { name: "Emergency contact" });
    await user.type(within(section).getByLabelText("Name"), "Wei Chen");
    await user.click(within(section).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    const patch = calls.find((c) => c.method === "PATCH")!;
    expect(patch.body).toMatchObject({ emergency_contact_name: "Wei Chen", city: "Toronto" });
    expect(await screen.findByText(/Saved. The change is recorded/)).toBeInTheDocument();
    const postal = screen.getByLabelText("Postal code");
    await user.clear(postal);
    await user.type(postal, "V6B 1A1");
    await user.click(within(section).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("This postal code isn't in Ontario.")).toBeInTheDocument();
  });

  it("sends a direct-deposit change with the void cheque to HR", async () => {
    const calls = serve();
    const user = userEvent.setup();
    renderWithIntl(<ProfileScreen org={ORG} />);
    const section = await screen.findByRole("region", { name: "Direct deposit" });
    await user.type(within(section).getByLabelText("Institution (3 digits)"), "004");
    await user.type(within(section).getByLabelText("Transit (5 digits)"), "12345");
    await user.type(within(section).getByLabelText("Account (7–12 digits)"), "1234567730");
    const file = within(section).getByLabelText("Void cheque or bank letter (photo or PDF)");
    fireEvent.change(file, {
      target: { files: [new File(["pdf"], "void.pdf", { type: "application/pdf" })] },
    });
    expect(
      await screen.findByText("void.pdf uploaded and checked for viruses."),
    ).toBeInTheDocument();
    await user.click(within(section).getByRole("button", { name: "Send to HR for approval" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/me/profile/changes"))).toBe(
        true,
      ),
    );
    const sent = calls.find((c) => c.url.endsWith("/me/profile/changes"))!;
    expect(sent.body).toEqual({
      kind: "bank",
      institution: "004",
      transit: "12345",
      account: "1234567730",
      document: "doc-1",
    });
    expect(
      await screen.findByText("Sent to HR. You'll be told when it's decided."),
    ).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("1234567730"); // the form is cleared
  });

  it("sends a TD1 change", async () => {
    const calls = serve();
    const user = userEvent.setup();
    renderWithIntl(<ProfileScreen org={ORG} />);
    const section = await screen.findByRole("region", { name: "Tax credits (TD1)" });
    await user.selectOptions(within(section).getByLabelText("Form"), "ON");
    await user.type(within(section).getByLabelText("Total claim amount (line 13)"), "13500");
    await user.click(within(section).getByRole("button", { name: "Send to HR for approval" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/me/profile/changes"))).toBe(true),
    );
    expect(calls.find((c) => c.url.endsWith("/me/profile/changes"))!.body).toEqual({
      kind: "td1",
      jurisdiction: "ON",
      tax_year: 2026,
      total_claim_amount: "13500",
    });
  });

  it("reads in French", async () => {
    serve(meFr());
    renderWithIntl(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <ProfileScreen org={ORG} />
      </IntlWrapper>,
    );
    expect(await screen.findByRole("heading", { name: "Mon profil" })).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Personne à joindre en cas d’urgence" }),
    ).toBeInTheDocument();
  });
});
