"use client";

/**
 * Manifest editor (W-02-T23): a JSON field linted as you type by the same checks the server
 * applies on registration (schema, publisher = Numo9, scopes in the public API catalogue, write
 * scopes with a feature key, French texts), problems listed inline by field, Ctrl+S registers.
 */
import { Button } from "@numo9/ui";
import { useEffect, useId, useState, type KeyboardEvent } from "react";

import { useFormatMessage } from "@/i18n";

import {
  lintManifest,
  registerManifest,
  isDetail,
  type ManifestProblem,
  type RegistryDetail,
} from "./api";
import { c } from "./messages";

const DASH = "\u2014";

export function ManifestEditor({
  initial,
  onRegistered,
}: Readonly<{ initial: string; onRegistered: (app: RegistryDetail, version: string) => void }>) {
  const fm = useFormatMessage();
  const id = useId();
  const [text, setText] = useState(initial);
  const [problems, setProblems] = useState<ManifestProblem[] | null>(null);
  const [badJson, setBadJson] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let parsed: unknown;
    try {
      parsed = JSON.parse(text);
    } catch {
      setBadJson(true);
      setProblems(null);
      return;
    }
    setBadJson(false);
    let cancelled = false;
    const timer = setTimeout(() => {
      void lintManifest(parsed).then((result) => {
        if (!cancelled && result.status === 200 && "problems" in result.body) {
          setProblems(result.body.problems ?? []);
        }
      });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [text]);

  const register = async () => {
    if (badJson || saving) return;
    setSaving(true);
    const manifest = JSON.parse(text) as { version?: string };
    const result = await registerManifest(manifest);
    setSaving(false);
    if (result.status === 201 && isDetail(result.body)) {
      onRegistered(result.body, String(manifest.version ?? ""));
    } else if ("problems" in result.body && result.body.problems) {
      setProblems(result.body.problems);
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key.toLowerCase() === "s" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      void register();
    }
  };

  return (
    <div className="flex flex-col gap-2" data-manifest-editor="">
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {fm(c.manifest)}
      </label>
      <textarea
        id={id}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
        aria-describedby={`${id}-hint ${id}-lint`}
        aria-keyshortcuts="Control+S"
        spellCheck={false}
        rows={16}
        className="w-full rounded-md border border-border-strong bg-surface p-3 font-mono text-xs text-fg"
      />
      <p id={`${id}-hint`} className="text-xs text-fg-muted">
        {fm(c.manifestHint)}
      </p>
      <div id={`${id}-lint`} aria-live="polite" data-lint="">
        {badJson ? (
          <p className="text-sm text-fg-danger">{fm(c.badJson)}</p>
        ) : problems === null ? null : problems.length === 0 ? (
          <p className="text-sm text-fg-success">{fm(c.lintOk)}</p>
        ) : (
          <div className="text-sm text-fg-danger">
            <p className="font-semibold">{fm(c.lintProblems, { count: problems.length })}</p>
            <ul className="list-disc ps-5">
              {problems.map((problem) => (
                <li key={`${problem.field}-${problem.code}`} data-problem={problem.code}>
                  <code className="me-1">{problem.field || DASH}</code>
                  <span>{problem.message}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <div>
        <Button onClick={() => void register()} disabled={badJson || saving || !!problems?.length}>
          {fm(c.register)}
        </Button>
      </div>
    </div>
  );
}
