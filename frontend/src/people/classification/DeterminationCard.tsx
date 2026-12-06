"use client";

import { Badge, Button, formatDate } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

import type { AppLocale } from "@/i18n/locales";
import { useFormatMessage } from "@/i18n";

import { classificationApi, type Assessment, type FieldErrors, type Outcome } from "./api";
import { cdm, cqm } from "./messages";

export interface DeterminationCardProps {
  org: string;
  assessment: Assessment;
  /** The day the form proposes (today). */
  today: string;
  onCancel: () => void;
  /** Saved: the assessment as determined. */
  onDetermined: (next: Assessment) => void;
}

/**
 * The determination card (N-11-T10, wireframe n11-461): the suggestion (chip with icon + word,
 * factor-set version, answered, points per side, threshold) and the "why" list; the person's
 * decision — Employee / Contractor, effective date, required reason — with the plan's treatment
 * microcopy for the choice, the year-to-date note, an amber "Review" when the choice differs from
 * the suggestion (allowed: the reason is kept), the disclaimer repeated, Cancel / Confirm. The
 * server enforces the rules (date not before hire or the latest determination, complete answers);
 * its refusals show next to the fields.
 */
export function DeterminationCard({
  org,
  assessment,
  today,
  onCancel,
  onDetermined,
}: DeterminationCardProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const id = useId();
  const suggestion = assessment.suggestion_now;
  const leaning: Outcome | null =
    suggestion.outcome === "contractor_leaning"
      ? "contractor"
      : suggestion.outcome === "employee_leaning"
        ? "employee"
        : null;
  const [outcome, setOutcome] = useState<Outcome | null>(leaning);
  const [effective, setEffective] = useState(today);
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [summary, setSummary] = useState("");
  const [saving, setSaving] = useState(false);
  const differs = outcome !== null && outcome !== leaning;
  const counted = suggestion.why.filter((line) => line.kind === "answer");
  const others = suggestion.why.filter((line) => line.kind !== "answer");

  const confirm = async () => {
    if (!outcome) return;
    if (!reason.trim()) {
      setErrors({ reason: [fm(cdm.reasonRequired)] });
      setSummary(fm(cdm.failed));
      return;
    }
    setSaving(true);
    const result = await classificationApi.determine(org, assessment.id, {
      determination: outcome,
      effective_from: effective,
      reason,
    });
    setSaving(false);
    if (result.status === 200) {
      setErrors({});
      setSummary("");
      onDetermined(result.body as Assessment);
    } else if (result.status === 400) {
      setErrors(result.body as FieldErrors);
      setSummary(fm(cdm.failed));
    } else setSummary(result.status === 403 ? fm(cdm.forbidden) : fm(cdm.failed));
  };

  const fieldError = (field: string) =>
    errors[field]?.length ? (
      <p id={`${id}-${field}-error`} className="text-sm text-fg-danger">
        {errors[field]?.join(" ")}
      </p>
    ) : null;

  return (
    <section
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-4 rounded-md border border-border p-4"
      data-determination-card={assessment.id}
    >
      <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
        {fm(cdm.title)}
      </h2>
      <div className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold text-fg">{fm(cdm.suggestion)}</h3>
        <span>
          <Badge tone={suggestion.outcome === "inconclusive" ? "warning" : "info"}>
            {fm(cqm.outcome, { outcome: suggestion.outcome })}
          </Badge>
        </span>
        <p className="text-xs text-fg-muted">
          {fm(cdm.suggestionMeta, {
            version: assessment.questionnaire.version,
            answered: suggestion.answered,
            total: suggestion.total,
            employee: suggestion.employee_points,
            contractor: suggestion.contractor_points,
            percent: new Intl.NumberFormat(locale, { style: "percent" }).format(
              Number(suggestion.threshold),
            ),
          })}
        </p>
        <h3 className="text-sm font-semibold text-fg">{fm(cdm.why)}</h3>
        <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-fg">
          {counted.map((line) => (
            <li key={`${line.factor}-${line.question}`} className="flex flex-wrap gap-x-1">
              <span>{line.text}</span>
              <span className="text-fg-muted">
                {fm(cdm.whySide, { side: line.side, points: line.points })}
              </span>
            </li>
          ))}
          {others.map((line) => (
            <li key={`${line.kind}-${line.factor}-${line.question}`} className="text-fg-muted">
              {line.text}
            </li>
          ))}
        </ul>
        <p className="text-xs text-fg-muted">{assessment.guidance.suggestion_not_decision}</p>
      </div>

      <p role="alert" className="text-sm text-fg-danger">
        {summary}
      </p>

      <fieldset
        className="flex flex-col gap-2"
        aria-describedby={errors.determination ? `${id}-determination-error` : undefined}
      >
        <legend className="text-sm font-semibold text-fg">{fm(cdm.decision)}</legend>
        <div className="flex gap-4">
          {(["employee", "contractor"] as const).map((value) => (
            <label key={value} className="flex min-h-11 items-center gap-2 text-sm text-fg">
              <input
                type="radio"
                name={`${id}-outcome`}
                value={value}
                checked={outcome === value}
                onChange={() => setOutcome(value)}
              />
              {fm(cdm.outcome, { outcome: value })}
            </label>
          ))}
        </div>
        {fieldError("determination")}
      </fieldset>
      {outcome ? (
        <p className="rounded-md bg-surface-muted p-3 text-sm text-fg" data-treatment={outcome}>
          {assessment.guidance.treatments[outcome]}
        </p>
      ) : null}
      {differs ? (
        <p className="rounded-md border border-border-strong p-3 text-sm text-fg" data-differs="">
          <Badge tone="warning">{fm(cdm.differs)}</Badge>
        </p>
      ) : null}

      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-effective`} className="text-sm font-semibold text-fg">
          {fm(cdm.effective)}
        </label>
        <input
          id={`${id}-effective`}
          type="date"
          className="min-h-11 w-48 rounded-md border border-border-strong bg-surface px-2 text-sm"
          value={effective}
          onChange={(event) => setEffective(event.target.value)}
          aria-invalid={errors.effective_from ? true : undefined}
          aria-describedby={`${id}-effective-help${errors.effective_from ? ` ${id}-effective_from-error` : ""}`}
        />
        <p id={`${id}-effective-help`} className="text-xs text-fg-muted">
          {fm(cdm.effectiveHelp)} {formatDate(effective || today, { locale })}
        </p>
        {fieldError("effective_from")}
      </div>

      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-reason`} className="text-sm font-semibold text-fg">
          {fm(cdm.reason)}
        </label>
        <textarea
          id={`${id}-reason`}
          rows={3}
          required
          className="rounded-md border border-border-strong bg-surface p-2 text-sm text-fg"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          aria-invalid={errors.reason ? true : undefined}
          aria-describedby={errors.reason ? `${id}-reason-error` : undefined}
        />
        {fieldError("reason")}
      </div>
      {fieldError("answers")}

      <p className="text-xs text-fg-muted">{assessment.guidance.ytd_kept}</p>
      <p className="text-xs text-fg-muted">{assessment.guidance.disclaimer_short}</p>
      <div className="flex justify-end gap-2">
        <Button size="sm" variant="secondary" onClick={onCancel}>
          {fm(cdm.cancel)}
        </Button>
        <Button
          size="sm"
          variant="primary"
          onClick={() => void confirm()}
          disabled={!outcome || saving}
        >
          {saving ? fm(cdm.confirming) : fm(cdm.confirm)}
        </Button>
      </div>
    </section>
  );
}
