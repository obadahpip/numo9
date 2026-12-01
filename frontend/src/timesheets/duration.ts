/**
 * Durations as people type them (J-02-T08) — the same rules as the API
 * (`backend/numo9/timesheets/duration.py`): "1:30", "1.5", "1,5", "1h30", "1 h 30", "90m",
 * "90 min", "2" (hours), all to whole minutes; decimal hours round to the nearest minute.
 * `null` when the text isn't a duration (negative durations never are).
 */
const CLOCK = /^(\d{1,3}):([0-5]?\d)$/;
const PLAIN = /^\d+(?:[.,]\d+)?$|^[.,]\d+$/;
const H_THEN_MINUTES = /^(\d+)\s*h\s*(\d{1,2})$/;
const UNITS = /^(?:(\d+(?:[.,]\d+)?)\s*h(?:rs?|ours?)?)?\s*(?:(\d+)\s*m(?:in)?s?)?$/;

function hours(text: string): number {
  return Math.round(Number(text.replace(",", ".")) * 60);
}

export function parseDuration(text: string | null | undefined): number | null {
  const value = (text ?? "").trim().toLowerCase();
  if (!value) return null;
  let match = CLOCK.exec(value);
  if (match) return Number(match[1]) * 60 + Number(match[2]);
  if (PLAIN.test(value)) return hours(value);
  match = H_THEN_MINUTES.exec(value);
  if (match) return Number(match[1]) * 60 + Number(match[2]);
  match = UNITS.exec(value);
  if (match && (match[1] || match[2])) {
    return (match[1] ? hours(match[1]) : 0) + (match[2] ? Number(match[2]) : 0);
  }
  return null;
}

/** `h:mm` — 90 → "1:30", 0 → "0:00". */
export function formatMinutes(minutes: number): string {
  const whole = Math.max(0, Math.round(minutes));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** Elapsed seconds as `h:mm:ss` (the timer chip). */
export function formatElapsed(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const h = Math.floor(whole / 3600);
  const m = Math.floor((whole % 3600) / 60);
  const s = whole % 60;
  return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}
