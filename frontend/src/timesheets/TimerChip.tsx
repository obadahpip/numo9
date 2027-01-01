"use client";

/**
 * Timer chip (J-02-T09) in the top bar of every organisation page. Idle: "Start timer" opens a
 * dialog (project, task, notes, billable; open projects only). Running: the project and the
 * elapsed time, ticking every second from the **server's** start time — the timer lives on the
 * server (a draft entry with `timer_started_at`), so a reload, another tab or another device
 * shows the same timer. Stop keeps the time as a draft entry; a timer that ran past midnight or
 * 10 hours asks first: split at midnight, adjust the time, or keep it on the start day (the 24-hour
 * day still applies). Starting a timer while one runs stops the first (the API does). Other
 * screens hear `numo9:timer-changed` to refresh (the week grid).
 */
import { Button, Checkbox, ClockIcon, Dialog, Input, RadioGroup } from "@numo9/ui";
import { useCallback, useEffect, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { browserTimeZone, refusalMessage, timeApi, type Options, type TimerState } from "./api";
import { formatElapsed, formatMinutes, parseDuration } from "./duration";
import { timerMessages as xm, tm } from "./messages";

export const TIMER_EVENT = "numo9:timer-changed";
const OVERNIGHT_SECONDS = 10 * 3600;

function announce() {
  window.dispatchEvent(new Event(TIMER_EVENT));
}

export function TimerChip({ org }: { org: string }) {
  const fm = useFormatMessage();
  const [timer, setTimer] = useState<TimerState | null>(null);
  const [ready, setReady] = useState(false);
  const [allowed, setAllowed] = useState(true);
  const [now, setNow] = useState(() => Date.now());
  const fetchedAt = useRef(Date.now());
  const [starting, setStarting] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [options, setOptions] = useState<Options | null>(null);
  const [project, setProject] = useState("");
  const [task, setTask] = useState("");
  const [notes, setNotes] = useState("");
  const [billable, setBillable] = useState(true);
  const [choice, setChoice] = useState<"split" | "adjust" | "keep">("split");
  const [adjusted, setAdjusted] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    const result = await timeApi.timer(org);
    if (result.status === 200 && result.body && "timer" in result.body) {
      fetchedAt.current = Date.now();
      setTimer(result.body.timer);
      setReady(true);
    } else if (result.status === 402 || result.status === 403) {
      setAllowed(false);
    }
  }, [org]);

  useEffect(() => {
    void load();
    const refresh = () => void load();
    window.addEventListener(TIMER_EVENT, refresh);
    return () => window.removeEventListener(TIMER_EVENT, refresh);
  }, [load]);

  useEffect(() => {
    if (!timer) return;
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(tick);
  }, [timer]);

  useEffect(() => {
    if (!starting || options) return;
    void timeApi.options(org).then((result) => {
      if (result.status === 200 && Array.isArray(result.body?.projects)) setOptions(result.body);
    });
  }, [starting, options, org]);

  if (!allowed || !ready) return null;

  const elapsed = timer
    ? timer.elapsed_seconds + Math.max(0, Math.floor((now - fetchedAt.current) / 1000))
    : 0;
  const chosen = options?.projects.find((p) => p.id === project);

  const start = async () => {
    if (!chosen) return;
    setError(null);
    const result = await timeApi.startTimer(org, {
      project: chosen.id,
      task: task || null,
      billable,
      notes,
      time_zone: browserTimeZone(),
    });
    if (result.status === 201) {
      fetchedAt.current = Date.now();
      setTimer(result.body.timer);
      setStarting(false);
      setNotes("");
      announce();
    } else {
      setError(refusalMessage(result.body));
    }
  };

  const stop = async (body: { minutes?: number; split?: boolean } = {}) => {
    if (!timer) return;
    setError(null);
    const result = await timeApi.stopTimer(org, body);
    if (result.status === 200) {
      const minutes = result.body.entries.reduce((n, e) => n + (e.minutes ?? 0), 0);
      setMessage(fm(xm.stopped, { hours: formatMinutes(minutes), project: timer.project.code }));
      setTimer(null);
      setStopping(false);
      announce();
    } else {
      setError(refusalMessage(result.body));
    }
  };

  const onStop = () => {
    if (timer && (timer.overnight || timer.days.length > 1 || elapsed >= OVERNIGHT_SECONDS)) {
      setChoice("split");
      setAdjusted("");
      setStopping(true);
    } else {
      void stop();
    }
  };

  const confirmStop = () => {
    if (choice === "split") void stop({ split: true });
    else if (choice === "keep") void stop();
    else {
      const minutes = parseDuration(adjusted);
      if (minutes === null || minutes <= 0) setError(fm(tm.badDuration));
      else void stop({ minutes });
    }
  };

  const daysText = (timer?.days ?? [])
    .map((d) => `${d.date.slice(5)} ${formatMinutes(d.minutes)}`)
    .join(", ");

  return (
    <>
      <span className="sr-only" role="status">
        {message}
      </span>
      {timer ? (
        <span
          data-timer="running"
          className="inline-flex min-h-8 items-center gap-2 rounded-full bg-tone-note px-3 text-xs font-bold text-tone-ink max-md:order-last max-md:ms-2 max-md:mb-2"
        >
          <span
            aria-label={fm(xm.running, {
              project: timer.project.code,
              elapsed: formatElapsed(elapsed),
            })}
            role="timer"
          >
            <span aria-hidden="true">
              {fm(xm.running, { project: timer.project.code, elapsed: formatElapsed(elapsed) })}
            </span>
          </span>
          <Button size="sm" onClick={onStop}>
            {fm(xm.stop)}
          </Button>
        </span>
      ) : (
        <Button
          size="sm"
          data-timer="idle"
          className="max-lg:min-h-touch-target! max-lg:border-transparent! max-lg:bg-transparent! max-lg:px-2.5!"
          onClick={() => setStarting(true)}
        >
          <span className="lg:hidden">
            <ClockIcon />
          </span>
          <span className="max-lg:sr-only">{fm(xm.start)}</span>
        </Button>
      )}

      <Dialog
        open={starting}
        onOpenChange={setStarting}
        title={fm(xm.startTitle)}
        closeLabel={fm(xm.close)}
        footer={
          <Button variant="primary" disabled={!chosen} onClick={() => void start()}>
            {fm(xm.startButton)}
          </Button>
        }
      >
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-sm">
            {fm(tm.project)}
            <select
              className="min-h-touch-target rounded-md border bg-surface px-2"
              value={project}
              onChange={(event) => {
                setProject(event.target.value);
                setTask("");
              }}
            >
              <option value="">{fm(tm.chooseProject)}</option>
              {(options?.projects ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {fm(tm.projectLabel, { code: p.code, name: p.name })}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            {fm(tm.task)}
            <select
              className="min-h-touch-target rounded-md border bg-surface px-2"
              value={task}
              disabled={!chosen}
              onChange={(event) => setTask(event.target.value)}
            >
              <option value="">{fm(tm.noTask)}</option>
              {(chosen?.tasks ?? []).map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            {fm(xm.notes)}
            <Input value={notes} onChange={(event) => setNotes(event.target.value)} />
          </label>
          <Checkbox
            label={fm(tm.billable)}
            checked={billable}
            onCheckedChange={(checked) => setBillable(checked === true)}
          />
          {error ? <p className="text-sm text-fg-danger">{error}</p> : null}
        </div>
      </Dialog>

      <Dialog
        open={stopping}
        onOpenChange={setStopping}
        title={fm(xm.overnightTitle, { hours: formatMinutes(Math.floor(elapsed / 60)) })}
        description={fm(xm.overnightBody)}
        closeLabel={fm(xm.close)}
        footer={
          <>
            <Button
              onClick={() => {
                void timeApi.discardTimer(org).then(() => {
                  setTimer(null);
                  setStopping(false);
                  announce();
                });
              }}
            >
              {fm(xm.discard)}
            </Button>
            <Button variant="primary" onClick={confirmStop}>
              {fm(xm.stopTimer)}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3">
          <RadioGroup
            aria-label={fm(xm.choice)}
            value={choice}
            onValueChange={(value) => setChoice(value as typeof choice)}
            options={[
              { value: "split", label: fm(xm.split, { days: daysText }) },
              { value: "adjust", label: fm(xm.adjust) },
              {
                value: "keep",
                label: fm(xm.keep, { hours: formatMinutes(Math.floor(elapsed / 60)) }),
              },
            ]}
          />
          {choice === "adjust" ? (
            <label className="flex flex-col gap-1 text-sm">
              {fm(xm.adjustField)}
              <Input value={adjusted} onChange={(event) => setAdjusted(event.target.value)} />
            </label>
          ) : null}
          {error ? <p className="text-sm text-fg-danger">{error}</p> : null}
        </div>
      </Dialog>
    </>
  );
}
