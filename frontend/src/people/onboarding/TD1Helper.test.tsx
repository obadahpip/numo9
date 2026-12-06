import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import frCA from "../../../messages/fr-CA.json";
import type { TD1Answer } from "./api";
import { ORG, td1Answer, td1Claim, WORKER_ID } from "./fixtures";
import { asAmount, cents, TD1Helper } from "./TD1Helper";

vi.mock("@/files/upload", () => ({
  uploadFile: vi.fn(async (_org: string, file: File) => ({
    kind: "done",
    document: { id: "doc-9", name: file.name },
    duplicate: false,
  })),
}));

/**
 * M-04-T12 — the TD1 helper: line-by-line guidance; acceptance **total computes; code shown** —
 * the total claim amount adds the lines as they are typed (cents) and the claim code of that
 * total comes from the live preview (E when exempt, 0 with more than one employer, "not available"
 * without tables); the basic personal amount proposed from the edition; save sends the lines and
 * flags and announces the code; server refusals shown; signed copy uploaded once saved; the "TD1
 * missing" warning; read-only; amounts parsed in English and French; axe clean; French.
 */
afterEach(() => vi.unstubAllGlobals());

/** The preview's claim-code rule of the fixture edition (federal BPA 16,452 = code 1). */
function codeFor(total: number, exempt: boolean): string {
  if (exempt) return "E";
  if (total === 0) return "0";
  if (total <= 16452) return "1";
  if (total <= 18000) return "2";
  if (total <= 21000) return "3";
  return "X";
}

interface Seen {
  previews: { jurisdiction: string; total_claim_amount: string; exempt: boolean }[];
  captures: Record<string, unknown>[];
  attached: unknown[];
}

function serve(answer: TD1Answer = td1Answer(), refuse = false) {
  const seen: Seen = { previews: [], captures: [], attached: [] };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.includes("/people/td1?")) return { body: answer };
        if (url.endsWith("/people/td1/preview")) {
          const body = JSON.parse(String(init?.body));
          seen.previews.push(body);
          if (!answer.edition)
            return { body: { code: "", tc: null, from_table: false, edition: null, reason: "x" } };
          return {
            body: {
              code: codeFor(Number(body.total_claim_amount), body.exempt),
              tc: body.total_claim_amount,
              from_table: true,
              edition: answer.edition,
              reason: "",
            },
          };
        }
        if (url.endsWith("/people/td1") && init?.method === "POST") {
          const body = JSON.parse(String(init.body));
          seen.captures.push(body);
          if (refuse)
            return {
              status: 400,
              body: { jurisdiction: ["TD1AB is for AB, where the worker isn't employed in 2026."] },
            };
          return {
            status: 201,
            body: td1Claim({
              total_claim_amount: body.total_claim_amount,
              claim_code: codeFor(Number(body.total_claim_amount), body.exempt),
            }),
          };
        }
        if (url.includes("/signed-forms") && init?.method === "POST") {
          seen.attached.push(JSON.parse(String(init.body)));
          return { status: 201, body: td1Claim() };
        }
        return { status: 404, body: {} };
      }),
    ),
  );
  return seen;
}

describe("amount helpers", () => {
  it("parses English and French amounts to cents", () => {
    expect(cents("16,452.00")).toBe(1645200);
    expect(cents("16 452,50")).toBe(1645250);
    expect(cents("$3000")).toBe(300000);
    expect(cents("")).toBe(0);
    expect(cents("abc")).toBe(0);
    expect(asAmount(1645250)).toBe("16452.50");
  });
});

describe("TD1Helper", () => {
  it("guides each line and computes the total and claim code as you type", async () => {
    const seen = serve();
    const user = userEvent.setup();
    const { container } = renderWithIntl(<TD1Helper org={ORG} workerId={WORKER_ID} year={2026} />);
    const federal = await screen.findByRole("region", { name: "TD1 2026" });
    expect(screen.getByText(/Maya Chen has no 2026 TD1 or TD1ON/)).toBeVisible();
    expect(
      screen.getByText("Claim codes from the payroll tables: T4127 January 2026."),
    ).toBeVisible();
    const bpa = within(federal).getByLabelText("Line 1 — Basic personal amount");
    expect(bpa).toHaveValue("16452.00"); // proposed from the edition
    expect(bpa).toHaveAccessibleDescription("Everyone resident in Canada can claim it.");
    expect(within(federal).getByText("Total claim amount: $16,452.00")).toBeVisible();
    await waitFor(() => expect(within(federal).getByText("Claim code 1")).toBeVisible());

    await user.type(
      within(federal).getByLabelText("Line 5 — Tuition (full-time and part-time)"),
      "3000",
    );
    expect(within(federal).getByText("Total claim amount: $19,452.00")).toBeVisible();
    await waitFor(() => expect(within(federal).getByText("Claim code 3")).toBeVisible());
    expect(seen.previews.at(-1)).toEqual({
      jurisdiction: "FED",
      tax_year: 2026,
      total_claim_amount: "19452.00",
      exempt: false,
    });

    await user.click(within(federal).getByLabelText(/Total income less than the total claim/));
    await waitFor(() =>
      expect(
        within(federal).getByText("Claim code E (exempt: no income tax deducted)"),
      ).toBeVisible(),
    );
    await user.click(within(federal).getByLabelText(/Total income less than the total claim/));
    await user.click(within(federal).getByLabelText(/More than one employer or payer/));
    expect(within(federal).getByText("Total claim amount: $0.00")).toBeVisible();
    expect(bpa).toBeDisabled();
    await waitFor(() => expect(within(federal).getByText("Claim code 0")).toBeVisible());

    const ontario = screen.getByRole("region", { name: "TD1ON 2026" });
    expect(within(ontario).getByLabelText("Other credits on the form")).toBeInTheDocument();
    expect(within(ontario).getByLabelText("Line 1 — Basic personal amount")).toHaveValue(
      "12989.00",
    );
    expect(within(ontario).queryByLabelText("Additional tax per pay")).toBeNull();
    await expectNoAxeViolations(container);
  });

  it("saves the form with its lines and flags, then uploads the signed copy", async () => {
    const seen = serve();
    const user = userEvent.setup();
    renderWithIntl(<TD1Helper org={ORG} workerId={WORKER_ID} year={2026} />);
    const federal = await screen.findByRole("region", { name: "TD1 2026" });
    expect(within(federal).getByRole("button", { name: "Upload the signed TD1" })).toBeDisabled();
    await user.type(within(federal).getByLabelText("Line 3 — Age amount"), "548");
    const extra = within(federal).getByLabelText("Additional tax per pay");
    await user.clear(extra);
    await user.type(extra, "25");
    await user.click(within(federal).getByRole("button", { name: "Save TD1" }));
    await waitFor(() => expect(seen.captures).toHaveLength(1));
    expect(seen.captures[0]).toEqual({
      worker: WORKER_ID,
      jurisdiction: "FED",
      tax_year: 2026,
      total_claim_amount: "17000.00",
      lines: { basic_personal: "16452.00", age: "548.00" },
      additional_tax: "25.00",
      multiple_employers: false,
      non_resident: false,
      exempt: false,
      prescribed_zone: false,
      signed_on: null,
    });
    expect(await screen.findByText("TD1 saved: total $17,000.00, claim code 2.")).toBeVisible();
  });

  it("uploads a signed copy of a form on file and shows server refusals", async () => {
    const onFile = td1Answer({
      claims: [td1Claim({ lines: { basic_personal: "16452.00" } })],
      missing: ["TD1ON"],
      missing_message:
        "Maya Chen has no 2026 TD1ON. The basic personal amount is used until one is entered.",
    });
    onFile.forms[0]!.on_file = true;
    const seen = serve(onFile, true);
    const user = userEvent.setup();
    renderWithIntl(<TD1Helper org={ORG} workerId={WORKER_ID} year={2026} />);
    const federal = await screen.findByRole("region", { name: "TD1 2026" });
    expect(within(federal).getByText("✓ On file")).toBeVisible();
    await user.upload(
      within(federal).getByLabelText("Upload the signed TD1"),
      new File(["%PDF"], "TD1 signed.pdf", { type: "application/pdf" }),
    );
    expect(await screen.findByText("TD1 signed.pdf attached to TD1.")).toBeVisible();
    expect(seen.attached).toEqual([{ document: "doc-9" }]);
    const ontario = screen.getByRole("region", { name: "TD1ON 2026" });
    await user.click(within(ontario).getByRole("button", { name: "Save TD1ON" }));
    expect(await screen.findByText(/TD1ON couldn't be saved: TD1AB is for AB/)).toBeVisible();
  });

  it("says when no tables are loaded and is read-only without edit access", async () => {
    serve(td1Answer({ edition: null }));
    renderWithIntl(<TD1Helper org={ORG} workerId={WORKER_ID} year={2026} canEdit={false} />);
    const federal = await screen.findByRole("region", { name: "TD1 2026" });
    expect(screen.getByText(/No payroll tables for this year yet/)).toBeVisible();
    await waitFor(() =>
      expect(within(federal).getByText("Claim code: not available yet")).toBeVisible(),
    );
    expect(screen.getByText(/changing them needs HR access/)).toBeVisible();
    expect(within(federal).queryByRole("button", { name: "Save TD1" })).toBeNull();
    expect(within(federal).getByLabelText("Line 1 — Basic personal amount")).toBeDisabled();
  });

  it("renders in French", async () => {
    serve();
    render(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <TD1Helper org={ORG} workerId={WORKER_ID} year={2026} />
      </IntlWrapper>,
    );
    const federal = await screen.findByRole("region", { name: "TD1 2026" });
    expect(within(federal).getByText(/Montant total de la demande : 16\s452,00\s\$/)).toBeVisible();
    await waitFor(() => expect(within(federal).getByText("Code de demande 1")).toBeVisible());
  });
});
