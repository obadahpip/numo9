"use client";

/**
 * Versions and "what changed" (G-08-T16) — wireframe G-08.3 (g08-282): the versions newest first
 * (status as a word, who computed / confirmed, when) and the diff of a version against the last
 * confirmed one (or the version before): only the step figures that changed, old → new and the
 * change, and the inputs that changed. Read from `GET …/versions` and `GET …/diff`.
 */
import { Badge, Button } from "@numo9/ui";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { corporateApi, refusalMessage, type Diff, type Version } from "./api";
import { corporateMessages as m } from "./messages";
import { useDay, useMoney } from "./Waterfall";

const INPUT_NAMES = {
  profile: m.inputProfile,
  loss_to_apply: m.inputLoss,
  payments: m.inputPayments,
  losses: m.inputLosses,
  rates: m.inputRates,
  cca: m.inputCca,
} as const;

export function DiffTable({ diff }: { diff: Diff }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const names = diff.inputs
    .map((item) => INPUT_NAMES[item.key as keyof typeof INPUT_NAMES])
    .filter(Boolean)
    .map((message) => fm(message));
  return (
    <div className="flex flex-col gap-2" data-testid="corporate-diff">
      <h3 className="font-semibold">
        {diff.from
          ? fm(m.compare, { from: diff.from, to: diff.to })
          : fm(m.compareFirst, { to: diff.to })}
      </h3>
      {diff.changes.length === 0 ? (
        <p className="text-sm">{fm(m.noChanges)}</p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-fg-muted">
                <th scope="col" className="text-start">
                  {fm(m.colStep)}
                </th>
                <th scope="col" className="text-end">
                  {fm(m.colOld, { number: diff.from ?? 0 })}
                </th>
                <th scope="col" className="text-end">
                  {fm(m.colNew, { number: diff.to })}
                </th>
                <th scope="col" className="text-end">
                  {fm(m.colChange)}
                </th>
              </tr>
            </thead>
            <tbody>
              {diff.changes.map((row) => (
                <tr key={row.key} className="border-t border-border" data-key={row.key}>
                  <th scope="row" className="py-1 text-start font-normal">
                    {fm(m.numbered, { number: row.step, label: row.label })}
                  </th>
                  <td className="text-end tabular-nums">{money(row.old)}</td>
                  <td className="text-end tabular-nums">{money(row.new)}</td>
                  <td className="text-end font-semibold tabular-nums text-fg-warning">
                    {money(row.change)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {names.length > 0 ? (
        <p className="text-sm">{fm(m.inputsChanged, { names: names.join(", ") })}</p>
      ) : null}
    </div>
  );
}

export function VersionsPanel({
  org,
  year,
  confirmedNumber,
}: {
  org: string;
  year: number;
  confirmedNumber: number | null;
}) {
  const fm = useFormatMessage();
  const day = useDay();
  const [versions, setVersions] = useState<Version[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [diff, setDiff] = useState<Diff | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void corporateApi.versions(org, year).then((result) => {
      if (result.status !== 200) {
        setError(refusalMessage(result.body) ?? fm(m.failed));
        return;
      }
      setVersions(result.body.versions);
      setSelected(result.body.versions[0]?.number ?? null);
    });
  }, [org, year, fm]);

  useEffect(() => {
    if (selected === null) return;
    const from =
      confirmedNumber !== null && confirmedNumber < selected
        ? confirmedNumber
        : selected > 1
          ? selected - 1
          : null;
    void corporateApi.diff(org, year, from, selected).then((result) => {
      if (result.status === 200) setDiff(result.body);
      else setError(refusalMessage(result.body) ?? fm(m.failed));
    });
  }, [org, year, selected, confirmedNumber, fm]);

  return (
    <section
      aria-labelledby="corporate-versions"
      className="grid gap-4 rounded-md border border-border p-4 lg:grid-cols-[18rem_1fr]"
      data-testid="corporate-versions"
    >
      <div className="flex flex-col gap-2">
        <h2 id="corporate-versions" className="text-lg font-semibold">
          {fm(m.versionsTitle)}
        </h2>
        <ul className="flex flex-col gap-2">
          {versions.map((version) => (
            <li key={version.number}>
              <Button
                variant={version.number === selected ? "primary" : "secondary"}
                aria-pressed={version.number === selected}
                onClick={() => setSelected(version.number)}
              >
                {fm(m.versionItem, { number: version.number, date: day(version.computed_at) })}
              </Button>
              <span className="ms-2">
                <Badge tone={version.status === "confirmed" ? "success" : "neutral"}>
                  {version.status_label}
                </Badge>
              </span>
              <span className="block text-xs text-fg-muted">
                {version.confirmed_by
                  ? fm(m.versionConfirmedBy, { name: version.confirmed_by.name })
                  : fm(m.versionComputedBy, { name: version.computed_by?.name ?? "—" })}
              </span>
            </li>
          ))}
        </ul>
      </div>
      <div>{diff ? <DiffTable diff={diff} /> : null}</div>
      {error ? (
        <p role="alert" className="text-fg-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}
