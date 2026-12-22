"use client";

/**
 * Automobile benefit calculator modal (N-03-T14, wireframe n03-493): owned (cost incl. taxes)
 * or leased (lease cost), days available, personal and total kilometres, salesperson, the 50 %
 * operating election, reimbursements and the pay periods to spread over. "Calculate" asks the
 * server (`POST automobile-benefit`, rates from the edition in force on the pay date) and shows
 * every step with its arithmetic; "Use …" hands the amount per pay and the inputs back to the
 * pay item (the pay run recalculates from the inputs with the edition of its own pay date).
 */
import { Button, Dialog } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { fieldErrors, itemsApi, type AutomobileResult } from "./itemsApi";
import { pm } from "./tabMessages";

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

export interface CalculatorInputs {
  ownership: "owned" | "leased";
  cost: string;
  lease_cost: string;
  days_available: string;
  personal_km: string;
  total_km: string;
  salesperson: boolean;
  elect_half: boolean;
  reimbursed_standby: string;
  reimbursed_operating: string;
  periods_per_year: string;
}

export const EMPTY_INPUTS: CalculatorInputs = {
  ownership: "owned",
  cost: "",
  lease_cost: "",
  days_available: "",
  personal_km: "",
  total_km: "",
  salesperson: false,
  elect_half: false,
  reimbursed_standby: "",
  reimbursed_operating: "",
  periods_per_year: "26",
};

interface Props {
  org: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initial?: Partial<CalculatorInputs>;
  payDate: string;
  onUse: (amount: string, inputs: CalculatorInputs) => void;
}

export function AutomobileCalculator({
  org,
  open,
  onOpenChange,
  initial,
  payDate,
  onUse,
}: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const [inputs, setInputs] = useState<CalculatorInputs>({ ...EMPTY_INPUTS, ...initial });
  const [date, setDate] = useState(payDate);
  const [result, setResult] = useState<AutomobileResult | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const money = (value: string) =>
    new Intl.NumberFormat(locale, { style: "currency", currency: "CAD" }).format(Number(value));
  const set = <K extends keyof CalculatorInputs>(key: K, value: CalculatorInputs[K]) => {
    setInputs((current) => ({ ...current, [key]: value }));
    setResult(null);
  };

  const calculate = async () => {
    setBusy(true);
    const answer = await itemsApi.automobile(org, { ...inputs, pay_date: date });
    setBusy(false);
    if (answer.status === 200) {
      setResult(answer.body as AutomobileResult);
      setErrors({});
      return;
    }
    setResult(null);
    setErrors(fieldErrors(answer.body));
  };

  const amount = result ? (result.per_pay ?? result.total) : "";
  const text = (key: keyof CalculatorInputs, label: string, mode = "decimal") => (
    <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-${key}`}>
      {label}
      <input
        id={`${ids}-${key}`}
        inputMode={mode as "decimal" | "numeric"}
        className={FIELD}
        value={inputs[key] as string}
        aria-invalid={errors[key] ? true : undefined}
        aria-describedby={errors[key] ? `${ids}-${key}-error` : undefined}
        onChange={(event) => set(key, event.target.value)}
      />
      {errors[key] && (
        <span id={`${ids}-${key}-error`} className="text-xs text-fg-danger">
          {errors[key]}
        </span>
      )}
    </label>
  );

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(pm.calcTitle)}
      description={fm(pm.calcIntro)}
      closeLabel={fm(pm.close)}
      footer={
        <>
          <Button onClick={() => onOpenChange(false)}>{fm(pm.cancel)}</Button>
          <Button onClick={() => void calculate()} disabled={busy}>
            {busy ? fm(pm.calculating) : fm(pm.calculate)}
          </Button>
          <Button
            variant="primary"
            disabled={!result}
            onClick={() => {
              onUse(amount, inputs);
              onOpenChange(false);
            }}
          >
            {fm(pm.use, { amount: amount ? money(amount) : "" })}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4" data-automobile-calculator="">
        <fieldset className="flex gap-4">
          <legend className="mb-1 text-sm font-medium text-fg">{fm(pm.ownership)}</legend>
          {(["owned", "leased"] as const).map((value) => (
            <label key={value} className="flex min-h-11 items-center gap-2 text-sm text-fg">
              <input
                type="radio"
                name={`${ids}-ownership`}
                checked={inputs.ownership === value}
                onChange={() => set("ownership", value)}
              />
              {value === "owned" ? fm(pm.owned) : fm(pm.leased)}
            </label>
          ))}
        </fieldset>
        <div className="grid gap-3 md:grid-cols-2">
          {inputs.ownership === "owned"
            ? text("cost", fm(pm.cost))
            : text("lease_cost", fm(pm.leaseCost))}
          {text("days_available", fm(pm.days), "numeric")}
          {text("personal_km", fm(pm.personalKm), "numeric")}
          {text("total_km", fm(pm.totalKm), "numeric")}
          {text("reimbursed_standby", fm(pm.reimbursedStandby))}
          {text("reimbursed_operating", fm(pm.reimbursedOperating))}
          {text("periods_per_year", fm(pm.periods), "numeric")}
          <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-date`}>
            {fm(pm.payDate)}
            <input
              id={`${ids}-date`}
              type="date"
              className={FIELD}
              value={date}
              onChange={(event) => event.target.value && setDate(event.target.value)}
            />
          </label>
        </div>
        <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
          <input
            type="checkbox"
            checked={inputs.salesperson}
            onChange={(event) => set("salesperson", event.target.checked)}
          />
          {fm(pm.salesperson)}
        </label>
        <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
          <input
            type="checkbox"
            checked={inputs.elect_half}
            onChange={(event) => set("elect_half", event.target.checked)}
          />
          {fm(pm.electHalf)}
        </label>
        {errors._ && (
          <p role="alert" className="text-sm font-medium text-fg-danger">
            {errors._}
          </p>
        )}
        {result && (
          <section aria-live="polite" className="flex flex-col gap-2" data-result="">
            <h3 className="text-sm font-semibold text-fg">{fm(pm.result)}</h3>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm">
                <tbody>
                  {result.steps.map((step) => (
                    <tr key={step.key} className="border-b border-border">
                      <th scope="row" className="p-1 text-left font-medium text-fg">
                        {step.label}
                      </th>
                      <td className="p-1 text-fg-muted">{step.working}</td>
                      <td className="p-1 text-right tabular-nums text-fg">{step.value}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-sm font-semibold text-fg">
              {[
                fm(pm.total, { amount: money(result.total) }),
                result.per_pay && fm(pm.perPayRow, { amount: money(result.per_pay) }),
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            <p className="text-xs text-fg-muted">{fm(pm.reporting)}</p>
            <p className="text-xs text-fg-muted">{fm(pm.edition, { edition: result.edition })}</p>
          </section>
        )}
      </div>
    </Dialog>
  );
}
