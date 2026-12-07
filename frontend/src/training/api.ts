/** Training library API (T-03-T15): `/api/v1/training/sessions`. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type TrainingRole =
  | "platform_owner"
  | "practice_admin"
  | "accountant"
  | "payroll_specialist"
  | "org_owner"
  | "org_user"
  | "employee";

export interface SessionRow {
  id: string;
  title: string;
  audience: string;
  core: TrainingRole[];
  optional: TrainingRole[];
  minutes: number;
  chapters: number;
  published: boolean;
  watched: boolean;
}

export interface Chapter {
  title: string;
  /** Seconds from the start of the recording. */
  start: number;
}

export interface Recording {
  video: string;
  captions?: string;
  transcript?: string;
  poster?: string;
}

export interface SessionDetail {
  id: string;
  title: string;
  audience: string;
  minutes: number;
  /** Documentation path of the session's script (`training/scripts/s01-…/`). */
  script: string;
  chapters: Chapter[];
  recording: Recording | null;
  watched: boolean;
}

const API = "/api/v1/training/sessions";

export const listSessions = (): Promise<ApiResult<{ sessions: SessionRow[] }>> =>
  apiRequest<{ sessions: SessionRow[] }>(API);

export const getSession = (id: string): Promise<ApiResult<SessionDetail>> =>
  apiRequest<SessionDetail>(`${API}/${encodeURIComponent(id)}`);

export const setWatched = (
  id: string,
  watched: boolean,
): Promise<ApiResult<{ watched: boolean }>> =>
  apiRequest<{ watched: boolean }>(`${API}/${encodeURIComponent(id)}/watched`, {
    method: watched ? "PUT" : "DELETE",
  });

/** `mm:ss` (or `h:mm:ss`) of a number of seconds. */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const rest = String(s % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${rest}` : `${m}:${rest}`;
}

/** The chapter playing at `time` (the last one that started). */
export function chapterAt(chapters: readonly Chapter[], time: number): number {
  let current = 0;
  chapters.forEach((chapter, index) => {
    if (chapter.start <= time) current = index;
  });
  return current;
}
