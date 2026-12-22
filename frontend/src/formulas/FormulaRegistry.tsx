"use client";

/**
 * Formula Registry admin (H-11-T06, ADR-0014), `/o/:org/settings/formulas`: every formula version
 * the organisation sees (its own, its practices', Numo9's defaults) with status and the version in
 * use; a version's detail — highlighted expression, inputs with units, author and approver, the
 * "Numo9 default — replace with client formula" label —, the editor (expression with syntax
 * highlighting and undeclared names flagged, the inputs schema editor, result unit, effective date,
 * source; "Verify" runs the server validation on the samples), the test console (own numbers,
 * nothing saved), Approve (never by the author: the server refuses and the button explains) and
 * Retire, and the version history with a diff against any other version.
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  Select,
  type BadgeTone,
} from "@numo9/ui";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { fm9 } from "./formulaMessages";
import {
  changedFields,
  diffExpression,
  diffInputs,
  FUNCTIONS,
  tokenize,
  unknownNames,
  type TokenKind,
} from "./formulaText";
import {
  formulasApi,
  refusalMessage,
  type Formula,
  type FormulaDetail,
  type FormulaDraft,
  type FormulaInput,
} from "./formulasApi";

const STATUS_TONE: Record<string, BadgeTone> = {
  draft: "warning",
  approved: "success",
  retired: "neutral",
};

const TOKEN_CLASS: Record<TokenKind, string> = {
  number: "text-fg-info",
  input: "font-semibold text-fg",
  unknown: "text-fg-danger underline decoration-wavy",
  function: "text-fg-accent-strong font-semibold",
  operator: "text-fg-muted",
  paren: "text-fg-muted",
  comma: "text-fg-muted",
  space: "",
  invalid: "bg-surface-danger-subtle text-fg-danger",
};

/** The expression with syntax highlighting (inputs bold, functions accented, unknown names
 * underlined in red). */
export function HighlightedExpression({
  expression,
  inputs,
  label,
}: Readonly<{ expression: string; inputs: readonly string[]; label: string }>) {
  return (
    <code
      aria-label={label}
      className="block rounded-md border border-border bg-surface-subtle px-3 py-2 font-mono text-sm break-all whitespace-pre-wrap"
      data-highlighted=""
    >
      {tokenize(expression, inputs).map((token, index) => (
        <span key={index} className={TOKEN_CLASS[token.kind]} data-token={token.kind}>
          {token.text}
        </span>
      ))}
    </code>
  );
}

const EMPTY_INPUT: FormulaInput = {
  name: "",
  label: "",
  unit: "",
  min: null,
  max: null,
  exclusive_min: false,
  sample: null,
};

interface EditorState {
  mode: "new" | "edit" | "from";
  id?: string;
  title: string;
  draft: FormulaDraft;
}

function draftOf(formula: Formula): FormulaDraft {
  return {
    key: formula.key,
    name: formula.name,
    description: formula.description,
    expression: formula.expression,
    inputs: formula.inputs.map((row) => ({ ...row })),
    output_unit: formula.output_unit,
    effective_from: formula.effective_from,
    source_note: formula.is_default ? "" : formula.source_note,
  };
}

/** The editor: expression with highlighting, the inputs schema, unit, date, source; Check and
 * Save draft. */
function FormulaEditor({
  org,
  state,
  onClose,
  onSaved,
}: Readonly<{
  org: string;
  state: EditorState;
  onClose: () => void;
  onSaved: (formula: Formula) => void;
}>) {
  const fm = useFormatMessage();
  const [draft, setDraft] = useState<FormulaDraft>(state.draft);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [checked, setChecked] = useState("");
  const [busy, setBusy] = useState(false);
  const names = draft.inputs.map((row) => row.name).filter(Boolean);
  const unknown = unknownNames(draft.expression, names);
  const patch = (fields: Partial<FormulaDraft>) => {
    setDraft((d) => ({ ...d, ...fields }));
    setChecked("");
  };
  const setInput = (index: number, fields: Partial<FormulaInput>) =>
    patch({ inputs: draft.inputs.map((row, i) => (i === index ? { ...row, ...fields } : row)) });

  const showErrors = (body: { errors?: { field: string; detail: string }[]; detail?: string }) => {
    const found: Record<string, string> = {};
    for (const e of body.errors ?? []) found[e.field] ??= e.detail;
    if (!body.errors?.length && body.detail) found.form = body.detail;
    setErrors(found);
  };

  const check = async () => {
    setBusy(true);
    const result = await formulasApi.check(org, draft.expression, draft.inputs);
    setBusy(false);
    if (result.status === 200) {
      setErrors({});
      const unit = draft.output_unit;
      const lines = [fm(fm9.checkResult, { value: result.body.sample_result, unit })];
      if (result.body.unused.length)
        lines.push(fm(fm9.unused, { names: result.body.unused.join(", ") }));
      setChecked(lines.join(" "));
    } else showErrors(result.body);
  };

  const save = async () => {
    setBusy(true);
    const result =
      state.mode === "edit" && state.id
        ? await formulasApi.update(org, state.id, draft)
        : await formulasApi.create(org, draft);
    setBusy(false);
    if (result.status === 200 || result.status === 201) onSaved(result.body);
    else showErrors(result.body);
  };

  const field = "flex flex-col gap-1 text-xs font-semibold text-fg";
  const error = (name: string) =>
    errors[name] ? (
      <span className="text-xs font-normal text-fg-danger" data-error={name}>
        {errors[name]}
      </span>
    ) : null;
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      title={state.title}
      closeLabel={fm(fm9.close)}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(fm9.cancel)}
          </Button>
          <Button variant="secondary" disabled={busy} onClick={() => void check()}>
            {fm(fm9.check)}
          </Button>
          <Button variant="primary" disabled={busy} onClick={() => void save()}>
            {fm(fm9.save)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3" data-formula-editor="">
        {errors.form ? (
          <p role="alert" className="text-sm text-fg-danger">
            {errors.form}
          </p>
        ) : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <label className={field}>
            {fm(fm9.key)}
            <Input
              value={draft.key}
              disabled={state.mode !== "new"}
              placeholder={fm(fm9.keyPlaceholder)}
              onChange={(e) => patch({ key: e.target.value })}
              invalid={!!errors.key}
            />
            {error("key")}
          </label>
          <label className={field}>
            {fm(fm9.name)}
            <Input value={draft.name} onChange={(e) => patch({ name: e.target.value })} />
          </label>
        </div>
        <label className={field}>
          {fm(fm9.expression)}
          <textarea
            value={draft.expression}
            rows={2}
            spellCheck={false}
            className="w-full rounded-md border border-border bg-surface p-2 font-mono text-sm text-fg"
            aria-invalid={!!errors.expression}
            onChange={(e) => patch({ expression: e.target.value })}
          />
          <span className="font-normal text-fg-muted">
            {fm(fm9.expressionHelp, { functions: FUNCTIONS.join(", ") })}
          </span>
          {error("expression")}
        </label>
        <HighlightedExpression
          expression={draft.expression}
          inputs={names}
          label={fm(fm9.highlighted)}
        />
        {unknown.length ? (
          <p className="text-xs text-fg-warning" data-unknown-names="">
            {fm(fm9.unknownNames, { names: unknown.join(", ") })}
          </p>
        ) : null}
        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-semibold text-fg">{fm(fm9.inputs)}</legend>
          {error("inputs")}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[44rem] text-sm">
              <thead>
                <tr className="text-xs text-fg-muted">
                  {[fm9.inputName, fm9.inputLabel, fm9.inputUnit, fm9.inputMin, fm9.inputMax].map(
                    (m) => (
                      <th key={m.id} className="px-1 text-start">
                        {fm(m)}
                      </th>
                    ),
                  )}
                  <th className="px-1 text-start">{fm(fm9.inputAboveMin)}</th>
                  <th className="px-1 text-start">{fm(fm9.inputSample)}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {draft.inputs.map((row, index) => {
                  const n = index + 1;
                  const cell = (
                    key: "name" | "label" | "unit" | "min" | "max" | "sample",
                    label: string,
                  ) => (
                    <td className="px-1 py-1">
                      <Input
                        aria-label={fm(fm9.inputField, { field: label, n })}
                        value={row[key] ?? ""}
                        numeric={key === "min" || key === "max" || key === "sample"}
                        onChange={(e) =>
                          setInput(index, {
                            [key]:
                              e.target.value === "" && key !== "name" && key !== "label"
                                ? key === "unit"
                                  ? ""
                                  : null
                                : e.target.value,
                          })
                        }
                      />
                    </td>
                  );
                  return (
                    <tr key={index} data-input-row={n}>
                      {cell("name", fm(fm9.inputName))}
                      {cell("label", fm(fm9.inputLabel))}
                      {cell("unit", fm(fm9.inputUnit))}
                      {cell("min", fm(fm9.inputMin))}
                      {cell("max", fm(fm9.inputMax))}
                      <td className="px-1 py-1 text-center">
                        <Checkbox
                          aria-label={fm(fm9.inputField, { field: fm(fm9.inputAboveMin), n })}
                          checked={row.exclusive_min}
                          onCheckedChange={(v) => setInput(index, { exclusive_min: v === true })}
                        />
                      </td>
                      {cell("sample", fm(fm9.inputSample))}
                      <td className="px-1 py-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() =>
                            patch({ inputs: draft.inputs.filter((_, i) => i !== index) })
                          }
                        >
                          {fm(fm9.removeInput, { n })}
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Button
            variant="secondary"
            size="sm"
            className="self-start"
            onClick={() => patch({ inputs: [...draft.inputs, { ...EMPTY_INPUT }] })}
          >
            {fm(fm9.addInput)}
          </Button>
        </fieldset>
        <div className="grid gap-3 md:grid-cols-3">
          <label className={field}>
            {fm(fm9.outputUnit)}
            <Input
              value={draft.output_unit}
              onChange={(e) => patch({ output_unit: e.target.value })}
            />
          </label>
          <label className={field}>
            {fm(fm9.effectiveFrom)}
            <Input
              type="date"
              value={draft.effective_from}
              onChange={(e) => patch({ effective_from: e.target.value })}
              invalid={!!errors.effective_from}
            />
            {error("effective_from")}
          </label>
          <label className={field}>
            {fm(fm9.sourceNote)}
            <Input
              value={draft.source_note ?? ""}
              onChange={(e) => patch({ source_note: e.target.value })}
            />
          </label>
        </div>
        {checked ? (
          <p role="status" className="text-sm text-fg-success" data-check-result="">
            {checked}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}

/** The test console: the version on typed inputs (samples first); nothing is saved. */
function TestConsole({ org, formula }: Readonly<{ org: string; formula: Formula }>) {
  const fm = useFormatMessage();
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(formula.inputs.map((row) => [row.name, row.sample ?? ""])),
  );
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const run = async () => {
    setError("");
    setResult("");
    const answer = await formulasApi.test(org, formula.id, values);
    if (answer.status === 200)
      setResult(fm(fm9.result, { value: answer.body.value, unit: answer.body.output_unit }));
    else setError(refusalMessage(answer.body));
  };
  return (
    <section aria-label={fm(fm9.console)} className="flex flex-col gap-2" data-test-console="">
      <h3 className="text-sm font-semibold text-fg">{fm(fm9.console)}</h3>
      <p className="text-xs text-fg-muted">{fm(fm9.consoleIntro)}</p>
      <div className="grid gap-2 md:grid-cols-3">
        {formula.inputs.map((row) => (
          <label key={row.name} className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(fm9.consoleInput, { label: row.label, name: row.name, unit: row.unit || "—" })}
            <Input
              numeric
              inputMode="decimal"
              value={values[row.name] ?? ""}
              onChange={(e) => setValues((v) => ({ ...v, [row.name]: e.target.value }))}
            />
          </label>
        ))}
      </div>
      <Button variant="secondary" size="sm" className="self-start" onClick={() => void run()}>
        {fm(fm9.run)}
      </Button>
      {result ? (
        <p role="status" className="text-sm font-semibold text-fg" data-test-result="">
          {result}
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}

/** The version history with a diff of the shown version against a chosen one. */
function HistoryDiff({ detail }: Readonly<{ detail: FormulaDetail }>) {
  const fm = useFormatMessage();
  const others = detail.history.filter((f) => f.id !== detail.id);
  const [other, setOther] = useState(others[0]?.id ?? "");
  const chosen = others.find((f) => f.id === other);
  const [older, newer] =
    chosen && chosen.version > detail.version ? [detail, chosen] : [chosen, detail];
  return (
    <section aria-label={fm(fm9.history)} className="flex flex-col gap-2" data-history="">
      <h3 className="text-sm font-semibold text-fg">{fm(fm9.history)}</h3>
      <ul className="flex flex-col gap-1 text-sm">
        {detail.history.map((f) => (
          <li key={f.id} className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{fm(fm9.versionLabel, { version: f.version })}</span>
            <Badge tone={STATUS_TONE[f.status] ?? "neutral"}>
              {fm(fm9.status, { status: f.status })}
            </Badge>
            <span className="text-fg-muted">
              {fm(fm9.historyMeta, {
                level: fm(fm9.scope, { scope: f.scope, owner: f.owner ?? "" }),
                date: f.effective_from,
              })}
            </span>
          </li>
        ))}
      </ul>
      {others.length ? (
        <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
          {fm(fm9.compare)}
          <Select
            aria-label={fm(fm9.compare)}
            placeholder={fm(fm9.noCompare)}
            value={other || undefined}
            onValueChange={setOther}
            options={others.map((f) => ({
              value: f.id,
              label: `${fm(fm9.versionLabel, { version: f.version })} · ${fm(fm9.scope, { scope: f.scope, owner: f.owner ?? "" })}`,
            }))}
          />
        </label>
      ) : null}
      {older && newer ? <Diff before={older} after={newer} /> : null}
    </section>
  );
}

function Diff({ before, after }: Readonly<{ before: Formula; after: Formula }>) {
  const fm = useFormatMessage();
  const segments = diffExpression(before.expression, after.expression);
  const inputs = diffInputs(before.inputs, after.inputs);
  const fields = changedFields(before, after).filter((f) => f !== "expression");
  const same = !inputs.length && !fields.length && segments.every((s) => s.op === "same");
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border p-3" data-diff="">
      <h4 className="text-sm font-semibold">
        {fm(fm9.diffTitle, { from: before.version, to: after.version })}
      </h4>
      {same ? <p className="text-sm text-fg-muted">{fm(fm9.diffNone)}</p> : null}
      <p className="font-mono text-sm" data-diff-expression="">
        {segments.map((s, i) =>
          s.op === "same" ? (
            <span key={i} className="me-1">
              {s.text}
            </span>
          ) : s.op === "add" ? (
            <ins key={i} className="me-1 bg-surface-success-subtle text-fg-success no-underline">
              <span className="sr-only">{fm(fm9.diffAdded)}</span>
              {s.text}
            </ins>
          ) : (
            <del key={i} className="me-1 bg-surface-danger-subtle text-fg-danger">
              <span className="sr-only">{fm(fm9.diffRemoved)}</span>
              {s.text}
            </del>
          ),
        )}
      </p>
      <ul className="text-sm" data-diff-inputs="">
        {inputs.map((c) => (
          <li key={c.name}>
            {fm(fm9.inputChange, { name: c.name, change: c.change, fields: c.fields.join(", ") })}
          </li>
        ))}
        {fields.map((f) => (
          <li key={f}>
            {fm(fm9.fieldChange, {
              field: f,
              before: String(before[f as keyof Formula] ?? "—"),
              after: String(after[f as keyof Formula] ?? "—"),
            })}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function FormulaRegistry({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const [rows, setRows] = useState<Formula[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [status, setStatus] = useState("");
  const [detail, setDetail] = useState<FormulaDetail | null>(null);
  const [editor, setEditor] = useState<EditorState | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setFailed(false);
    const result = await formulasApi.list(org, { status });
    if (result.status !== 200) {
      setFailed(true);
      return;
    }
    setRows(result.body.results);
  }, [org, status]);

  useEffect(() => {
    void load();
  }, [load]);

  const open = async (id: string) => {
    setError("");
    const result = await formulasApi.get(org, id);
    if (result.status === 200) setDetail(result.body);
  };

  const act = async (action: "approve" | "retire") => {
    if (!detail) return;
    setError("");
    const result = await formulasApi[action](org, detail.id);
    if (result.status === 200) {
      const message = action === "approve" ? fm9.approvedDone : fm9.retiredDone;
      setNotice(fm(message, { key: detail.key, version: detail.version }));
      await open(detail.id);
      void load();
    } else setError(refusalMessage(result.body));
  };

  const today = useMemo(() => new Date().toISOString().slice(0, 10), []);
  const startNew = () =>
    setEditor({
      mode: "new",
      title: fm(fm9.editorTitleNew),
      draft: {
        key: "",
        name: "",
        expression: "",
        inputs: [{ ...EMPTY_INPUT }],
        output_unit: "",
        effective_from: today,
        source_note: "",
      },
    });

  const cell = "px-2 py-2 align-middle";
  return (
    <div className="flex flex-col gap-4" data-formula-registry="">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(fm9.title)}</h1>
        <Button variant="primary" className="ms-auto" onClick={startNew}>
          {fm(fm9.newFormula)}
        </Button>
      </div>
      <p className="text-sm text-fg-muted">{fm(fm9.intro)}</p>
      {notice ? (
        <p role="status" className="text-sm text-fg-success">
          {notice}
        </p>
      ) : null}
      <label className="flex max-w-xs flex-col gap-1 text-xs font-semibold text-fg">
        {fm(fm9.statusFilter)}
        <Select
          aria-label={fm(fm9.statusFilter)}
          value={status || "all"}
          onValueChange={(v) => setStatus(v === "all" ? "" : v)}
          options={[
            { value: "all", label: fm(fm9.allStatuses) },
            ...(["draft", "approved", "retired"] as const).map((s) => ({
              value: s,
              label: fm(fm9.status, { status: s }),
            })),
          ]}
        />
      </label>
      {failed ? (
        <ErrorState
          title={fm(fm9.loadFailed)}
          retryLabel={fm(fm9.retry)}
          onRetry={() => void load()}
          headingLevel={2}
        />
      ) : null}
      {rows && !rows.length ? <EmptyState title={fm(fm9.empty)} headingLevel={2} /> : null}
      {rows?.length ? (
        <section aria-label={fm(fm9.listLabel)} className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[48rem] text-sm">
            <thead>
              <tr className="border-b border-border text-xs text-fg-muted">
                <th className={`${cell} text-start`}>{fm(fm9.colKey)}</th>
                <th className={`${cell} text-start`}>{fm(fm9.colName)}</th>
                <th className={`${cell} text-start`}>{fm(fm9.colVersion)}</th>
                <th className={`${cell} text-start`}>{fm(fm9.colStatus)}</th>
                <th className={`${cell} text-start`}>{fm(fm9.colOwner)}</th>
                <th className={`${cell} text-start`}>{fm(fm9.colEffective)}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((f) => (
                <tr
                  key={f.id}
                  className="border-b border-border"
                  data-formula={`${f.key}@${f.version}`}
                  aria-current={detail?.id === f.id ? "true" : undefined}
                >
                  <td className={cell}>
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={fm(fm9.open, { key: f.key, version: f.version })}
                      onClick={() => void open(f.id)}
                    >
                      <span className="font-mono">{f.key}</span>
                    </Button>
                  </td>
                  <td className={cell}>{f.name}</td>
                  <td className={`${cell} flex items-center gap-2`}>
                    <span>{fm(fm9.versionLabel, { version: f.version })}</span>
                    {f.in_use ? <Badge tone="accent">{fm(fm9.inUse)}</Badge> : null}
                  </td>
                  <td className={cell}>
                    <Badge tone={STATUS_TONE[f.status] ?? "neutral"}>
                      {fm(fm9.status, { status: f.status })}
                    </Badge>
                  </td>
                  <td className={cell}>
                    {fm(fm9.scope, { scope: f.scope, owner: f.owner ?? "" })}
                  </td>
                  <td className={cell}>{f.effective_from}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}
      {detail ? (
        <article
          aria-label={fm(fm9.articleLabel, { key: detail.key, version: detail.version })}
          className="flex flex-col gap-4 rounded-lg border border-border p-4"
          data-formula-detail={detail.id}
        >
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold text-fg">
              {fm(fm9.detailHeading, {
                name: detail.name,
                key: detail.key,
                version: detail.version,
              })}
            </h2>
            <Badge tone={STATUS_TONE[detail.status] ?? "neutral"}>
              {fm(fm9.status, { status: detail.status })}
            </Badge>
            {detail.in_use ? <Badge tone="accent">{fm(fm9.inUse)}</Badge> : null}
          </div>
          {detail.is_default ? (
            <p className="text-sm text-fg-warning" data-default-note="">
              {fm(fm9.defaultNote)}
            </p>
          ) : detail.source_note ? (
            <p className="text-sm text-fg-muted">{detail.source_note}</p>
          ) : null}
          {detail.description ? <p className="text-sm">{detail.description}</p> : null}
          <HighlightedExpression
            expression={detail.expression}
            inputs={detail.inputs.map((r) => r.name)}
            label={fm(fm9.highlighted)}
          />
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="text-sm" aria-label={fm(fm9.inputs)}>
              <thead>
                <tr className="text-xs text-fg-muted">
                  <th className="px-2 text-start">{fm(fm9.inputName)}</th>
                  <th className="px-2 text-start">{fm(fm9.inputLabel)}</th>
                  <th className="px-2 text-start">{fm(fm9.inputUnit)}</th>
                  <th className="px-2 text-start">{fm(fm9.inputMin)}</th>
                  <th className="px-2 text-start">{fm(fm9.inputSample)}</th>
                </tr>
              </thead>
              <tbody>
                {detail.inputs.map((row) => (
                  <tr key={row.name}>
                    <td className="px-2 font-mono">{row.name}</td>
                    <td className="px-2">{row.label}</td>
                    <td className="px-2">{row.unit}</td>
                    <td className="px-2">
                      {row.min === null
                        ? fm(fm9.none)
                        : fm(fm9.minValue, { exclusive: String(row.exclusive_min), min: row.min })}
                    </td>
                    <td className="px-2">{row.sample ?? fm(fm9.none)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="flex flex-wrap gap-x-3 text-xs text-fg-muted" data-formula-meta="">
            <span>
              {fm(fm9.meta, {
                unit: detail.output_unit || fm(fm9.none),
                date: detail.effective_from,
              })}
            </span>
            {detail.author ? <span>{fm(fm9.author, { name: detail.author })}</span> : null}
            {detail.approved_at ? (
              <span>
                {detail.approved_by
                  ? fm(fm9.approvedBy, {
                      name: detail.approved_by,
                      date: detail.approved_at.slice(0, 10),
                    })
                  : fm(fm9.approvedBySystem, { date: detail.approved_at.slice(0, 10) })}
              </span>
            ) : null}
          </p>
          {error ? (
            <p role="alert" className="text-sm text-fg-danger">
              {error}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            {detail.status === "draft" && detail.can_edit ? (
              <Button
                variant="secondary"
                onClick={() =>
                  setEditor({
                    mode: "edit",
                    id: detail.id,
                    title: fm(fm9.editorTitle, { key: detail.key, version: detail.version }),
                    draft: draftOf(detail),
                  })
                }
              >
                {fm(fm9.edit)}
              </Button>
            ) : null}
            <Button
              variant="secondary"
              onClick={() =>
                setEditor({
                  mode: "from",
                  title: fm(fm9.editorTitleFrom, { key: detail.key }),
                  draft: { ...draftOf(detail), from: detail.id, effective_from: today },
                })
              }
            >
              {fm(fm9.newVersion)}
            </Button>
            {detail.status === "draft" && detail.can_approve ? (
              <Button variant="primary" onClick={() => void act("approve")}>
                {fm(fm9.approve)}
              </Button>
            ) : null}
            {detail.status === "draft" && !detail.can_approve ? (
              <span className="self-center text-xs text-fg-muted">{fm(fm9.approveHint)}</span>
            ) : null}
            {detail.status === "approved" && detail.can_edit ? (
              <Button variant="secondary" onClick={() => void act("retire")}>
                {fm(fm9.retire)}
              </Button>
            ) : null}
          </div>
          <TestConsole key={detail.id} org={org} formula={detail} />
          <HistoryDiff key={`h-${detail.id}`} detail={detail} />
        </article>
      ) : null}
      {editor ? (
        <FormulaEditor
          org={org}
          state={editor}
          onClose={() => setEditor(null)}
          onSaved={(saved) => {
            setEditor(null);
            setNotice(fm(fm9.saved));
            void load();
            void open(saved.id);
          }}
        />
      ) : null}
    </div>
  );
}
