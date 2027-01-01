"use client";

/**
 * Department tree editor (M-02-T09, wireframe m02-304), `/o/:org/people/departments`:
 *
 * - the tree (`role="tree"`, one `treeitem` per department with its level): code, name, people
 *   and positions; filter and "Show archived";
 * - **move** by dragging a row's handle onto another department (HTML drag and drop), or from
 *   the keyboard with the row's **Move to…** list (only valid parents are offered: never the
 *   department itself or one of its sub-departments). The server refuses loops too. Each move
 *   shows a toast with **Undo** (moves it back to its previous parent);
 * - the detail panel: code, name, parent, cost centre (tracking option) with Save; **Archive**
 *   (refused while people hold its positions or it has sub-departments — the reason is shown;
 *   Undo restores) and **Restore** for archived ones; positions with FTE and pay grade, and
 *   "Add position";
 * - "New department" form.
 */
import { Button, ToastProvider, useToast } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { dtm } from "./messages";
import { structureApi, subtree, treeOrder, type Department, type Position } from "./structureApi";

type Errors = Record<string, string[]>;

function reason(body: unknown): string {
  if (!body || typeof body !== "object") return "";
  const data = body as Record<string, unknown>;
  if (typeof data.detail === "string") return data.detail;
  return Object.values(data)
    .flatMap((v) => (Array.isArray(v) ? v : []))
    .map(String)
    .join(" ");
}

function Text({
  label,
  value,
  onChange,
  hint,
  errors,
  name,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  hint?: string;
  errors?: string[];
  name: string;
}) {
  const id = useId();
  return (
    <div className="grid gap-1" data-field={name}>
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      <input
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={errors?.length ? true : undefined}
        className="min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm"
      />
      {hint ? <p className="text-xs text-fg-muted">{hint}</p> : null}
      {errors?.length ? (
        <p className="text-sm font-medium text-fg-danger">{errors.join(" ")}</p>
      ) : null}
    </div>
  );
}

function ParentSelect({
  label,
  value,
  options,
  onChange,
  name,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
  name: string;
}) {
  const id = useId();
  return (
    <div className="grid gap-1" data-field={name}>
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="min-h-11 rounded-md border border-border-strong bg-surface px-2 text-sm"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}

export function DepartmentTree({ org }: { org: string }) {
  const fm = useFormatMessage();
  return (
    <ToastProvider labels={{ region: fm(dtm.region), close: fm(dtm.close) }}>
      <DepartmentTreeInner org={org} />
    </ToastProvider>
  );
}

function DepartmentTreeInner({ org }: { org: string }) {
  const fm = useFormatMessage();
  const { toast } = useToast();
  const [rows, setRows] = useState<Department[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [archived, setArchived] = useState(false);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [creating, setCreating] = useState(false);
  const [dragging, setDragging] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  const load = useCallback(async () => {
    const result = await structureApi.departments(org, archived);
    if (result.status === 200) {
      setRows(result.body.results);
      setState("ready");
    } else setState("error");
  }, [org, archived]);

  useEffect(() => {
    void load();
  }, [load, attempt]);

  const ordered = useMemo(() => treeOrder(rows), [rows]);
  const visible = filter.trim()
    ? ordered.filter((r) =>
        `${r.code} ${r.name}`.toLowerCase().includes(filter.trim().toLowerCase()),
      )
    : ordered;
  const byId = new Map(rows.map((r) => [r.id, r]));
  const current = selected ? (byId.get(selected) ?? null) : null;

  const parentOptions = (department: Department | null) => {
    const blocked = department ? subtree(rows, department.id) : new Set<string>();
    return [
      { value: "", label: fm(dtm.topLevel) },
      ...ordered
        .filter((r) => !r.archived && !blocked.has(r.id))
        .map((r) => ({ value: r.id, label: `${"— ".repeat(r.depth)}${r.code} · ${r.name}` })),
    ];
  };

  const moveTo = async (department: Department, parent: string | null) => {
    if ((department.parent ?? null) === parent) return;
    const result = await structureApi.updateDepartment(org, department.id, { parent });
    if (result.status !== 200) {
      setNotice(fm(dtm.refused, { reason: reason(result.body) }));
      return;
    }
    setNotice("");
    await load();
    const previous = result.body.previous_parent ?? null;
    const target = parent ? byId.get(parent) : undefined;
    toast({
      title: target
        ? fm(dtm.moved, { name: department.name, parent: target.name })
        : fm(dtm.movedTop, { name: department.name }),
      undo: {
        label: fm(dtm.undo),
        altText: fm(dtm.undoAlt),
        onUndo: () => {
          void structureApi
            .updateDepartment(org, department.id, { parent: previous })
            .then(() => load());
        },
      },
    });
  };

  const archive = async (department: Department) => {
    const result = await structureApi.archiveDepartment(org, department.id);
    if (result.status !== 204) {
      setNotice(fm(dtm.refused, { reason: reason(result.body) }));
      return;
    }
    setNotice("");
    setSelected(null);
    await load();
    toast({
      title: fm(dtm.archived, { name: department.name }),
      undo: {
        label: fm(dtm.undo),
        altText: fm(dtm.undoAlt),
        onUndo: () => {
          void structureApi.restoreDepartment(org, department.id).then(() => load());
        },
      },
    });
  };

  if (state === "loading") return <p role="status">{fm(dtm.tree)}</p>;
  if (state === "error")
    return (
      <div role="alert" className="flex flex-col gap-2">
        <p>{fm(dtm.failed)}</p>
        <div>
          <Button size="sm" onClick={() => setAttempt((n) => n + 1)}>
            {fm(dtm.retry)}
          </Button>
        </div>
      </div>
    );

  return (
    <div className="flex flex-col gap-5" data-department-tree="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="page-title">{fm(dtm.title)}</h1>
        <div className="flex gap-2">
          <Link
            href={`/o/${org}/people/org-chart`}
            className="n9-press rounded-[0.8125rem] border border-border px-3 py-2 text-sm text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
          >
            {fm(dtm.orgChart)}
          </Link>
          <Button variant="primary" onClick={() => setCreating(true)}>
            {fm(dtm.add)}
          </Button>
        </div>
      </div>
      <p role="status" aria-live="polite" className="text-sm font-medium text-fg-danger">
        {notice}
      </p>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <section className="flex flex-col gap-3" aria-label={fm(dtm.tree)}>
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="search"
              aria-label={fm(dtm.filter)}
              placeholder={fm(dtm.filter)}
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              className="min-h-11 flex-1 rounded-md border border-border-strong bg-surface px-3 text-sm"
            />
            <label className="flex min-h-11 items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={archived}
                onChange={(event) => setArchived(event.target.checked)}
              />
              {fm(dtm.showArchived)}
            </label>
          </div>
          {visible.length === 0 ? (
            <p className="n9-none" data-size="page">
              {fm(dtm.empty)}
            </p>
          ) : (
            <ul role="tree" aria-label={fm(dtm.tree)} className="flex flex-col gap-1">
              {visible.map((row) => (
                <li
                  key={row.id}
                  role="treeitem"
                  aria-level={row.depth + 1}
                  aria-selected={row.id === selected}
                  data-department={row.code}
                  onDragOver={(event) => {
                    if (dragging && !subtree(rows, dragging).has(row.id)) event.preventDefault();
                  }}
                  onDrop={(event) => {
                    event.preventDefault();
                    const source = dragging ? byId.get(dragging) : undefined;
                    setDragging(null);
                    if (source && !row.archived) void moveTo(source, row.id);
                  }}
                  className={`flex flex-wrap items-center gap-2 rounded-md border px-2 py-1 ${
                    row.id === selected
                      ? "border-border-strong bg-surface-muted"
                      : "border-transparent"
                  }`}
                  style={{ marginInlineStart: `${row.depth * 1.5}rem` }}
                >
                  <button
                    type="button"
                    draggable={!row.archived}
                    onDragStart={(event) => {
                      setDragging(row.id);
                      event.dataTransfer?.setData("text/plain", row.id);
                    }}
                    onDragEnd={() => setDragging(null)}
                    aria-label={fm(dtm.dragHandle, { name: row.name })}
                    className="min-h-11 cursor-grab px-1 text-fg-muted"
                  >
                    <span aria-hidden="true" className="before:content-['⋮⋮']" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setSelected(row.id)}
                    className="flex min-h-11 flex-1 items-center gap-3 text-start"
                  >
                    <span className="font-semibold">{row.code}</span>
                    <span>{row.name}</span>
                    {row.archived ? (
                      <span className="text-xs text-fg-muted">{fm(dtm.archivedBadge)}</span>
                    ) : null}
                    <span className="ms-auto text-xs text-fg-muted">
                      {fm(dtm.counts, { people: row.people, positions: row.positions })}
                    </span>
                  </button>
                  {!row.archived ? (
                    <select
                      aria-label={fm(dtm.moveToLabel, { name: row.name })}
                      value=""
                      onChange={(event) => {
                        const value = event.target.value;
                        if (value === "__none__") return;
                        void moveTo(row, value || null);
                      }}
                      className="min-h-11 rounded-md border border-border bg-surface px-1 text-xs"
                    >
                      <option value="__none__">{fm(dtm.moveTo)}</option>
                      {parentOptions(row)
                        .filter((o) => o.value !== (row.parent ?? ""))
                        .map((o) => (
                          <option key={o.value || "top"} value={o.value}>
                            {o.label}
                          </option>
                        ))}
                    </select>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
          <p className="text-xs text-fg-muted">{fm(dtm.dropHint)}</p>
        </section>
        <section className="flex flex-col gap-4 rounded-md border border-border p-4">
          {creating ? (
            <DepartmentForm
              key="new"
              org={org}
              parentOptions={parentOptions(null)}
              onDone={async (saved) => {
                setCreating(false);
                await load();
                if (saved) setSelected(saved.id);
              }}
            />
          ) : current ? (
            <>
              <DepartmentForm
                key={current.id}
                org={org}
                department={current}
                parentOptions={parentOptions(current)}
                onDone={() => load()}
              />
              <div className="flex gap-2">
                {current.archived ? (
                  <Button
                    size="sm"
                    onClick={() =>
                      void structureApi.restoreDepartment(org, current.id).then(() => load())
                    }
                  >
                    {fm(dtm.restore)}
                  </Button>
                ) : (
                  <Button size="sm" variant="secondary" onClick={() => void archive(current)}>
                    {fm(dtm.archive)}
                  </Button>
                )}
              </div>
              <Positions org={org} department={current} onChange={() => load()} />
            </>
          ) : (
            <p className="text-sm text-fg-muted">{fm(dtm.pick)}</p>
          )}
        </section>
      </div>
    </div>
  );
}

function DepartmentForm({
  org,
  department,
  parentOptions,
  onDone,
}: {
  org: string;
  department?: Department;
  parentOptions: { value: string; label: string }[];
  onDone: (saved: Department | null) => void | Promise<void>;
}) {
  const fm = useFormatMessage();
  const [code, setCode] = useState(department?.code ?? "");
  const [name, setName] = useState(department?.name ?? "");
  const [parent, setParent] = useState(department?.parent ?? "");
  const [tracking, setTracking] = useState(department?.tracking_option ?? "");
  const [errors, setErrors] = useState<Errors>({});

  const submit = async () => {
    const body = { code, name, parent: parent || null, tracking_option: tracking };
    const result = department
      ? await structureApi.updateDepartment(org, department.id, body)
      : await structureApi.createDepartment(org, body);
    if (result.status === 200 || result.status === 201) {
      setErrors({});
      await onDone(result.body);
    } else setErrors((result.body ?? {}) as unknown as Errors);
  };

  return (
    <form
      className="grid gap-3 sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
      aria-label={department ? department.name : fm(dtm.add)}
    >
      <Text name="code" label={fm(dtm.code)} value={code} onChange={setCode} errors={errors.code} />
      <Text name="name" label={fm(dtm.name)} value={name} onChange={setName} errors={errors.name} />
      <ParentSelect
        name="parent"
        label={fm(dtm.parent)}
        value={parent}
        options={parentOptions}
        onChange={setParent}
      />
      <Text
        name="tracking_option"
        label={fm(dtm.tracking)}
        value={tracking}
        onChange={setTracking}
        hint={fm(dtm.trackingHint)}
        errors={errors.tracking_option}
      />
      {errors.parent?.length ? (
        <p className="text-sm font-medium text-fg-danger sm:col-span-2">
          {errors.parent.join(" ")}
        </p>
      ) : null}
      <div className="flex gap-2 sm:col-span-2">
        <Button variant="primary" type="submit">
          {department ? fm(dtm.save) : fm(dtm.create)}
        </Button>
        {!department ? (
          <Button variant="secondary" onClick={() => void onDone(null)}>
            {fm(dtm.cancel)}
          </Button>
        ) : null}
      </div>
    </form>
  );
}

function Positions({
  org,
  department,
  onChange,
}: {
  org: string;
  department: Department;
  onChange: () => void;
}) {
  const fm = useFormatMessage();
  const [rows, setRows] = useState<Position[]>([]);
  const [form, setForm] = useState({ title: "", fte: "1.00", min: "", max: "" });
  const [errors, setErrors] = useState<Errors>({});

  const load = useCallback(async () => {
    const result = await structureApi.positions(org, department.id);
    if (result.status === 200) setRows(result.body.results);
  }, [org, department.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const add = async () => {
    const result = await structureApi.createPosition(org, {
      title: form.title,
      department: department.id,
      fte: form.fte || "1.00",
      pay_grade_min: form.min || null,
      pay_grade_max: form.max || null,
    });
    if (result.status === 201) {
      setForm({ title: "", fte: "1.00", min: "", max: "" });
      setErrors({});
      await load();
      onChange();
    } else setErrors((result.body ?? {}) as unknown as Errors);
  };

  const cell = (value: ReactNode) => <td className="py-1 pe-3">{value}</td>;
  return (
    <section className="flex flex-col gap-2" aria-label={fm(dtm.positions)}>
      <h2 className="text-base font-semibold text-fg">{fm(dtm.positions)}</h2>
      {rows.length === 0 ? (
        <p className="n9-none">{fm(dtm.noPositions)}</p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="text-sm">
            <thead>
              <tr>
                <th scope="col" className="text-start">
                  {fm(dtm.positionTitle)}
                </th>
                <th scope="col" className="text-start">
                  {fm(dtm.fte)}
                </th>
                <th scope="col" className="text-start">
                  {fm(dtm.payGrade)}
                </th>
                <th scope="col" className="text-start">
                  {fm(dtm.people)}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id} className="border-t border-border">
                  {cell(p.title)}
                  {cell(p.fte)}
                  {cell(
                    p.pay_grade_min || p.pay_grade_max
                      ? fm(dtm.gradeRange, {
                          min: p.pay_grade_min ?? "",
                          max: p.pay_grade_max ?? "",
                        })
                      : null,
                  )}
                  {cell(p.people)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="grid gap-2 md:grid-cols-4">
        <Text
          name="position_title"
          label={fm(dtm.positionTitle)}
          value={form.title}
          onChange={(title) => setForm((f) => ({ ...f, title }))}
          errors={errors.title}
        />
        <Text
          name="position_fte"
          label={fm(dtm.fte)}
          value={form.fte}
          onChange={(fte) => setForm((f) => ({ ...f, fte }))}
          errors={errors.fte}
        />
        <Text
          name="position_min"
          label={fm(dtm.gradeMin)}
          value={form.min}
          onChange={(min) => setForm((f) => ({ ...f, min }))}
          errors={errors.pay_grade_min}
        />
        <Text
          name="position_max"
          label={fm(dtm.gradeMax)}
          value={form.max}
          onChange={(max) => setForm((f) => ({ ...f, max }))}
          errors={errors.pay_grade_max}
        />
      </div>
      <div>
        <Button size="sm" onClick={() => void add()} disabled={!form.title}>
          {fm(dtm.addPosition)}
        </Button>
      </div>
    </section>
  );
}
