import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { DecoderScreen } from "./DecoderScreen";
import { EftFilePanel } from "./EftFilePanel";
import { eftFileUrl } from "./eftApi";
import { decoded, eftFile, eftSummary, RUN } from "./fixtures";

/**
 * N-06-T10 — step 5 direct-deposit panel (bank selector, summary, create, download link,
 * re-create with a reason, blocking employees, refusals as worded) and the decoder page (rows of
 * a decoded file, problems of a broken one).
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        return handler(url, method, body);
      }),
    ),
  );
  return calls;
}

const URL = eftFileUrl("org-1", RUN);

it("shows the summary, creates the file with the chosen bank and offers the download", async () => {
  const calls = serve((url, method) =>
    method === "POST"
      ? {
          status: 201,
          body: eftSummary({
            file: eftFile({ originator: { id: "o-td", name: "TD payroll" } }),
            created: true,
            next_file_number: 2,
          }),
        }
      : { body: eftSummary() },
  );
  const { container } = renderWithIntl(<EftFilePanel org="org-1" runId={RUN} canGenerate />);
  const panel = await screen.findByRole("region", { name: "Download direct-deposit file" });
  expect(await within(panel).findByText("11 deposits")).toBeInTheDocument();
  expect(within(panel).getByText("Total $15,705.16")).toBeInTheDocument();
  expect(within(panel).getByText("Paid on December 11, 2026")).toBeInTheDocument();
  expect(within(panel).getByText("Omar Haddad — Paid by cheque ($1,490.00)")).toBeInTheDocument();
  const bank = within(panel).getByLabelText("Bank (EFT originator)");
  expect(
    within(bank).getByRole("option", { name: "RBC payroll · originator •••• 2345" }),
  ).toBeInTheDocument();
  await userEvent.selectOptions(bank, "o-td");
  await userEvent.click(within(panel).getByRole("button", { name: "Create direct-deposit file" }));
  const link = await within(panel).findByRole("link", {
    name: "Download PAYROLL-2026-25-20261211-0001.txt",
  });
  expect(link).toHaveAttribute("href", `${URL}/download`);
  expect(link).toHaveAttribute("download", "PAYROLL-2026-25-20261211-0001.txt");
  expect(panel).toHaveTextContent("File 0001 (TD payroll) created on December 9, 2026 by Dana Lee");
  expect(panel).toHaveTextContent(`SHA-256 checksum: ${"9f2c".padEnd(64, "0")}`);
  const post = calls.find((c) => c.method === "POST");
  expect(post?.url).toBe(URL);
  expect(post?.body).toEqual({ originator: "o-td", regenerate: false, reason: "" });
  await expectNoAxeViolations(container);
});

it("re-creates with a reason, and a repeated create says it's the same file", async () => {
  const calls = serve((_url, method, body) => {
    if (method === "POST") {
      const again = (body as { regenerate: boolean }).regenerate;
      return {
        status: again ? 201 : 200,
        body: eftSummary({
          file: eftFile(
            again
              ? { file_creation_number: 2, file_name: "PAYROLL-2026-25-20261211-0002.txt" }
              : {},
          ),
          created: again,
        }),
      };
    }
    return { body: eftSummary({ file: eftFile({ download_count: 1 }), next_file_number: 2 }) };
  });
  renderWithIntl(<EftFilePanel org="org-1" runId={RUN} canGenerate />);
  const panel = await screen.findByRole("region", { name: "Download direct-deposit file" });
  expect(await within(panel).findByText("Downloaded once")).toBeInTheDocument();
  expect(within(panel).getByLabelText("Bank (EFT originator)")).toBeDisabled();
  await userEvent.click(within(panel).getByRole("button", { name: "Create again…" }));
  const confirm = within(panel).getByRole("button", { name: "Create new file" });
  expect(confirm).toBeDisabled();
  expect(panel).toHaveTextContent("The new file takes file creation number 2");
  await userEvent.type(within(panel).getByLabelText(/Why create it again/), "Bank rejected it");
  await userEvent.click(confirm);
  expect(
    await within(panel).findByRole("link", { name: "Download PAYROLL-2026-25-20261211-0002.txt" }),
  ).toBeInTheDocument();
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({
    originator: "o-rbc",
    regenerate: true,
    reason: "Bank rejected it",
  });
});

it("lists who blocks the file and shows the refusal as the API words it", async () => {
  serve((_url, method) =>
    method === "POST"
      ? {
          status: 409,
          body: {
            code: "eft.payroll.bank_not_verified",
            detail:
              "Verify the bank details of Maya Chen, or pay them by cheque, before creating the direct-deposit file.",
            problems: [{ name: "Maya Chen", reason_label: "Bank details not verified" }],
          },
        }
      : {
          body: eftSummary({
            blocking: [
              {
                worker: "w-maya",
                name: "Maya Chen",
                net: "2047.38",
                reason: "bank_unverified",
                reason_label: "Bank details not verified",
              },
            ],
          }),
        },
  );
  renderWithIntl(<EftFilePanel org="org-1" runId={RUN} canGenerate />);
  const panel = await screen.findByRole("region", { name: "Download direct-deposit file" });
  expect(
    await within(panel).findByRole("heading", { name: "Fix before creating the file" }),
  ).toBeInTheDocument();
  expect(
    within(panel).getByText("Maya Chen — Bank details not verified ($2,047.38)"),
  ).toBeInTheDocument();
  await userEvent.click(within(panel).getByRole("button", { name: "Create direct-deposit file" }));
  expect(await within(panel).findByRole("alert")).toHaveTextContent(
    "Verify the bank details of Maya Chen",
  );
});

it("without the permission: create is off with the reason and no download link", async () => {
  serve(() => ({ body: eftSummary({ file: null }) }));
  renderWithIntl(<EftFilePanel org="org-1" runId={RUN} canGenerate={false} />);
  const button = await screen.findByRole("button", { name: "Create direct-deposit file" });
  expect(button).toBeDisabled();
  expect(
    screen.getByText("You don't have permission to create direct-deposit files."),
  ).toBeInTheDocument();
});

it("no originator: explains what to set up", async () => {
  serve(() => ({
    body: eftSummary({ originators: [], originator: null, next_file_number: null }),
  }));
  renderWithIntl(<EftFilePanel org="org-1" runId={RUN} canGenerate />);
  expect(await screen.findByText(/No payroll EFT originator is set up/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Create direct-deposit file" })).toBeDisabled();
});

it("decoder: shows the rows of a decoded file", async () => {
  const calls = serve(() => ({ body: decoded() }));
  const { container } = renderWithIntl(<DecoderScreen org="org-1" />);
  await userEvent.type(screen.getByLabelText("Or paste its contents"), "A000000001MPS0012345");
  await userEvent.click(screen.getByRole("button", { name: "Decode" }));
  expect(
    await screen.findByText("Valid file: 3 records, 1 credit, $2,047.38."),
  ).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Record 2 · C" })).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: "Segment 1 · $2,047.38 · December 11, 2026" }),
  ).toBeInTheDocument();
  const payee = container.querySelector('[data-field="payee_name"]') as HTMLElement;
  expect(payee).toHaveTextContent("105–134");
  expect(payee).toHaveTextContent("Maya Chen");
  expect(calls[calls.length - 1]?.url).toBe("/api/v1/o/org-1/eft/decode");
  await expectNoAxeViolations(container);
});

it("decoder: lists the problems of a broken file", async () => {
  serve(() => ({
    body: decoded({
      valid: false,
      records: [],
      problems: [
        { record: 3, field: "credit_value", message: "is 1, the records add up to 204738" },
      ],
    }),
  }));
  renderWithIntl(<DecoderScreen org="org-1" />);
  await userEvent.type(screen.getByLabelText("Or paste its contents"), "bad");
  await userEvent.click(screen.getByRole("button", { name: "Decode" }));
  await waitFor(() => expect(screen.getByText("1 problem found.")).toBeInTheDocument());
  expect(
    screen.getByText("Record 3, credit_value: is 1, the records add up to 204738"),
  ).toBeInTheDocument();
});
