import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import frCA from "../../../messages/fr-CA.json";
import type { AnswerValue, Assessment } from "./api";
import { ClassificationScreen } from "./ClassificationScreen";
import {
  ASSESSMENT,
  assessment,
  completed,
  GUIDANCE_ANSWER,
  history,
  ORG,
  QUESTIONNAIRE,
  RAVI,
} from "./fixtures";
import { Questionnaire } from "./Questionnaire";

vi.mock("@/files/upload", () => ({
  uploadFile: vi.fn(async (_org: string, file: File) => ({
    kind: "done",
    document: { id: "doc-1", name: file.name },
    duplicate: false,
  })),
}));

/**
 * N-11-T09 — the questionnaire: disclaimer always visible; factors rail with answered / total
 * and the progress bar (its sentence is announced); a factor card with guidance, Yes / No / Not
 * sure and the side each answer points to; an answer saves at once ("Draft saved") and moves the
 * progress; keys 1 / 2 / 3 answer the focused question and Enter opens the next factor (its
 * heading takes the focus); note saved on leaving the field; evidence: attach disabled until
 * answered, upload → attached to the answer; leaning meter: incomplete text, then the suggestion
 * (never a decision) with "Review and decide"; locked assessment read-only; the screen's start
 * panel starts a draft; axe clean; French.
 */
afterEach(() => vi.unstubAllGlobals());

interface Seen {
  puts: { url: string; body: { answer: AnswerValue; note: string } }[];
  posts: { url: string; body: unknown }[];
  deletes: string[];
}

/** A fake classification API keeping the answers of one draft. */
function serve(start: Assessment = assessment(), draft = true) {
  const seen: Seen = { puts: [], posts: [], deletes: [] };
  let current = start;
  const recount = (answers: Assessment["answers"]): Assessment => {
    const factors = QUESTIONNAIRE.factors.map((f) => ({
      code: f.code,
      title: f.title,
      answered: f.questions.filter((q) => answers[q.code]).length,
      total: f.questions.length,
    }));
    const answered = factors.reduce((n, f) => n + f.answered, 0);
    const missing = factors.filter((f) => !f.answered).map((f) => f.code);
    return {
      ...current,
      answers,
      progress: { answered, total: 3, complete: answered === 3, factors },
      suggestion_now: {
        ...current.suggestion_now,
        answered,
        missing_factors: missing,
        contractor_points: answered * 2,
        outcome: missing.length ? "inconclusive" : "contractor_leaning",
      },
    };
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        if (url.includes("/classifications/history"))
          return {
            body: history({
              draft: draft ? { ...current, status: "draft" } : null,
            }),
          };
        if (url.includes("/classifications/guidance")) return { body: GUIDANCE_ANSWER };
        const answer = url.match(/\/answers\/([a-z_]+)(\/evidence)?$/);
        if (answer && answer[2] && method === "POST") {
          seen.posts.push({ url, body: JSON.parse(String(init?.body)) });
          const code = answer[1]!;
          const saved = current.answers[code]!;
          current = {
            ...current,
            answers: { ...current.answers, [code]: { ...saved, evidence: saved.evidence + 1 } },
          };
          return { status: 201, body: { id: "att-1" } };
        }
        if (answer && method === "PUT") {
          const body = JSON.parse(String(init?.body));
          seen.puts.push({ url, body });
          current = recount({
            ...current.answers,
            [answer[1]!]: {
              id: "x",
              answer: body.answer,
              note: body.note,
              evidence: current.answers[answer[1]!]?.evidence ?? 0,
            },
          });
          return { body: current };
        }
        if (answer && method === "DELETE") {
          seen.deletes.push(url);
          const rest = { ...current.answers };
          delete rest[answer[1]!];
          current = recount(rest);
          return { body: current };
        }
        if (url.endsWith("/classifications") && method === "POST") {
          seen.posts.push({ url, body: JSON.parse(String(init?.body)) });
          return { status: 201, body: current };
        }
        if (url.endsWith(`/classifications/${ASSESSMENT}`)) return { body: current };
        return { status: 404, body: {} };
      }),
    ),
  );
  return seen;
}

/** The questionnaire with its assessment kept in state, as the screen does. */
function Harness({ start, onReview }: { start: Assessment; onReview?: () => void }) {
  const [value, setValue] = useState(start);
  return <Questionnaire org={ORG} assessment={value} onChange={setValue} onReview={onReview} />;
}

describe("Questionnaire", () => {
  it("shows the disclaimer, the rail and the first factor with what each answer points to", async () => {
    serve();
    const { container } = renderWithIntl(<Harness start={assessment()} />);
    expect(screen.getByRole("note", { name: "Not legal or tax advice" })).toHaveTextContent(
      "not legal or tax advice",
    );
    const rail = screen.getByRole("navigation", { name: "Factors" });
    expect(
      within(rail).getByRole("button", { name: "Intention, 0 of 2 answered" }),
    ).toHaveAttribute("aria-current", "step");
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "0");
    expect(screen.getByRole("heading", { name: "Factor 1 of 2: Intention" })).toBeVisible();
    const first = screen.getByRole("group", {
      name: "Is there a written agreement that says the worker is self-employed?",
    });
    expect(within(first).getByText("— points to contractor")).toBeVisible();
    expect(within(first).getByText("— points to employee")).toBeVisible();
    expect(within(first).getByRole("button", { name: "Attach evidence" })).toBeDisabled();
    expect(screen.getByText(/Answer at least one question of each factor/)).toBeVisible();
    await expectNoAxeViolations(container);
  });

  it("saves answers at once, by click and by key, and moves to the next factor with Enter", async () => {
    const seen = serve();
    const user = userEvent.setup();
    renderWithIntl(<Harness start={assessment()} />);
    const first = screen.getByRole("group", {
      name: "Is there a written agreement that says the worker is self-employed?",
    });
    await user.click(within(first).getByRole("radio", { name: /Yes/ }));
    await screen.findByText("Draft saved.");
    expect(seen.puts[0]!.url).toContain(
      `/classifications/${ASSESSMENT}/answers/intention_agreement`,
    );
    expect(seen.puts[0]!.body).toEqual({ answer: "yes", note: "" });
    await waitFor(() =>
      expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "1"),
    );
    expect(screen.getByText("Questions answered: 1 of 3.")).toBeVisible();

    const second = screen.getByRole("group", { name: "Does the worker run a business?" });
    within(second).getAllByRole("radio")[0]!.focus();
    fireEvent.keyDown(within(second).getAllByRole("radio")[0]!, { key: "3" });
    await waitFor(() => expect(seen.puts[1]!.body.answer).toBe("not_sure"));
    await waitFor(() =>
      expect(within(second).getByRole("radio", { name: /Not sure/ })).toBeChecked(),
    );

    fireEvent.keyDown(within(second).getByRole("radio", { name: /Not sure/ }), { key: "Enter" });
    const heading = await screen.findByRole("heading", { name: "Factor 2 of 2: Control" });
    expect(heading).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Next factor" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Previous factor" }));
    expect(screen.getByRole("heading", { name: "Factor 1 of 2: Intention" })).toBeVisible();
  });

  it("saves a note on leaving the field, clears an answer and attaches evidence", async () => {
    const seen = serve(completed());
    const user = userEvent.setup();
    renderWithIntl(<Harness start={completed()} />);
    const first = screen.getByRole("group", {
      name: "Is there a written agreement that says the worker is self-employed?",
    });
    expect(within(first).getByText("Evidence (1)")).toBeVisible();
    await user.type(within(first).getByLabelText("Note (optional)"), "Signed 2 Jan");
    await user.tab();
    await waitFor(() =>
      expect(seen.puts.at(-1)!.body).toEqual({ answer: "yes", note: "Signed 2 Jan" }),
    );

    const input = within(first).getByLabelText(/Attach evidence for:/);
    await user.upload(input, new File(["%PDF"], "agreement.pdf", { type: "application/pdf" }));
    await screen.findByText("agreement.pdf attached.");
    expect(seen.posts.at(-1)).toEqual({
      url: expect.stringContaining("/answers/intention_agreement/evidence"),
      body: { document: "doc-1" },
    });
    await waitFor(() => expect(within(first).getByText("Evidence (2)")).toBeVisible());

    const second = screen.getByRole("group", { name: "Does the worker run a business?" });
    await user.click(within(second).getByRole("button", { name: "Clear answer" }));
    await waitFor(() => expect(seen.deletes).toHaveLength(1));
    await waitFor(() =>
      expect(within(second).getByRole("button", { name: "Attach evidence" })).toBeDisabled(),
    );
  });

  it("shows the suggestion once complete — never a decision — and offers Review and decide", async () => {
    serve(completed());
    const onReview = vi.fn();
    const user = userEvent.setup();
    renderWithIntl(<Harness start={completed()} onReview={onReview} />);
    expect(screen.getByText("✓ Contractor-leaning")).toBeVisible();
    expect(screen.getByText("Employee 0 points · Contractor 6 points")).toBeVisible();
    expect(screen.getByText(/A side needs 65% of the points/)).toBeVisible();
    expect(screen.getByText(/not a decision/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Review and decide" }));
    expect(onReview).toHaveBeenCalled();
  });

  it("is read-only once determined", () => {
    serve(completed({ locked: true, status: "determined" }));
    renderWithIntl(<Harness start={completed({ locked: true, status: "determined" })} />);
    expect(screen.getByText(/its answers can't change/)).toBeVisible();
    for (const radio of screen.getAllByRole("radio")) expect(radio).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Attach evidence" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Review and decide" })).toBeNull();
  });

  it("renders in French", () => {
    serve();
    render(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <Harness start={assessment()} />
      </IntlWrapper>,
    );
    expect(screen.getByRole("navigation", { name: "Facteurs" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Facteur suivant" })).toBeVisible();
    expect(screen.getAllByText("— indique un entrepreneur").length).toBeGreaterThan(0);
  });
});

describe("ClassificationScreen", () => {
  it("starts a draft from the start panel, then shows the questionnaire", async () => {
    const seen = serve(assessment(), false);
    const user = userEvent.setup();
    const { container } = renderWithIntl(<ClassificationScreen org={ORG} workerId={RAVI} />);
    expect(
      await screen.findByRole("heading", { name: "Worker classification — Ravi Singh" }),
    ).toBeVisible();
    expect(await screen.findByText(/Answer 3 questions about how Ravi Singh works/)).toBeVisible();
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("button", { name: "Start the questionnaire" }));
    expect(await screen.findByRole("heading", { name: "Factor 1 of 2: Intention" })).toBeVisible();
    expect(seen.posts[0]!.body).toEqual({ worker: RAVI });
  });

  it("opens the open draft directly", async () => {
    serve(completed());
    renderWithIntl(<ClassificationScreen org={ORG} workerId={RAVI} />);
    expect(await screen.findByText("✓ Contractor-leaning")).toBeVisible();
  });
});
