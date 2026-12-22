"use client";

/**
 * Records of Employment (N-09-T09), `/o/:org/payroll/roe`: the ROEs with their status chip, final
 * pay period end, due date, serial number and validation result; select complete ROEs and
 * download one ROE Web bulk file; start an ROE for a terminated employee — the link opens
 * `/o/:org/payroll/roe/new?worker=<id>`, the same entry point the offboarding checklist task
 * "Record of Employment data prepared" (M-04, task code `roe`) links to.
 */
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { workersApi, type WorkerRow } from "@/people/api";

import { formatDay } from "../runs/format";
import { StatusChip } from "./Chips";
import { roem } from "./messages";
import { newRoeScreenUrl, roeApi, roeScreenUrl, type RoeList } from "./roeApi";

const SEP = " · ";
const DASH = "—";
const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const LINK =
  "inline-flex min-h-11 items-center rounded-md border border-border px-3 text-sm font-bold text-fg";

export function RoeListScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const uid = useId();
  const [data, setData] = useState<RoeList | null>(null);
  const [failed, setFailed] = useState(false);
  const [workers, setWorkers] = useState<WorkerRow[]>([]);
  const [worker, setWorker] = useState("");
  const [selected, setSelected] = useState<string[]>([]);

  const load = useCallback(async () => {
    const answer = await roeApi.list(org);
    if (answer.status === 200) setData(answer.body);
    else setFailed(true);
    const people = await workersApi.list(org, { statuses: ["terminated"], limit: 200 });
    if (people.status === 200) setWorkers(people.body.results);
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  if (failed) {
    return (
      <p role="alert" className="p-6 text-sm text-fg-danger">
        {fm(roem.unavailable)}
      </p>
    );
  }
  if (!data) {
    return (
      <p role="status" className="p-6 text-sm text-fg-muted">
        {fm(roem.loading)}
      </p>
    );
  }
  const toggle = (id: string) =>
    setSelected((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));

  return (
    <div className="flex flex-col gap-4 p-6">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(roem.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(roem.intro)}</p>

      {data.can.manage ? (
        <section
          aria-labelledby={`${uid}-start`}
          className="flex flex-wrap items-end gap-3 rounded-md border border-border p-4"
        >
          <h2 id={`${uid}-start`} className="w-full text-base font-bold text-fg">
            {fm(roem.startTitle)}
          </h2>
          <label className="flex flex-col gap-1 text-sm text-fg">
            {fm(roem.worker)}
            <select className={FIELD} value={worker} onChange={(e) => setWorker(e.target.value)}>
              <option value="">{fm(roem.chooseWorker)}</option>
              {workers.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.display_name}
                  {w.termination_date ? SEP + formatDay(locale, w.termination_date) : ""}
                </option>
              ))}
            </select>
          </label>
          {worker ? (
            <Link className={LINK} href={newRoeScreenUrl(org, worker)}>
              {fm(roem.start)}
            </Link>
          ) : null}
        </section>
      ) : null}

      {data.roes.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(roem.empty)}</p>
      ) : (
        <>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-start text-sm">
              <thead>
                <tr className="text-xs text-fg-muted">
                  <th scope="col" className="w-10">
                    <span className="sr-only">{fm(roem.colSelect)}</span>
                  </th>
                  <th scope="col" className="text-start">
                    {fm(roem.worker)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(roem.colStatus)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(roem.colFinal)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(roem.colDue)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(roem.colSerial)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(roem.colProblems)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.roes.map((roe) => (
                  <tr key={roe.id} className="border-t border-border">
                    <td>
                      {data.can.export && roe.errors === 0 ? (
                        <input
                          type="checkbox"
                          className="size-5"
                          checked={selected.includes(roe.id)}
                          onChange={() => toggle(roe.id)}
                          aria-label={fm(roem.select, { name: roe.worker.name })}
                        />
                      ) : null}
                    </td>
                    <td className="py-2">
                      <Link className="font-bold underline" href={roeScreenUrl(org, roe.id)}>
                        {roe.worker.name}
                      </Link>
                    </td>
                    <td>
                      <StatusChip status={roe.status} />
                    </td>
                    <td>{formatDay(locale, roe.final_pay_period_end)}</td>
                    <td>{formatDay(locale, roe.due_on)}</td>
                    <td>{roe.serial_number || DASH}</td>
                    <td>
                      {roe.errors > 0 ? (
                        <span className="text-fg-danger">
                          {fm(roem.problems, { count: roe.errors })}
                        </span>
                      ) : roe.warnings > 0 ? (
                        <span className="text-fg-warning">
                          {fm(roem.checks, { count: roe.warnings })}
                        </span>
                      ) : (
                        <span className="text-fg-success">{fm(roem.allGood)}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {selected.length > 0 ? (
            <a className={LINK} href={roeApi.bulkExportUrl(org, selected)} download>
              {fm(roem.exportSelected)}
            </a>
          ) : null}
        </>
      )}
    </div>
  );
}
