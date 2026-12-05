import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import { insertAt } from "./api";
import { GROUPS, OFFER, OFFER_FR, ORG, REFERENCE } from "./fixtures";
import { TemplateEditor } from "./TemplateEditor";

/**
 * M-05-T08 — the template editor: the preview updates on typing (debounced POST of the draft,
 * the answer shown in the sandboxed frame); the merge picker inserts a tag at the cursor; tag
 * problems from the server block saving; Save PATCHes the draft and shows the new version;
 * switching templates; insertAt; accessibility.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  method: string;
  url: string;
  body: Record<string, unknown> | undefined;
}

function serve(
  problems: (body: string) => { tag: string; code: string; message: string }[] = () => [],
) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const call: Call = {
          method: init?.method ?? "GET",
          url,
          body: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined,
        };
        calls.push(call);
        if (url.endsWith("/templates")) return { body: { results: [OFFER, REFERENCE] } };
        if (url.endsWith("/fields")) return { body: { groups: GROUPS } };
        if (url.endsWith("/templates/preview")) {
          const body = String(call.body?.body ?? "");
          return {
            body: {
              html: `<html><body><p>${body.replace("{{ worker.first_name }}", "Maya")}</p></body></html>`,
              problems: problems(body),
              missing: [],
            },
          };
        }
        if (call.method === "PATCH")
          return { body: { ...OFFER, ...call.body, version: OFFER.version + 1 } };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

const previews = (calls: Call[]) => calls.filter((c) => c.url.endsWith("/templates/preview"));

test("the preview updates on typing", async () => {
  const calls = serve();
  renderWithIntl(<TemplateEditor org={ORG} />);
  const body = await screen.findByLabelText("Letter body");
  await waitFor(() => expect(previews(calls)).toHaveLength(1));
  const frame = screen.getByTitle("Letter preview");
  await waitFor(() => expect(frame.getAttribute("srcdoc")).toContain("Dear Maya,"));
  fireEvent.change(body, { target: { value: "Hello {{ worker.first_name }}, welcome!" } });
  await waitFor(() => expect(frame.getAttribute("srcdoc")).toContain("Hello Maya, welcome!"));
  const last = previews(calls).at(-1)!;
  expect(last.body).toMatchObject({
    body: "Hello {{ worker.first_name }}, welcome!",
    language: "en-ca",
    name: "Employment offer",
  });
  expect(screen.getByText(/Unsaved changes/)).toBeInTheDocument();
});

test("the merge picker inserts the tag at the cursor", async () => {
  serve();
  renderWithIntl(<TemplateEditor org={ORG} />);
  const body = (await screen.findByLabelText("Letter body")) as HTMLTextAreaElement;
  const at = OFFER.body.indexOf(" .") + 1;
  body.focus();
  body.setSelectionRange(at, at);
  await userEvent.click(screen.getByRole("button", { name: "Insert Salary — Annual salary" }));
  expect(body.value).toBe(
    "Dear {{ worker.first_name }},\n\nYour salary will be {{ salary.annual }}.",
  );
  expect(document.activeElement).toBe(body);
  expect(body.selectionStart).toBe(at + "{{ salary.annual }}".length);
  // the filter narrows the fields
  await userEvent.type(screen.getByRole("searchbox", { name: "Search fields" }), "legal");
  expect(screen.queryByRole("button", { name: /Annual salary/ })).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Insert Employee — Full legal name" }),
  ).toBeInTheDocument();
});

test("tag problems block saving; Save sends the draft and shows the new version", async () => {
  const calls = serve((body) =>
    body.includes("worker.sin")
      ? [
          {
            tag: "worker.sin",
            code: "hrdocs.merge.forbidden",
            message: "{{ worker.sin }} can't be used.",
          },
        ]
      : [],
  );
  renderWithIntl(<TemplateEditor org={ORG} />);
  const body = await screen.findByLabelText("Letter body");
  const save = screen.getByRole("button", { name: "Save (Ctrl+S)" });
  expect(save).toBeDisabled();
  fireEvent.change(body, { target: { value: "SIN {{ worker.sin }}" } });
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Fix before saving:{{ worker.sin }} can't be used.",
  );
  expect(save).toBeDisabled();
  fireEvent.change(body, { target: { value: "Dear {{ worker.first_name }}, thanks." } });
  await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
  await userEvent.click(save);
  const patch = calls.find((c) => c.method === "PATCH")!;
  expect(patch.url).toContain(`/hr-documents/templates/${OFFER.id}`);
  expect(patch.body).toEqual({
    name: "Employment offer",
    subject: OFFER.subject,
    body: "Dear {{ worker.first_name }}, thanks.",
  });
  expect(await screen.findByText("Saved as version 4.")).toBeInTheDocument();
  expect(screen.getByText(/Version 4/)).toBeInTheDocument();
});

test("switching templates loads the other draft", async () => {
  serve();
  renderWithIntl(<TemplateEditor org={ORG} />);
  await screen.findByLabelText("Letter body");
  await userEvent.click(screen.getByRole("button", { name: /Reference letter/ }));
  expect(screen.getByLabelText("Letter body")).toHaveValue("To whom it may concern,");
  expect(screen.getByRole("button", { name: /Reference letter/ })).toHaveAttribute(
    "aria-current",
    "true",
  );
});

test("insertAt replaces the selection and returns the caret", () => {
  expect(insertAt("Hello world", "{{ x.y }}", 6, 11)).toEqual({
    text: "Hello {{ x.y }}",
    caret: 15,
  });
  expect(insertAt("abc", "T", 99)).toEqual({ text: "abcT", caret: 4 });
});

test("no axe violations", async () => {
  serve();
  const { container } = renderWithIntl(<TemplateEditor org={ORG} />);
  await screen.findByLabelText("Letter body");
  const frame = screen.getByTitle("Letter preview");
  await waitFor(() => expect(frame.getAttribute("srcdoc")).toContain("<p>"));
  expect(frame).toHaveAttribute("sandbox", "");
  // axe-core can't enter a sandboxed srcdoc frame in jsdom: the frame (titled) is checked above.
  frame.remove();
  await expectNoAxeViolations(container);
});

test("an unwritten French slot says the English text is used meanwhile", async () => {
  serve();
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        if (url.endsWith("/templates")) return { body: { results: [OFFER, OFFER_FR] } };
        if (url.endsWith("/fields")) return { body: { groups: GROUPS } };
        return { body: { html: "<p></p>", problems: [], missing: [] } };
      }),
    ),
  );
  renderWithIntl(<TemplateEditor org={ORG} />);
  await screen.findByLabelText("Letter body");
  expect(screen.queryByRole("note")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /Offre d’emploi/ }));
  expect(screen.getByRole("note")).toHaveTextContent(
    "this French version isn't written yet. Letters for French-speaking employees use the English text",
  );
  expect(screen.getByRole("button", { name: /Offre d’emploi/ })).toHaveTextContent(
    "French (Canada) · Built-in",
  );
  fireEvent.change(screen.getByLabelText("Letter body"), { target: { value: "Bonjour" } });
  expect(screen.queryByRole("note")).not.toBeInTheDocument();
});
