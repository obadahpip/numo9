import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { EngagementTemplate } from "./api";
import { segments, serialise } from "./chips";
import { TemplateEditor } from "./TemplateEditor";

/**
 * K-06-T10 — the engagement template editor: placeholders as chips (never `{{ … }}`), Insert at
 * the end of the text, an unknown placeholder as a red chip with its banner (Publish disabled),
 * Save sends the stored text, Numo9's wording read-only with "Edit as a practice version",
 * the review status, the preview for this organisation.
 */
const BODY =
  "## Compilation engagement report\n\nTo the management of {{ legal_name }}\n\n{{ practice_name }}";

const tpl = (over: Partial<EngagementTemplate>): EngagementTemplate => ({
  id: "numo9-1",
  type: "compilation",
  type_label: "Compilation engagement report (CSRS 4200)",
  scope: "numo9",
  practice: null,
  language: "en-ca",
  version: 1,
  label: "Numo9 v1",
  name: "Compilation engagement report (CSRS 4200)",
  body: BODY,
  status: "published",
  review_status: "pending_client_review",
  based_on: null,
  in_use: true,
  placeholders: { used: ["legal_name", "practice_name"], unknown: [] },
  published_at: null,
  updated_at: null,
  ...over,
});

const DRAFT = tpl({
  id: "draft-1",
  scope: "practice",
  practice: { id: "p1", name: "North Star CPA" },
  status: "draft",
  review_status: "",
  in_use: false,
  body: BODY + "\nOffice: {{ practice_city }}",
});

const PLACEHOLDERS = [
  { name: "legal_name", label: "Legal name", value: "Refined Interiors Inc." },
  { name: "practice_name", label: "Practice name", value: "North Star CPA" },
  { name: "report_date", label: "Report date", value: "5 December 2026" },
];

function serve(list: EngagementTemplate[]) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : null;
        calls.push({ url, method, body });
        if (url.endsWith("/placeholders")) return { body: { placeholders: PLACEHOLDERS } };
        if (url.endsWith("/preview"))
          return {
            body: {
              blocks: [
                { type: "heading", text: "Compilation engagement report" },
                { type: "paragraph", text: "To the management of Refined Interiors Inc." },
              ],
              unknown: [],
              missing: ["signing_accountant"],
            },
          };
        if (url.endsWith("/engagement-templates") && method === "POST")
          return { status: 201, body: DRAFT };
        if (method === "PUT") return { body: { ...DRAFT, body: (body as { body: string }).body } };
        return { body: { results: list } };
      }),
    ),
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

it("shows chips, never the stored syntax; Numo9's wording is read-only with its review status", async () => {
  const calls = serve([tpl({}), DRAFT]);
  renderWithIntl(<TemplateEditor org="acme" />);
  const text = await screen.findByRole("textbox", { name: "Text" });
  await waitFor(() => expect(text.querySelectorAll("[data-placeholder]").length).toBe(2));
  expect(text.textContent).not.toContain("{{");
  expect(text).toHaveTextContent("To the management of Legal name");
  expect(text).toHaveAttribute("contenteditable", "false");
  expect(screen.getByText("Numo9 wording · pending client review")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Insert Legal name" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Edit as a practice version" }));
  await waitFor(() =>
    expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/engagement-templates"))).toBe(
      true,
    ),
  );
  expect(calls.find((c) => c.method === "POST")!.body).toEqual({ base: "numo9-1" });
});

it("a practice draft: unknown placeholder flagged, insert a chip, save the stored text", async () => {
  const calls = serve([DRAFT]);
  renderWithIntl(<TemplateEditor org="acme" />);
  const text = await screen.findByRole("textbox", { name: "Text" });
  await waitFor(() => expect(text.querySelector('[data-known="false"]')).not.toBeNull());
  expect(text.querySelector('[data-known="false"]')).toHaveTextContent("practice_city");
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Unknown placeholder “practice_city” on line 6",
  );
  expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
  text.querySelector('[data-known="false"]')!.remove();
  text.dispatchEvent(new Event("input", { bubbles: true }));
  await userEvent.click(screen.getByRole("button", { name: "Insert Report date" }));
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByRole("button", { name: "Publish" })).toBeEnabled();
  await userEvent.click(screen.getByRole("button", { name: "Save draft" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
  const saved = calls.find((c) => c.method === "PUT")!.body as { body: string };
  expect(saved.body).toBe(BODY + "\nOffice:  {{ report_date }}");
});

it("preview renders for this organisation and names missing values", async () => {
  serve([DRAFT]);
  renderWithIntl(<TemplateEditor org="acme" />);
  await screen.findByRole("textbox", { name: "Text" });
  await userEvent.click(screen.getByRole("button", { name: "Preview" }));
  const preview = await screen.findByRole("region", { name: "Preview for this organisation" });
  expect(
    within(preview).getByText("To the management of Refined Interiors Inc."),
  ).toBeInTheDocument();
  expect(within(preview).getByText("No value for: signing_accountant")).toBeInTheDocument();
});

it("segments() and serialise() round-trip the stored text", () => {
  expect(segments("To {{ legal_name }}, {{x}}.")).toEqual([
    { text: "To " },
    { placeholder: "legal_name" },
    { text: ", " },
    { placeholder: "x" },
    { text: "." },
  ]);
  const root = document.createElement("div");
  root.innerHTML =
    '<div>To <span data-placeholder="legal_name">Legal name</span>.</div><div><br></div><div>End</div>';
  expect(serialise(root)).toBe("To {{ legal_name }}.\n\nEnd");
});
