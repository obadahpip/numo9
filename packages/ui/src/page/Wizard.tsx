"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";

import { Button } from "../primitives/Button";
import { cn } from "../primitives/cn";

/**
 * Multi-step wizard (Z-02-T03): employee onboarding, pay runs, tax preparation, organisation
 * setup, data migration, period close.
 *
 * - **Stepper** — completed (✓, can go back), current (`aria-current="step"`), upcoming (not
 *   reachable until the steps before it are complete). Below 768 px it collapses to "Step 2 of
 *   5 · Hours" with a progress bar, so it never scrolls sideways.
 * - **WizardPage** — the stepper, the current step's content and a footer with Back / Next (or
 *   the final action). The caller owns the step state and the entered values, so going back never
 *   loses what was typed. Moving between steps sends focus to the step's heading.
 *
 * No user-visible text of its own: labels arrive through props.
 */

export interface WizardStep {
  id: string;
  label: string;
  /** Optional one-line hint under the label (wide screens only). */
  hint?: string;
}

export interface StepperProps {
  steps: WizardStep[];
  /** Index of the current step. */
  current: number;
  /** Highest step index the person may open (completed steps + current). Default `current`. */
  reachable?: number;
  onStepSelect?: (index: number) => void;
  labels: {
    /** Accessible name of the step list ("Pay run steps"). */
    list: string;
    /** "Step {current} of {total}" with `{current}`/`{total}` already filled by the caller. */
    position: string;
    /** Screen-reader suffix of a completed step ("completed"). */
    completed: string;
  };
  className?: string;
}

export function Stepper({
  steps,
  current,
  reachable = current,
  onStepSelect,
  labels,
  className,
}: StepperProps) {
  const progress = steps.length > 1 ? (current / (steps.length - 1)) * 100 : 100;
  return (
    <nav aria-label={labels.list} data-component="stepper" className={className}>
      {/* Phones and tablets: position + current label + progress bar. */}
      <div className="md:hidden">
        <p className="text-sm">
          <span className="text-fg-muted">{labels.position}</span>
          <span aria-hidden="true" className="text-fg-subtle">
            {" · "}
          </span>
          <span className="font-medium text-fg">{steps[current]?.label}</span>
        </p>
        <div aria-hidden="true" className="mt-2 h-1 overflow-hidden rounded-full bg-surface-muted">
          <div
            className="h-full rounded-full bg-surface-accent transition-[width] duration-[var(--n9-motion-duration-slow)]"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>
      <ol className="hidden items-start gap-2 md:flex">
        {steps.map((step, index) => {
          const done = index < current;
          const active = index === current;
          const canOpen = Boolean(onStepSelect) && index <= reachable && !active;
          const marker = (
            <span
              aria-hidden="true"
              className={cn(
                "inline-flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold tabular-nums",
                done && "bg-surface-inverse text-fg-inverse",
                active && "bg-surface-accent text-fg-on-accent",
                !done && !active && "border border-border-strong text-fg-subtle",
              )}
            >
              {done ? "✓" : index + 1}
            </span>
          );
          const text = (
            <span className="flex min-w-0 flex-col text-start">
              <span
                className={cn(
                  "truncate text-sm",
                  active ? "font-semibold text-fg" : done ? "text-fg" : "text-fg-muted",
                )}
              >
                {step.label}
                {done ? <span className="sr-only"> ({labels.completed})</span> : null}
              </span>
              {step.hint ? (
                <span className="truncate text-xs text-fg-subtle max-lg:hidden">{step.hint}</span>
              ) : null}
            </span>
          );
          return (
            <li
              key={step.id}
              data-step={step.id}
              data-state={done ? "complete" : active ? "current" : "upcoming"}
              aria-current={active ? "step" : undefined}
              className="flex min-w-0 flex-1 items-start gap-2"
            >
              {canOpen ? (
                <button
                  type="button"
                  onClick={() => onStepSelect?.(index)}
                  className="flex min-w-0 items-start gap-2 rounded-md text-start hover:[&_span]:text-fg"
                >
                  {marker}
                  {text}
                </button>
              ) : (
                <span className="flex min-w-0 items-start gap-2">
                  {marker}
                  {text}
                </span>
              )}
              {index < steps.length - 1 ? (
                <span
                  aria-hidden="true"
                  className={cn("mt-3 h-px min-w-4 flex-1", done ? "bg-fg" : "bg-border")}
                />
              ) : null}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

export interface WizardPageProps extends StepperProps {
  /** Heading of the current step (focused when the step changes). */
  stepTitle: ReactNode;
  stepDescription?: ReactNode;
  children: ReactNode;
  onBack?: () => void;
  onNext: () => void;
  /** The step's action is running (validation request, posting): Next shows a spinner. */
  busy?: boolean;
  /** Next is not available yet (required answers missing); say why in the step itself. */
  nextDisabled?: boolean;
  footerLabels: {
    back: string;
    /** "Next" on every step but the last; the final action ("Approve pay run") on the last. */
    next: string;
  };
  /** Extra footer content on the start side (Save draft, Cancel). */
  footerExtra?: ReactNode;
}

export function WizardPage({
  stepTitle,
  stepDescription,
  children,
  onBack,
  onNext,
  busy = false,
  nextDisabled = false,
  footerLabels,
  footerExtra,
  ...stepper
}: WizardPageProps) {
  const heading = useRef<HTMLHeadingElement>(null);
  const headingId = useId();
  const first = useRef(true);
  useEffect(() => {
    // Not on the first render: focus moves only when the person changes step.
    if (first.current) {
      first.current = false;
      return;
    }
    heading.current?.focus();
  }, [stepper.current]);

  return (
    <div data-component="wizard" className="flex flex-col gap-6">
      <Stepper {...stepper} />
      <section aria-labelledby={headingId} className="min-w-0">
        <h2
          ref={heading}
          id={headingId}
          tabIndex={-1}
          className="text-lg font-semibold tracking-tight text-fg outline-none"
        >
          {stepTitle}
        </h2>
        {stepDescription ? (
          <p className="mt-1 max-w-3xl text-sm text-fg-muted">{stepDescription}</p>
        ) : null}
        <div className="mt-4">{children}</div>
      </section>
      <div
        data-wizard-footer=""
        className="sticky bottom-0 -mx-4 flex flex-wrap items-center gap-2 border-t border-border bg-surface/95 px-4 py-3 backdrop-blur-sm md:-mx-6 md:px-6 lg:-mx-8 lg:px-8 pb-[max(0.75rem,env(safe-area-inset-bottom))]"
      >
        {footerExtra}
        <div className="ms-auto flex items-center gap-2">
          {onBack && stepper.current > 0 ? (
            <Button variant="secondary" onClick={onBack} disabled={busy}>
              {footerLabels.back}
            </Button>
          ) : null}
          <Button variant="primary" onClick={onNext} loading={busy} disabled={nextDisabled}>
            {footerLabels.next}
          </Button>
        </div>
      </div>
    </div>
  );
}
