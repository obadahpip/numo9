"use client";

/**
 * First-login tour of self-service (M-06-T11, wireframe m06-502 frame 3): four steps — welcome,
 * your pay, time off, claims / time / profile — in the design-system Dialog (focus trapped and
 * returned, Esc closes = skip), the step announced politely ("Step 2 of 4"), Skip tour / Back /
 * Next / Done with 44 px+ targets. Finishing or skipping calls `POST …/me/tour`: the tour isn't
 * shown again for this person in this organisation (remembered on the server, so on every device).
 */
import { Button, Dialog } from "@numo9/ui";
import { useState } from "react";

import { apiRequest } from "@/auth/client";
import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import { meBase } from "./api";
import { stm } from "./tourMessages";

const STEPS: { title: MessageDescriptor; body: MessageDescriptor }[] = [
  { title: stm.welcomeTitle, body: stm.welcomeBody },
  { title: stm.payTitle, body: stm.payBody },
  { title: stm.leaveTitle, body: stm.leaveBody },
  { title: stm.claimsTitle, body: stm.claimsBody },
];

export function tourDone(org: string) {
  return apiRequest<{ tour_completed: boolean }>(`${meBase(org)}/tour`, { method: "POST" });
}

export function OnboardingTour({
  org,
  organisation,
  onDone,
}: Readonly<{ org: string; organisation: string; onDone: () => void }>) {
  const fm = useFormatMessage();
  const [step, setStep] = useState(0);
  const [open, setOpen] = useState(true);
  const last = step === STEPS.length - 1;
  const current = STEPS[step]!;

  const finish = () => {
    setOpen(false);
    onDone();
    void tourDone(org);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => (next ? setOpen(true) : finish())}
      title={fm(current.title, { organisation })}
      closeLabel={fm(stm.close)}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={finish} className="min-h-11" data-tour-skip="">
            {fm(stm.skip)}
          </Button>
          {step > 0 ? (
            <Button variant="secondary" onClick={() => setStep(step - 1)} className="min-h-11">
              {fm(stm.back)}
            </Button>
          ) : null}
          <Button
            variant="primary"
            onClick={() => (last ? finish() : setStep(step + 1))}
            className="min-h-11"
            data-tour-next=""
          >
            {fm(last ? stm.done : stm.next)}
          </Button>
        </>
      }
    >
      <div data-tour-step={step + 1}>
        <p role="status" aria-live="polite" className="text-xs font-semibold text-fg-muted">
          {fm(stm.step, { current: step + 1, total: STEPS.length })}
        </p>
        <p className="mt-2 text-sm">{fm(current.body)}</p>
        <p aria-hidden="true" className="mt-4 flex gap-2">
          {STEPS.map((item, index) => (
            <span
              key={item.title.id}
              className={`size-2 rounded-full ${index === step ? "bg-fg" : "bg-border-strong"}`}
            />
          ))}
        </p>
      </div>
    </Dialog>
  );
}
