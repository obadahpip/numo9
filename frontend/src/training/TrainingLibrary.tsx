"use client";

/**
 * Help › Training (T-03-T15): every training session with its roles, length, chapter count,
 * "Recording coming" until it's published and the person's watched tick; a search over titles,
 * audiences and chapter titles (U6: a chapter on invoice revisions in under 30 s) and a role
 * filter. Each session opens the player.
 */
import { Badge, Button, Input, Select } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useMemo, useState } from "react";

import { fold } from "@/help/search";
import { useFormatMessage } from "@/i18n";

import { getSession, listSessions, type Chapter, type SessionRow, type TrainingRole } from "./api";
import { m } from "./messages";

const ROLES: TrainingRole[] = [
  "platform_owner",
  "practice_admin",
  "accountant",
  "payroll_specialist",
  "org_owner",
  "org_user",
  "employee",
];

interface Loaded {
  rows: SessionRow[];
  chapters: Record<string, Chapter[]>;
}

export function matchesSession(row: SessionRow, chapters: Chapter[], query: string): boolean {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (words.length === 0) return true;
  const haystack = fold(
    [row.id, row.title, row.audience, ...chapters.map((c) => c.title)].join(" "),
  );
  return words.every((word) => haystack.includes(word));
}

export function TrainingLibrary() {
  const fm = useFormatMessage();
  const searchId = useId();
  const roleId = useId();
  const [state, setState] = useState<Loaded | "loading" | "error">("loading");
  const [query, setQuery] = useState("");
  const [role, setRole] = useState<"" | TrainingRole>("");

  const load = () => {
    setState("loading");
    void listSessions().then(async (result) => {
      if (result.status !== 200) {
        setState("error");
        return;
      }
      const details = await Promise.all(result.body.sessions.map((s) => getSession(s.id)));
      const chapters: Record<string, Chapter[]> = {};
      details.forEach((d) => {
        if (d.status === 200) chapters[d.body.id] = d.body.chapters;
      });
      setState({ rows: result.body.sessions, chapters });
    });
  };
  useEffect(load, []);

  const shown = useMemo(() => {
    if (typeof state === "string") return [];
    return state.rows.filter(
      (row) =>
        (!role || row.core.includes(role) || row.optional.includes(role)) &&
        matchesSession(row, state.chapters[row.id] ?? [], query),
    );
  }, [state, query, role]);

  return (
    <section className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(m.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex min-w-64 flex-1 flex-col gap-1">
          <label htmlFor={searchId} className="text-sm font-semibold">
            {fm(m.search)}
          </label>
          <Input
            id={searchId}
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={roleId} className="text-sm font-semibold">
            {fm(m.role)}
          </label>
          <Select
            id={roleId}
            value={role || "all"}
            onValueChange={(value) => setRole(value === "all" ? "" : (value as TrainingRole))}
            options={[
              { value: "all", label: fm(m.allRoles) },
              ...ROLES.map((r) => ({ value: r, label: fm(m.roleName, { role: r }) })),
            ]}
          />
        </div>
      </div>
      {state === "loading" ? <p className="text-sm text-fg-muted">{fm(m.loading)}</p> : null}
      {state === "error" ? (
        <div role="alert" className="flex items-center gap-3 text-sm">
          {fm(m.error)}
          <Button variant="secondary" onClick={load}>
            {fm(m.retry)}
          </Button>
        </div>
      ) : null}
      {typeof state !== "string" ? (
        <>
          <p className="text-sm text-fg-muted" aria-live="polite">
            {fm(m.count, { count: shown.length })}
          </p>
          <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {shown.map((row) => (
              <li key={row.id} className="rounded border border-border p-4">
                <Link
                  href={`/help/training/${row.id}`}
                  className="text-base font-semibold underline-offset-2 hover:underline"
                >
                  {fm(m.sessionName, { id: row.id, title: row.title })}
                </Link>
                <p className="mt-1 text-xs text-fg-muted">
                  {fm(m.meta, { minutes: row.minutes, chapters: row.chapters })}
                </p>
                {row.core.length > 0 ? (
                  <p className="mt-1 text-xs">
                    {fm(m.core, {
                      roles: row.core.map((r) => fm(m.roleName, { role: r })).join(", "),
                    })}
                  </p>
                ) : null}
                <div className="mt-2 flex gap-2">
                  {row.watched ? <Badge tone="success">{fm(m.watched)}</Badge> : null}
                  {!row.published ? <Badge tone="neutral">{fm(m.notPublished)}</Badge> : null}
                </div>
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </section>
  );
}
