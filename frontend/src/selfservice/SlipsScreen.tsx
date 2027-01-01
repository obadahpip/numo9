"use client";

/**
 * Self-service tax slips (M-06-T08), `/o/:org/me/slips` (`?slip=<id>` opens one): the slips your
 * employer **issued** to you (N-08-T18) — T4, T4A, and in Québec the RL-1 — grouped by tax year,
 * newest first. Each row (the whole row is the target) shows the slip type and official name, the
 * province of employment of a T4, an "Amended" chip when it replaces an earlier slip and when it
 * was issued. The slip view lists every box with its number, name and amount, explains an amended
 * slip, offers **Download PDF** of the employee copy (a 5-minute signed link) — none for an RL-1,
 * which says why. Only your own slips: another employee's id answers 404 → "isn't in your
 * self-service". Phones: the slip replaces the list (with a way back); side by side from `md`.
 */
import { Button, EmptyState, ErrorState, Skeleton } from "@numo9/ui";
import { Fragment, useCallback, useEffect, useState, type ReactNode } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import { meApi, type MeSlipType, type SlipDetail, type SlipRow } from "./api";
import { snm } from "./messages";
import { spm, ssm } from "./payMessages";
import { PaySwitch, usePayFormat } from "./PayScreen";
import { SelfServiceFrame } from "./SelfServiceFrame";

const DOT = " · ";

const TYPE: Record<MeSlipType, { short: MessageDescriptor; name: MessageDescriptor }> = {
  t4: { short: ssm.t4, name: ssm.t4Name },
  t4a: { short: ssm.t4a, name: ssm.t4aName },
  rl1: { short: ssm.rl1, name: ssm.rl1Name },
  t5: { short: ssm.t5, name: ssm.t5Name },
};

export function SlipView({
  org,
  slip,
  onBack,
}: Readonly<{ org: string; slip: SlipDetail; onBack?: () => void }>) {
  const fm = useFormatMessage();
  const { money } = usePayFormat();
  const [error, setError] = useState("");
  const type = TYPE[slip.slip_type];
  const download = async () => {
    setError("");
    const answer = await meApi.slipPdf(org, slip.id);
    if (answer.status === 200 && answer.body && "url" in answer.body) {
      window.location.assign(String(answer.body.url));
      return;
    }
    setError(fm(spm.downloadFailed));
  };
  return (
    <article
      className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-4"
      data-slip-view=""
    >
      {onBack ? (
        <button
          type="button"
          className="min-h-11 self-start text-sm underline md:hidden"
          onClick={onBack}
        >
          {fm(ssm.back)}
        </button>
      ) : null}
      <header>
        <h2 className="text-lg font-bold">
          {fm(type.short)} {slip.tax_year}
        </h2>
        <p className="text-sm text-fg-muted">{fm(type.name)}</p>
        {slip.slip_type === "t4" && slip.province ? (
          <p className="text-xs text-fg-muted">{fm(ssm.province, { province: slip.province })}</p>
        ) : null}
      </header>
      {slip.report_type === "amended" ? (
        <p
          role="note"
          className="rounded-lg border border-border bg-surface-warning-subtle p-3 text-sm"
        >
          {fm(ssm.amendedNote)}
        </p>
      ) : null}
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-sm" data-slip-boxes="">
          <thead>
            <tr className="text-left text-xs text-fg-muted">
              <th scope="col" className="py-1 pe-2">
                {fm(ssm.box)}
              </th>
              <th scope="col" className="py-1 pe-2">
                {fm(ssm.boxName)}
              </th>
              <th scope="col" className="py-1 text-right">
                {fm(ssm.amount)}
              </th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(slip.boxes).map(([box, amount]) => (
              <tr key={box} className="border-t border-border" data-box={box}>
                <td className="py-2 pe-2 font-semibold">{box}</td>
                <td className="py-2 pe-2">{slip.box_labels?.[box] ?? ""}</td>
                <td className="py-2 text-right tabular-nums">{money(amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {slip.slip_type === "rl1" ? <p className="text-xs text-fg-muted">{fm(ssm.rl1Note)}</p> : null}
      {slip.pdf_available ? (
        <Button variant="primary" className="min-h-12 self-start" onClick={() => void download()}>
          {fm(spm.download)}
        </Button>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </article>
  );
}

type Loaded<T> =
  { kind: "loading" } | { kind: "ready"; value: T } | { kind: "error" } | { kind: "missing" };

function SlipList({ org, initialSlip }: Readonly<{ org: string; initialSlip?: string }>) {
  const fm = useFormatMessage();
  const { date } = usePayFormat();
  const [list, setList] = useState<Loaded<SlipRow[]>>({ kind: "loading" });
  const [selected, setSelected] = useState(initialSlip ?? "");
  const [slip, setSlip] = useState<Loaded<SlipDetail> | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    void meApi.slips(org).then((answer) => {
      if (!live) return;
      setList(
        answer.status === 200 ? { kind: "ready", value: answer.body.results } : { kind: "error" },
      );
    });
    return () => {
      live = false;
    };
  }, [org, tick]);

  useEffect(() => {
    if (!selected) {
      setSlip(null);
      return;
    }
    let live = true;
    setSlip({ kind: "loading" });
    void meApi.slip(org, selected).then((answer) => {
      if (!live) return;
      if (answer.status === 200 && answer.body && "boxes" in answer.body)
        setSlip({ kind: "ready", value: answer.body as SlipDetail });
      else setSlip(answer.status === 404 ? { kind: "missing" } : { kind: "error" });
    });
    return () => {
      live = false;
    };
  }, [org, selected]);

  const open = useCallback(
    (id: string) => {
      setSelected(id);
      window.history.replaceState(
        null,
        "",
        id ? `/o/${org}/me/slips?slip=${id}` : `/o/${org}/me/slips`,
      );
    },
    [org],
  );

  if (list.kind === "loading")
    return (
      <div role="status" aria-live="polite" className="grid gap-2">
        <Skeleton shape="block" height={64} />
      </div>
    );
  if (list.kind !== "ready")
    return (
      <ErrorState
        title={fm(spm.loadFailed)}
        body=""
        retryLabel={fm(snm.retry)}
        onRetry={() => setTick((n) => n + 1)}
      />
    );
  const years = [...new Set(list.value.map((row) => row.tax_year))].sort((a, b) => b - a);
  let viewer: ReactNode = <p className="hidden text-sm text-fg-muted md:block">{fm(ssm.pick)}</p>;
  if (slip?.kind === "loading") viewer = <Skeleton shape="block" height={240} />;
  else if (slip?.kind === "missing" || slip?.kind === "error")
    viewer = (
      <p role="alert" className="text-sm">
        {slip.kind === "missing" ? fm(spm.notFound) : fm(spm.loadFailed)}
      </p>
    );
  else if (slip?.kind === "ready")
    viewer = <SlipView org={org} slip={slip.value} onBack={() => open("")} />;

  return (
    <div className="grid gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <section className={selected ? "hidden md:block" : ""} aria-labelledby="me-slips-title">
        <h1 id="me-slips-title" className="page-title">
          {fm(ssm.title)}
        </h1>
        <p className="mb-2 text-sm text-fg-muted">{fm(ssm.intro)}</p>
        {years.length === 0 ? (
          <EmptyState title={fm(ssm.empty)} body={fm(ssm.emptyBody)} compact />
        ) : (
          <div className="flex flex-col gap-4" data-slip-list="">
            {years.map((year) => (
              <section key={year} aria-labelledby={`me-slips-${year}`}>
                <h2 id={`me-slips-${year}`} className="mb-1 text-sm font-semibold text-fg-muted">
                  {fm(ssm.year, { year: String(year) })}
                </h2>
                <ul className="flex flex-col gap-2">
                  {list.value
                    .filter((row) => row.tax_year === year)
                    .map((row) => (
                      <li key={row.id}>
                        <button
                          type="button"
                          aria-pressed={row.id === selected}
                          onClick={() => open(row.id)}
                          data-slip-row={row.id}
                          className={`flex min-h-14 w-full items-center justify-between gap-3 rounded-xl border p-3 text-left ${
                            row.id === selected
                              ? "border-transparent bg-tone-note text-tone-ink"
                              : "border-border bg-surface hover:bg-tone-wash"
                          }`}
                        >
                          <span>
                            <span className="block font-semibold">
                              {fm(TYPE[row.slip_type].short)}
                              {row.slip_type === "t4" && row.province ? (
                                <>
                                  {DOT}
                                  {row.province}
                                </>
                              ) : null}
                            </span>
                            <span className="block text-xs text-fg-muted">
                              {fm(TYPE[row.slip_type].name)}
                              {row.issued_at ? (
                                <Fragment>
                                  {DOT}
                                  {fm(ssm.issued, { date: date(row.issued_at.slice(0, 10)) })}
                                </Fragment>
                              ) : null}
                            </span>
                          </span>
                          {row.report_type === "amended" ? (
                            <span className="rounded-full border border-border px-2 text-xs font-semibold">
                              {fm(ssm.amended)}
                            </span>
                          ) : null}
                        </button>
                      </li>
                    ))}
                </ul>
              </section>
            ))}
          </div>
        )}
      </section>
      <div className={selected ? "" : "hidden md:block"}>{viewer}</div>
    </div>
  );
}

export function SlipsScreen({ org, initialSlip }: Readonly<{ org: string; initialSlip?: string }>) {
  return (
    <SelfServiceFrame org={org} tab={null}>
      {() => (
        <>
          <PaySwitch org={org} current="slips" />
          <SlipList org={org} initialSlip={initialSlip} />
        </>
      )}
    </SelfServiceFrame>
  );
}
