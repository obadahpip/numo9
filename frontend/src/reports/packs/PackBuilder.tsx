"use client";

/**
 * Pack builder (K-06-T09, wireframes K-06.1 and K-06.3), `/o/:org/reports/packs/:pack`: the
 * section palette from the section registry (reports, key figures, commentary, engagement
 * report and the sections other modules register; types outside the package are disabled), the
 * pack contents in order — drag and drop, ↑ / ↓ buttons, Alt+↑ / Alt+↓ on a focused section
 * (announced) and ✕ —, the selected section's options, the cover / contents options, schematic
 * page thumbnails in pack order, Save, Generate (period and book, a background job) and the runs
 * with Download and Publish. The order saved is the order of the PDF.
 */
import {
  Button,
  Checkbox,
  Dialog,
  ErrorState,
  Input,
  Select,
  Skeleton,
  formatDate,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useState, type KeyboardEvent } from "react";

import { useFormatMessage } from "@/i18n";

import {
  defaultOptions,
  moved,
  packsApi,
  toInput,
  type PackDefinition,
  type PackInput,
  type PackRun,
  type PackSection,
  type Palette,
  type SectionTypeInfo,
} from "./api";
import { pb, pm } from "./messages";

const OPTION_LABELS: Record<string, keyof typeof pb> = {
  report: "optReport",
  budget: "optBudget",
  heading: "optHeading",
  text: "optText",
  type: "optType",
  signing_accountant: "optSigning",
  report_date: "optReportDate",
  framework: "optFramework",
};
const TYPE_LABELS: Record<string, keyof typeof pb> = {
  compilation: "typeCompilation",
  review: "typeReview",
  ntr: "typeNtr",
};

let localIds = 0;
const localId = () => `new-${++localIds}`;

export function PackBuilder({ org, pack: packId }: { org: string; pack: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [pack, setPack] = useState<PackDefinition | null | "failed">(null);
  const [draft, setDraft] = useState<PackInput | null>(null);
  const [palette, setPalette] = useState<Palette | null>(null);
  const [runs, setRuns] = useState<PackRun[]>([]);
  const [selected, setSelected] = useState(0);
  const [dragging, setDragging] = useState<number | null>(null);
  const [announce, setAnnounce] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [period, setPeriod] = useState({ date_from: "", date_to: "", book: "accounting" });
  const [publishing, setPublishing] = useState<PackRun | null>(null);

  const loadRuns = useCallback(async () => {
    const result = await packsApi.runs(org, packId);
    if (result.status === 200) setRuns(result.body.results);
  }, [org, packId]);

  useEffect(() => {
    void packsApi.get(org, packId).then((result) => {
      if (result.status !== 200) {
        setPack("failed");
        return;
      }
      setPack(result.body);
      setDraft(toInput(result.body));
    });
    void packsApi.palette(org).then((result) => {
      if (result.status === 200) setPalette(result.body);
    });
    void loadRuns();
  }, [org, packId, loadRuns]);

  const types = useMemo(
    () => new Map((palette?.sections ?? []).map((type) => [type.key, type])),
    [palette],
  );
  const reportNames = useMemo(
    () => new Map((palette?.reports ?? []).map((r) => [r.id, r.name])),
    [palette],
  );

  if (pack === "failed")
    return (
      <ErrorState
        title={fm(pm.failed)}
        retryLabel={fm(pm.retry)}
        onRetry={() => window.location.reload()}
      />
    );
  if (pack === null || draft === null) return <Skeleton className="m-6 h-96" />;

  const sections = draft.sections;
  const titleOf = (section: PackSection): string => {
    if (section.title) return section.title;
    if (section.key === "report")
      return reportNames.get(String(section.options.report)) ?? String(section.options.report);
    if (section.key === "commentary" && section.options.heading)
      return String(section.options.heading);
    if (section.key === "engagement_report" && TYPE_LABELS[String(section.options.type)])
      return fm(pb[TYPE_LABELS[String(section.options.type)]!]);
    return types.get(section.key)?.label ?? section.key;
  };

  const setSections = (next: PackSection[]) => setDraft({ ...draft, sections: next });
  const move = (from: number, to: number) => {
    if (to < 0 || to >= sections.length) return;
    const next = moved(sections, from, to);
    setSections(next);
    setSelected(to);
    setAnnounce(
      fm(pb.movedTo, { title: titleOf(sections[from]!), position: to + 1, count: next.length }),
    );
  };
  const onKey = (index: number) => (event: KeyboardEvent) => {
    if (!event.altKey) return;
    if (event.key === "ArrowUp") {
      event.preventDefault();
      move(index, index - 1);
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      move(index, index + 1);
    }
  };
  const add = (type: SectionTypeInfo, extra: Record<string, unknown> = {}) => {
    setSections([
      ...sections,
      { id: localId(), key: type.key, title: "", options: defaultOptions(type, extra) },
    ]);
    setSelected(sections.length);
  };
  const setOption = (index: number, name: string, value: unknown) =>
    setSections(
      sections.map((s, i) =>
        i === index ? { ...s, options: { ...s.options, [name]: value } } : s,
      ),
    );

  async function save(): Promise<boolean> {
    const body = {
      ...draft!,
      sections: sections.map((s) => (s.id?.startsWith("new-") ? { ...s, id: undefined } : s)),
    };
    const result = await packsApi.update(org, packId, body);
    if (result.status === 200) {
      setPack(result.body);
      setDraft(toInput(result.body));
      setMessage(fm(pb.saved));
      return true;
    }
    setMessage(fm(pm.actionFailed, { reason: JSON.stringify(result.body) }));
    return false;
  }

  async function generate() {
    if (!(await save())) return;
    const result = await packsApi.generate(org, packId, {
      date_from: period.date_from || undefined,
      date_to: period.date_to || undefined,
      book: period.book,
    });
    setGenerating(false);
    if (result.status !== 202)
      setMessage(
        fm(pm.actionFailed, { reason: String(result.body.detail ?? fm(pm.unknownError)) }),
      );
    await loadRuns();
  }

  async function publish(run: PackRun) {
    setPublishing(null);
    const result = await packsApi.publish(org, run.id);
    if (result.status !== 200)
      setMessage(
        fm(pm.actionFailed, { reason: String(result.body.detail ?? fm(pm.unknownError)) }),
      );
    await loadRuns();
  }

  const status = (run: PackRun) => {
    if (run.status === "failed") return fm(pb.statusFailed, { reason: run.error?.detail ?? "" });
    if (run.status === "queued") return fm(pb.statusQueued);
    if (run.status === "running") return fm(pb.statusRunning);
    return fm(run.state === "published" ? pb.statusPublished : pb.statusDraft);
  };

  const current = sections[selected];
  const currentType = current ? types.get(current.key) : undefined;
  const groups: [string, SectionTypeInfo[]][] = [
    [fm(pb.groupReports), (palette?.sections ?? []).filter((t) => t.group === "reports")],
    [fm(pb.groupOther), (palette?.sections ?? []).filter((t) => t.group !== "reports")],
  ];
  const thumbs = [
    ...(draft.options.cover ? [fm(pb.thumbCover)] : []),
    ...(draft.options.contents ? [fm(pb.thumbContents)] : []),
    ...sections.map(titleOf),
  ];

  return (
    <div className="flex flex-col gap-6 p-6" data-pack-builder="">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{pack.name}</h1>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => void save()}>
            {fm(pb.save)}
          </Button>
          <Button onClick={() => setGenerating(true)}>{fm(pb.generate)}</Button>
        </div>
      </header>
      {message ? (
        <p role="status" className="text-sm">
          {message}
        </p>
      ) : null}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[18rem_1fr_22rem]">
        <section
          aria-labelledby="palette-title"
          className="flex flex-col gap-3 rounded-lg border border-border p-4"
        >
          <h2 id="palette-title" className="font-semibold">
            {fm(pb.palette)}
          </h2>
          {groups.map(([label, list]) => (
            <div key={label} className="flex flex-col gap-1" data-palette-group={label}>
              <h3 className="text-xs font-bold uppercase text-fg-muted">{label}</h3>
              {list.flatMap((type) =>
                type.key === "report"
                  ? (palette?.reports ?? []).map((report) => (
                      <Button
                        key={`report:${report.id}`}
                        variant="secondary"
                        size="sm"
                        disabled={!report.available}
                        title={report.available ? undefined : fm(pb.unavailable)}
                        onClick={() => add(type, { report: report.id })}
                      >
                        {fm(pb.add, { label: report.name })}
                      </Button>
                    ))
                  : [
                      <Button
                        key={type.key}
                        variant="secondary"
                        size="sm"
                        disabled={!type.available}
                        title={
                          type.available
                            ? type.owner !== "packs"
                              ? fm(pb.registeredBy, { owner: type.owner })
                              : type.description
                            : fm(pb.unavailable)
                        }
                        onClick={() =>
                          add(type, type.key === "engagement_report" ? { type: "compilation" } : {})
                        }
                      >
                        {fm(pb.add, { label: type.label })}
                      </Button>,
                    ],
              )}
            </div>
          ))}
        </section>

        <section
          aria-labelledby="contents-title"
          className="flex flex-col gap-3 rounded-lg border border-border p-4"
        >
          <h2 id="contents-title" className="font-semibold">
            {fm(pb.contents)}
          </h2>
          <p className="rounded-md bg-surface-muted px-3 py-2 text-sm">{fm(pb.fixedFirst)}</p>
          <p className="text-xs text-fg-muted">{fm(pb.dragHint)}</p>
          {sections.length === 0 ? (
            <p className="text-sm text-fg-muted">{fm(pb.noSections)}</p>
          ) : null}
          <ol className="flex flex-col gap-2" data-pack-sections="">
            {sections.map((section, index) => {
              const title = titleOf(section);
              return (
                <li
                  key={section.id ?? index}
                  data-section={section.key}
                  data-position={index + 1}
                  draggable
                  tabIndex={0}
                  aria-current={index === selected ? "true" : undefined}
                  onFocus={() => setSelected(index)}
                  onClick={() => setSelected(index)}
                  onKeyDown={onKey(index)}
                  onDragStart={() => setDragging(index)}
                  onDragOver={(event) => event.preventDefault()}
                  onDrop={(event) => {
                    event.preventDefault();
                    if (dragging !== null) move(dragging, index);
                    setDragging(null);
                  }}
                  className={
                    index === selected
                      ? "flex items-center gap-2 rounded-md border-2 border-border-accent bg-surface-warning-subtle px-3 py-2"
                      : "flex items-center gap-2 rounded-md border border-border px-3 py-2"
                  }
                >
                  <span aria-hidden="true" className="cursor-grab text-fg-muted">
                    {fm(pb.glyphDrag)}
                  </span>
                  <span className="flex-1 text-sm">
                    {fm(pb.sectionLine, { position: index + 1, title })}
                  </span>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={fm(pb.moveUp, { title })}
                    disabled={index === 0}
                    onClick={() => move(index, index - 1)}
                  >
                    {fm(pb.glyphUp)}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={fm(pb.moveDown, { title })}
                    disabled={index === sections.length - 1}
                    onClick={() => move(index, index + 1)}
                  >
                    {fm(pb.glyphDown)}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={fm(pb.remove, { title })}
                    onClick={() => {
                      setSections(sections.filter((_, i) => i !== index));
                      setSelected(Math.max(0, Math.min(selected, sections.length - 2)));
                    }}
                  >
                    {fm(pb.glyphRemove)}
                  </Button>
                </li>
              );
            })}
          </ol>
          <p aria-live="polite" className="sr-only">
            {announce}
          </p>
          {current && currentType ? (
            <fieldset
              className="flex flex-col gap-2 rounded-md border border-border p-3"
              data-section-options=""
            >
              <legend className="px-1 text-sm font-semibold">
                {fm(pb.selected, { position: selected + 1, label: titleOf(current) })}
              </legend>
              <label className="flex flex-col gap-1 text-sm">
                {fm(pb.sectionTitle)}
                <Input
                  value={current.title}
                  maxLength={200}
                  onChange={(e) =>
                    setSections(
                      sections.map((s, i) =>
                        i === selected ? { ...s, title: e.target.value } : s,
                      ),
                    )
                  }
                />
              </label>
              {currentType.options.map((spec) => {
                const label = OPTION_LABELS[spec.name]
                  ? fm(pb[OPTION_LABELS[spec.name]!])
                  : spec.name;
                const value = current.options[spec.name];
                if (spec.kind === "choice")
                  return (
                    <div key={spec.name} className="flex flex-col gap-1 text-sm">
                      <span id={`opt-${spec.name}`}>{label}</span>
                      <Select
                        aria-labelledby={`opt-${spec.name}`}
                        value={String(value ?? "")}
                        options={spec.choices.map((choice) => ({
                          value: choice,
                          label:
                            spec.name === "report"
                              ? (reportNames.get(choice) ?? choice)
                              : TYPE_LABELS[choice]
                                ? fm(pb[TYPE_LABELS[choice]!])
                                : choice,
                        }))}
                        onValueChange={(next) => setOption(selected, spec.name, next)}
                      />
                    </div>
                  );
                if (spec.kind === "longtext")
                  return (
                    <label key={spec.name} className="flex flex-col gap-1 text-sm">
                      {label}
                      <textarea
                        className="min-h-32 rounded-md border border-border-strong p-2"
                        value={String(value ?? "")}
                        onChange={(e) => setOption(selected, spec.name, e.target.value)}
                      />
                    </label>
                  );
                if (spec.kind === "bool")
                  return (
                    <Checkbox
                      key={spec.name}
                      label={label}
                      checked={Boolean(value)}
                      onCheckedChange={(checked) =>
                        setOption(selected, spec.name, checked === true)
                      }
                    />
                  );
                return (
                  <label key={spec.name} className="flex flex-col gap-1 text-sm">
                    {label}
                    <Input
                      type={spec.kind === "date" ? "date" : "text"}
                      value={String(value ?? "")}
                      onChange={(e) => setOption(selected, spec.name, e.target.value || null)}
                    />
                  </label>
                );
              })}
            </fieldset>
          ) : null}
          <fieldset className="flex flex-col gap-2 rounded-md border border-border p-3">
            <legend className="px-1 text-sm font-semibold">{fm(pb.packOptions)}</legend>
            <Checkbox
              label={fm(pb.cover)}
              checked={draft.options.cover}
              onCheckedChange={(checked) =>
                setDraft({ ...draft, options: { ...draft.options, cover: checked === true } })
              }
            />
            <Checkbox
              label={fm(pb.toc)}
              checked={draft.options.contents}
              onCheckedChange={(checked) =>
                setDraft({ ...draft, options: { ...draft.options, contents: checked === true } })
              }
            />
            <Checkbox
              label={fm(pb.branding)}
              checked={draft.options.branding === "practice"}
              onCheckedChange={(checked) =>
                setDraft({
                  ...draft,
                  options: { ...draft.options, branding: checked === true ? "practice" : "none" },
                })
              }
            />
            <label className="flex flex-col gap-1 text-sm">
              {fm(pb.coverTitle)}
              <Input
                value={draft.options.title}
                maxLength={200}
                onChange={(e) =>
                  setDraft({ ...draft, options: { ...draft.options, title: e.target.value } })
                }
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              {fm(pb.coverSubtitle)}
              <Input
                value={draft.options.subtitle}
                maxLength={200}
                onChange={(e) =>
                  setDraft({ ...draft, options: { ...draft.options, subtitle: e.target.value } })
                }
              />
            </label>
          </fieldset>
        </section>

        <section
          aria-labelledby="preview-title"
          className="flex flex-col gap-3 rounded-lg border border-border p-4"
        >
          <h2 id="preview-title" className="font-semibold">
            {fm(pb.preview)}
          </h2>
          <ol className="grid grid-cols-3 gap-2" data-thumbnails="">
            {thumbs.map((title, index) => (
              <li
                key={`${index}-${title}`}
                aria-label={fm(pb.thumb, { position: index + 1, title })}
                className="flex aspect-[17/22] flex-col gap-1 rounded-sm border border-border-strong bg-surface p-2"
              >
                <span aria-hidden="true" className="h-2 w-8 bg-surface-accent" />
                {[0, 1, 2, 3].map((line) => (
                  <span key={line} aria-hidden="true" className="h-px w-full bg-border" />
                ))}
                <span className="mt-auto truncate text-center text-xs font-semibold">{title}</span>
              </li>
            ))}
          </ol>
        </section>
      </div>

      <section aria-labelledby="runs-title" className="flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <h2 id="runs-title" className="text-lg font-semibold">
            {fm(pb.runs)}
          </h2>
          <Button variant="ghost" size="sm" onClick={() => void loadRuns()}>
            {fm(pb.refresh)}
          </Button>
        </div>
        {runs.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(pb.noRuns)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-runs="">
              <thead>
                <tr className="border-b border-border-strong text-xs text-fg-muted">
                  <th scope="col" className="py-2 text-start">
                    {fm(pb.colGenerated)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(pb.colPeriod)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(pb.colBook)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(pb.colSnapshot)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(pb.colStatus)}
                  </th>
                  <th scope="col" className="py-2 text-end">
                    {fm(pb.colPages)}
                  </th>
                  <th scope="col" className="py-2" />
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id} className="border-t border-border" data-run={run.state}>
                    <td className="py-2">
                      {run.created_at ? formatDate(run.created_at.slice(0, 10), { locale }) : ""}
                    </td>
                    <td className="py-2">
                      {fm(pb.period, {
                        from: formatDate(run.params.date_from, { locale }),
                        to: formatDate(run.params.date_to, { locale }),
                      })}
                    </td>
                    <td className="py-2">
                      {fm(run.params.book === "tax" ? pb.bookTax : pb.bookAccounting)}
                    </td>
                    <td className="py-2">
                      {run.snapshot_at
                        ? new Date(run.snapshot_at).toLocaleString(locale)
                        : fm(pb.none)}
                    </td>
                    <td className="py-2" data-status={run.status}>
                      {status(run)}
                    </td>
                    <td className="py-2 text-end">{run.pages ?? ""}</td>
                    <td className="py-2 text-end">
                      {run.status === "succeeded" ? (
                        <span className="inline-flex gap-2">
                          <a className="underline" href={packsApi.fileUrl(org, run.id)} download>
                            {fm(pb.download)}
                          </a>
                          {run.state === "draft" ? (
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => setPublishing(run)}
                            >
                              {fm(pb.publish)}
                            </Button>
                          ) : null}
                        </span>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <Dialog
        open={generating}
        onOpenChange={setGenerating}
        title={fm(pb.generateTitle, { name: pack.name })}
        closeLabel={fm(pb.close)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setGenerating(false)}>
              {fm(pb.cancel)}
            </Button>
            <Button onClick={() => void generate()}>{fm(pb.start)}</Button>
          </>
        }
      >
        <p className="text-sm">{fm(pb.generateBody)}</p>
        <div className="mt-3 grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 text-sm">
            {fm(pb.from)}
            <Input
              type="date"
              value={period.date_from}
              onChange={(e) => setPeriod({ ...period, date_from: e.target.value })}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            {fm(pb.to)}
            <Input
              type="date"
              value={period.date_to}
              onChange={(e) => setPeriod({ ...period, date_to: e.target.value })}
            />
          </label>
          <div className="col-span-2 flex flex-col gap-1 text-sm">
            <span id="generate-book">{fm(pb.book)}</span>
            <Select
              aria-labelledby="generate-book"
              value={period.book}
              options={[
                { value: "accounting", label: fm(pb.bookAccounting) },
                { value: "tax", label: fm(pb.bookTax) },
              ]}
              onValueChange={(book) => setPeriod({ ...period, book })}
            />
          </div>
        </div>
      </Dialog>

      <Dialog
        open={publishing !== null}
        onOpenChange={(open) => !open && setPublishing(null)}
        title={fm(pb.publishTitle)}
        closeLabel={fm(pb.close)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setPublishing(null)}>
              {fm(pb.cancel)}
            </Button>
            <Button onClick={() => publishing && void publish(publishing)}>{fm(pb.publish)}</Button>
          </>
        }
      >
        <p className="text-sm">{fm(pb.publishBody)}</p>
      </Dialog>
    </div>
  );
}
