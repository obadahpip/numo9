"use client";

/**
 * "Constants in use" panel (N-01-T07): the statutory payroll figures in force on a pay date for a
 * province of employment — the CRA edition they come from, CPP/QPP and CPP2/QPP2, EI (the Quebec
 * rate for Quebec), QPIP for Quebec, and the basic income-tax figures — read-only, from `GET
 * /payroll/constants` (N-01-T06).
 *
 * In payroll settings the user picks the pay date and province; in run review (N-02) the run's
 * pay date and the employee's province are passed and `fixed` hides the pickers. A refusal
 * (no tables in force, last year's tables only) is shown as the API worded it.
 */
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  PROVINCES,
  payrollConstantsApi,
  refusalMessage,
  type PayrollConstants,
} from "./constantsApi";
import { cm } from "./messages";

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

interface Props {
  org: string;
  /** Pay date `YYYY-MM-DD`; default today. */
  payDate?: string;
  /** Province of employment; default the organisation's. */
  province?: string;
  /** Run review: no pickers, the given date and province. */
  fixed?: boolean;
}

function today(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export function ConstantsInUsePanel({ org, payDate, province, fixed = false }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const [date, setDate] = useState(payDate ?? today());
  const [where, setWhere] = useState(province ?? "");
  const [data, setData] = useState<PayrollConstants | null>(null);
  const [failed, setFailed] = useState("");

  useEffect(() => {
    let live = true;
    setFailed("");
    void payrollConstantsApi.get(org, date, where).then((r) => {
      if (!live) return;
      // 200 with `available: false`: no CRA edition is in force for this pay date (a state).
      if (r.status !== 200 || (r.body as { available?: boolean }).available === false) {
        setData(null);
        setFailed(refusalMessage(r.body) || fm(cm.unavailable));
        return;
      }
      setData(r.body);
    });
    return () => {
      live = false;
    };
  }, [org, date, where, fm]);

  const percent = (value: string) =>
    new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 4 }).format(
      Number(value),
    );
  const money = (value: string) =>
    new Intl.NumberFormat(locale, { style: "currency", currency: "CAD" }).format(Number(value));
  const day = (value: string) =>
    new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).format(
      new Date(`${value}T00:00:00Z`),
    );

  const groups: { title: string; rows: [string, string][] }[] = [];
  if (data) {
    const plan = data.pension.plan;
    groups.push({
      title: fm(cm.pensionGroup, { plan }),
      rows: [
        [fm(cm.pensionRate), percent(data.pension.rate)],
        [fm(cm.ympe), money(data.pension.ympe)],
        [fm(cm.exemption), money(data.pension.basic_exemption)],
        [fm(cm.maxContribution), money(data.pension.max_contribution)],
        [fm(cm.secondRate, { plan }), percent(data.pension.second_rate)],
        [fm(cm.yampe), money(data.pension.yampe)],
        [fm(cm.secondMax, { plan }), money(data.pension.second_max_contribution)],
      ],
    });
    groups.push({
      title: fm(cm.eiGroup),
      rows: [
        [fm(cm.eiRate), percent(data.ei.rate)],
        [fm(cm.mie), money(data.ei.mie)],
        [fm(cm.eiMax), money(data.ei.max_premium)],
        [
          fm(cm.eiEmployer),
          fm(cm.eiEmployerValue, {
            multiplier: new Intl.NumberFormat(locale).format(Number(data.ei.employer_multiplier)),
          }),
        ],
      ],
    });
    if (data.qpip) {
      groups.push({
        title: fm(cm.qpipGroup),
        rows: [
          [fm(cm.qpipEmployee), percent(data.qpip.employee_rate)],
          [fm(cm.qpipEmployer), percent(data.qpip.employer_rate)],
          [fm(cm.qpipMax), money(data.qpip.max_insurable)],
        ],
      });
    }
    const firstFederal = data.federal.brackets[0];
    const firstProvincial = data.provincial.brackets[0];
    groups.push({
      title: fm(cm.taxGroup),
      rows: [
        [fm(cm.federalBpa), money(data.federal.bpaf_max)],
        [fm(cm.cea), money(data.federal.canada_employment_amount)],
        ...(firstFederal
          ? [[fm(cm.federalRate), percent(firstFederal.rate)] as [string, string]]
          : []),
        [fm(cm.provincialBpa, { province: data.jurisdiction }), money(data.provincial.bpa)],
        ...(firstProvincial
          ? [
              [
                fm(cm.provincialRate, { province: data.jurisdiction }),
                percent(firstProvincial.rate),
              ] as [string, string],
            ]
          : []),
      ],
    });
  }

  return (
    <section
      data-payroll-constants
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-4 rounded-lg border border-border bg-surface p-4"
    >
      <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
        {fm(cm.title)}
      </h2>
      <p className="text-sm text-fg-muted">{fm(cm.intro)}</p>
      {!fixed && (
        <div className="flex flex-wrap gap-4">
          <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-date`}>
            {fm(cm.payDate)}
            <input
              id={`${ids}-date`}
              type="date"
              className={FIELD}
              value={date}
              onChange={(e) => e.target.value && setDate(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-province`}>
            {fm(cm.province)}
            <select
              id={`${ids}-province`}
              className={FIELD}
              value={where}
              onChange={(e) => setWhere(e.target.value)}
            >
              <option value="">{fm(cm.organisationProvince)}</option>
              {PROVINCES.map((code) => (
                <option key={code} value={code}>
                  {code}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      {failed && (
        <p role="alert" className="text-sm text-fg-danger">
          {failed}
        </p>
      )}
      {!failed && !data && (
        <p role="status" className="text-sm text-fg-muted">
          {fm(cm.loading)}
        </p>
      )}
      {data && (
        <>
          <p data-edition className="text-sm font-medium text-fg">
            {fm(cm.edition, {
              edition: data.edition.name,
              date: day(data.edition.effective_from),
              year: data.edition.tax_year,
            })}
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            {groups.map((group) => (
              <div key={group.title}>
                <h3 className="mb-2 text-sm font-semibold text-fg">{group.title}</h3>
                <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
                  {group.rows.map(([label, value]) => (
                    <div key={label} className="contents">
                      <dt className="text-fg-muted">{label}</dt>
                      <dd className="text-right tabular-nums text-fg">{value}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

export function PayrollSettingsHeading() {
  const fm = useFormatMessage();
  return <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(cm.settingsTitle)}</h1>;
}
