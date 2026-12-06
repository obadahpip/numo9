"use client";

import { Badge, Button } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { uploadFile } from "@/files/upload";
import { useFormatMessage } from "@/i18n";

import {
  ANSWERS,
  classificationApi,
  type AnswerValue,
  type Assessment,
  type Question,
} from "./api";
import { cqm } from "./messages";

export interface QuestionnaireProps {
  org: string;
  assessment: Assessment;
  /** A save answered with the assessment as it now stands. */
  onChange: (next: Assessment) => void;
  /** Every factor has an answer and the person asks to decide (the determination, N-11-T10). */
  onReview?: () => void;
}

const KEY_ANSWERS: Record<string, AnswerValue> = { "1": "yes", "2": "no", "3": "not_sure" };

/**
 * The classification questionnaire (N-11-T09, wireframe n11-460): the disclaimer, a rail of the
 * six factors with answered / total and a progress bar (its sentence is also a live region), one
 * factor card at a time with plain-language guidance (and the Québec Civil Code note for QC
 * workers), Yes / No / Not sure per question with the side each answer points to, an optional
 * note and evidence files per answer (A-06 upload, virus-scanned), and the leaning meter — the
 * points so far, the suggestion once every factor has an answer, never a decision. Every answer
 * saves at once ("Draft saved"). Keys: 1 / 2 / 3 answer the focused question, Enter goes to the
 * next factor.
 */
export function Questionnaire({ org, assessment, onChange, onReview }: QuestionnaireProps) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const factors = assessment.questionnaire.factors;
  const firstOpen = Math.max(
    0,
    assessment.progress.factors.findIndex((f) => f.answered < f.total),
  );
  const [index, setIndex] = useState(firstOpen);
  const [status, setStatus] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  const factor = factors[index] ??
    factors[0] ?? { code: "", title: "", guidance: "", quebec_note: "", questions: [] };
  const progress = assessment.progress;
  const suggestion = assessment.suggestion_now;
  const percent = progress.total ? Math.round((progress.answered / progress.total) * 100) : 0;
  const locked = assessment.locked;

  useEffect(() => {
    if (moved.current) heading.current?.focus();
  }, [index]);

  const go = (next: number) => {
    if (next < 0 || next >= factors.length) return;
    moved.current = true;
    setIndex(next);
  };

  const save = async (question: Question, value: AnswerValue, note?: string) => {
    if (locked) return;
    const current = assessment.answers[question.code];
    const result = await classificationApi.answer(
      org,
      assessment.id,
      question.code,
      value,
      note ?? current?.note ?? "",
    );
    if (result.status === 200) {
      onChange(result.body);
      setStatus(fm(cqm.saved));
    } else setStatus(fm(cqm.saveFailed));
  };

  const clear = async (question: Question) => {
    const result = await classificationApi.clear(org, assessment.id, question.code);
    if (result.status === 200) {
      onChange(result.body);
      setStatus(fm(cqm.saved));
    } else setStatus(fm(cqm.saveFailed));
  };

  const attach = async (question: Question, file: File) => {
    setStatus(fm(cqm.uploading, { name: file.name }));
    const state = await uploadFile(org, file, () => undefined);
    if (state.kind !== "done") {
      setStatus(fm(cqm.attachFailed, { name: file.name }));
      return;
    }
    const linked = await classificationApi.attach(
      org,
      assessment.id,
      question.code,
      state.document.id,
    );
    if (linked.status !== 201 && linked.status !== 200) {
      setStatus(fm(cqm.attachFailed, { name: file.name }));
      return;
    }
    const fresh = await classificationApi.get(org, assessment.id);
    if (fresh.status === 200) onChange(fresh.body);
    setStatus(fm(cqm.attached, { name: file.name }));
  };

  const onCardKey = (event: KeyboardEvent<HTMLElement>) => {
    const target = event.target as HTMLElement;
    if (target.tagName === "TEXTAREA" || (target as HTMLInputElement).type === "text") return;
    if (event.key === "Enter" && target.tagName !== "BUTTON") {
      event.preventDefault();
      go(index + 1);
    }
  };

  return (
    <div className="flex flex-col gap-5" data-classification-questionnaire={assessment.id}>
      <section
        role="note"
        aria-label={fm(cqm.disclaimer)}
        className="rounded-md border border-border-strong bg-surface-muted p-3 text-sm text-fg"
      >
        {assessment.guidance.disclaimer_short}
      </section>
      {locked ? (
        <p className="rounded-md border border-border p-3 text-sm text-fg">{fm(cqm.locked)}</p>
      ) : null}
      <div className="grid gap-5 md:grid-cols-[16rem_1fr_16rem]">
        <nav aria-label={fm(cqm.factors)} className="flex flex-col gap-3">
          <p className="text-sm text-fg-muted">
            {fm(cqm.setVersion, {
              name: assessment.questionnaire.name,
              version: assessment.questionnaire.version,
            })}
          </p>
          <ol className="flex flex-col gap-1">
            {factors.map((item, position) => {
              const counts = progress.factors.find((f) => f.code === item.code);
              const answered = counts?.answered ?? 0;
              const total = counts?.total ?? item.questions.length;
              return (
                <li key={item.code}>
                  <button
                    type="button"
                    className={`flex min-h-11 w-full items-center justify-between rounded-md px-3 text-left text-sm ${
                      position === index ? "bg-surface-muted font-semibold text-fg" : "text-fg"
                    }`}
                    aria-current={position === index ? "step" : undefined}
                    aria-label={fm(cqm.factorDone, { title: item.title, answered, total })}
                    onClick={() => go(position)}
                    data-factor={item.code}
                  >
                    <span>
                      {fm(cqm.factorItem, {
                        state: answered === total ? "done" : answered ? "partial" : "none",
                        title: item.title,
                      })}
                    </span>
                    <span className="text-fg-muted">
                      {fm(cqm.factorProgress, { answered, total })}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
          <div
            role="progressbar"
            aria-label={fm(cqm.progress, { answered: progress.answered, total: progress.total })}
            aria-valuemin={0}
            aria-valuemax={progress.total}
            aria-valuenow={progress.answered}
            className="h-2 w-full overflow-hidden rounded-full bg-surface-muted"
          >
            <div className="h-full bg-surface-inverse" style={{ width: `${percent}%` }} />
          </div>
          <p className="text-sm text-fg" aria-live="polite">
            {fm(cqm.progress, { answered: progress.answered, total: progress.total })}
          </p>
          <p role="status" aria-live="polite" className="text-sm text-fg-muted">
            {status}
          </p>
        </nav>

        <section
          aria-labelledby="classification-factor-heading"
          className="flex flex-col gap-4"
          onKeyDown={onCardKey}
        >
          <h2
            id="classification-factor-heading"
            ref={heading}
            tabIndex={-1}
            className="text-lg font-semibold text-fg"
          >
            {fm(cqm.factorHeading, {
              position: index + 1,
              count: factors.length,
              title: factor.title,
            })}
          </h2>
          <p className="text-sm text-fg">{factor.guidance}</p>
          {factor.quebec_note ? (
            <p className="rounded-md border border-border p-3 text-sm text-fg">
              <strong>{fm(cqm.quebec)}</strong> {factor.quebec_note}
            </p>
          ) : null}
          {factor.questions.map((question) => (
            <QuestionBlock
              key={question.code}
              question={question}
              saved={assessment.answers[question.code]}
              locked={locked}
              onAnswer={(value, note) => void save(question, value, note)}
              onClear={() => void clear(question)}
              onAttach={(file) => void attach(question, file)}
            />
          ))}
          <p className="text-xs text-fg-muted">{fm(cqm.keys)}</p>
          <div className="flex flex-wrap justify-between gap-2">
            <Button
              size="sm"
              variant="secondary"
              onClick={() => go(index - 1)}
              disabled={index === 0}
            >
              {fm(cqm.previous)}
            </Button>
            {index < factors.length - 1 ? (
              <Button size="sm" variant="primary" onClick={() => go(index + 1)}>
                {fm(cqm.next)}
              </Button>
            ) : null}
          </div>
        </section>

        <aside aria-labelledby="classification-meter" className="flex flex-col gap-2">
          <h2 id="classification-meter" className="text-base font-semibold text-fg">
            {fm(cqm.meter)}
          </h2>
          <p className="text-sm text-fg">
            {fm(cqm.points, {
              employee: suggestion.employee_points,
              contractor: suggestion.contractor_points,
            })}
          </p>
          <p className="text-xs text-fg-muted">
            {fm(cqm.threshold, {
              percent: new Intl.NumberFormat(locale, { style: "percent" }).format(
                Number(suggestion.threshold),
              ),
            })}
          </p>
          {progress.complete || suggestion.missing_factors.length === 0 ? (
            <>
              <Badge tone={suggestion.outcome === "inconclusive" ? "warning" : "info"}>
                {fm(cqm.outcome, { outcome: suggestion.outcome })}
              </Badge>
              <p className="text-sm text-fg">{assessment.guidance.outcomes[suggestion.outcome]}</p>
              <p className="text-xs text-fg-muted">{assessment.guidance.suggestion_not_decision}</p>
              {onReview && !locked ? (
                <Button size="sm" variant="primary" onClick={onReview}>
                  {fm(cqm.review)}
                </Button>
              ) : null}
            </>
          ) : (
            <p className="text-sm text-fg-muted">{assessment.guidance.incomplete}</p>
          )}
        </aside>
      </div>
    </div>
  );
}

function QuestionBlock({
  question,
  saved,
  locked,
  onAnswer,
  onClear,
  onAttach,
}: {
  question: Question;
  saved: Assessment["answers"][string] | undefined;
  locked: boolean;
  onAnswer: (value: AnswerValue, note?: string) => void;
  onClear: () => void;
  onAttach: (file: File) => void;
}) {
  const fm = useFormatMessage();
  const id = useId();
  const file = useRef<HTMLInputElement>(null);
  const [note, setNote] = useState(saved?.note ?? "");
  useEffect(() => setNote(saved?.note ?? ""), [saved?.note]);

  const onKey = (event: KeyboardEvent<HTMLFieldSetElement>) => {
    const target = event.target as HTMLElement;
    if (target.tagName === "TEXTAREA") return;
    const value = KEY_ANSWERS[event.key];
    if (value && !locked) {
      event.preventDefault();
      onAnswer(value);
    }
  };

  return (
    <fieldset
      className="flex flex-col gap-2 rounded-md border border-border p-3"
      onKeyDown={onKey}
      data-question={question.code}
      aria-describedby={question.help ? `${id}-help` : undefined}
    >
      <legend className="px-1 text-sm font-semibold text-fg">{question.text}</legend>
      {question.help ? (
        <p id={`${id}-help`} className="text-xs text-fg-muted">
          {question.help}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-4">
        {ANSWERS.map((value) => {
          const side = value === "not_sure" ? undefined : question.points_to[value];
          return (
            <label key={value} className="flex min-h-11 items-center gap-2 text-sm text-fg">
              <input
                type="radio"
                name={`${id}-answer`}
                value={value}
                checked={saved?.answer === value}
                disabled={locked}
                onChange={() => onAnswer(value)}
              />
              <span>{fm(cqm.answer, { answer: value })}</span>
              {side ? (
                <span className="text-xs text-fg-muted">{fm(cqm.pointsTo, { side })}</span>
              ) : null}
            </label>
          );
        })}
      </div>
      {saved ? (
        <div className="flex flex-col gap-2">
          <label htmlFor={`${id}-note`} className="text-xs text-fg-muted">
            {fm(cqm.note)}
          </label>
          <textarea
            id={`${id}-note`}
            rows={2}
            className="rounded-md border border-border-strong bg-surface p-2 text-sm text-fg"
            value={note}
            disabled={locked}
            onChange={(event) => setNote(event.target.value)}
            onBlur={() => {
              if (note !== saved.note) onAnswer(saved.answer, note);
            }}
          />
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className="text-fg-muted">{fm(cqm.evidence, { count: saved?.evidence ?? 0 })}</span>
        {!locked ? (
          <>
            <input
              ref={file}
              type="file"
              className="sr-only"
              aria-label={fm(cqm.attachFor, { question: question.text })}
              disabled={!saved}
              onChange={(event) => {
                const picked = event.target.files?.[0];
                if (picked) onAttach(picked);
                event.target.value = "";
              }}
            />
            <Button
              size="sm"
              variant="secondary"
              disabled={!saved}
              title={saved ? undefined : fm(cqm.attachNeedsAnswer)}
              onClick={() => file.current?.click()}
            >
              {fm(cqm.attach)}
            </Button>
            {saved ? (
              <Button size="sm" variant="ghost" onClick={onClear}>
                {fm(cqm.clear)}
              </Button>
            ) : null}
          </>
        ) : null}
      </div>
    </fieldset>
  );
}
