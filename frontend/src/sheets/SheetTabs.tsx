"use client";

/**
 * Tabs under the grid (L-01-T12, wireframe l01-140): switch, add (+), rename (double-click or the
 * menu; formulas naming the tab follow, server-side), move left / right, delete (the dialog lists
 * the formulas on other tabs that will show #REF!; the last tab can't be deleted).
 */
import { Button, Dialog, Input } from "@numo9/ui";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import type { TabSummary } from "./api";
import { sm } from "./messages";

/** Button symbols (the buttons carry translated accessible names). */
const SYMBOL = { more: "⋯", add: "+" } as const;

export interface SheetTabsProps {
  tabs: TabSummary[];
  active: string;
  readOnly: boolean;
  onSelect: (id: string) => void;
  onAdd: () => void;
  /** Resolves to an error message, or null when renamed. */
  onRename: (id: string, name: string) => Promise<string | null>;
  onMove: (id: string, by: -1 | 1) => void;
  onDelete: (id: string) => void;
  /** Formulas on other tabs that name this tab (`Tab!A1`). */
  references: (id: string) => string[];
}

export function SheetTabs({
  tabs,
  active,
  readOnly,
  onSelect,
  onAdd,
  onRename,
  onMove,
  onDelete,
  references,
}: SheetTabsProps) {
  const fm = useFormatMessage();
  const [renaming, setRenaming] = useState<{ id: string; name: string; error?: string } | null>(
    null,
  );
  const [menu, setMenu] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const index = tabs.findIndex((t) => t.id === active);
  const doomed = tabs.find((t) => t.id === deleting);
  const broken = deleting ? references(deleting) : [];

  const saveName = async () => {
    if (!renaming) return;
    const error = await onRename(renaming.id, renaming.name);
    setRenaming(error ? { ...renaming, error } : null);
  };

  return (
    <div className="flex flex-wrap items-center gap-1">
      <div role="tablist" aria-label={fm(sm.tabs)} className="flex flex-wrap gap-1">
        {tabs.map((tab) =>
          renaming?.id === tab.id ? (
            <span key={tab.id} className="flex flex-col">
              <Input
                aria-label={fm(sm.tabName)}
                autoFocus
                value={renaming.name}
                className="h-9 w-44"
                onChange={(event) => setRenaming({ ...renaming, name: event.target.value })}
                onKeyDown={(event) => {
                  if (event.key === "Enter") void saveName();
                  if (event.key === "Escape") setRenaming(null);
                }}
                onBlur={() => void saveName()}
              />
              {renaming.error ? (
                <span role="alert" className="text-xs text-fg-danger">
                  {renaming.error}
                </span>
              ) : null}
            </span>
          ) : (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={tab.id === active}
              data-tab={tab.name}
              className={`min-h-9 rounded-sm border px-4 text-sm ${
                tab.id === active
                  ? "border-border-strong bg-surface font-bold shadow-[inset_0_-3px_0_var(--color-brand-yellow)]"
                  : "border-border bg-surface-subtle"
              }`}
              onClick={() => onSelect(tab.id)}
              onDoubleClick={() => {
                if (!readOnly) setRenaming({ id: tab.id, name: tab.name });
              }}
            >
              {tab.name}
            </button>
          ),
        )}
      </div>
      {!readOnly && tabs[index] ? (
        <div className="relative">
          <Button
            variant="secondary"
            aria-haspopup="menu"
            aria-expanded={menu === active}
            aria-label={fm(sm.tabActions, { name: tabs[index].name })}
            onClick={() => setMenu(menu === active ? null : active)}
          >
            {SYMBOL.more}
          </Button>
          {menu === active ? (
            <ul
              role="menu"
              aria-label={fm(sm.tabActions, { name: tabs[index].name })}
              className="absolute bottom-full left-0 z-40 mb-1 w-48 rounded-sm border border-border-strong bg-surface py-1 shadow-lg"
            >
              {[
                {
                  label: fm(sm.renameTab),
                  run: () => setRenaming({ id: active, name: tabs[index]!.name }),
                },
                { label: fm(sm.moveLeft), run: () => onMove(active, -1), disabled: index === 0 },
                {
                  label: fm(sm.moveRight),
                  run: () => onMove(active, 1),
                  disabled: index === tabs.length - 1,
                },
                { label: fm(sm.deleteTab), run: () => setDeleting(active) },
              ].map((item) => (
                <li key={item.label} role="none">
                  <button
                    type="button"
                    role="menuitem"
                    disabled={item.disabled}
                    className="w-full px-3 py-1.5 text-start text-sm hover:bg-surface-subtle disabled:text-fg-disabled"
                    onClick={() => {
                      setMenu(null);
                      item.run();
                    }}
                  >
                    {item.label}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
      {!readOnly ? (
        <Button variant="secondary" aria-label={fm(sm.addTab)} onClick={onAdd}>
          {SYMBOL.add}
        </Button>
      ) : null}
      <Dialog
        open={Boolean(doomed)}
        onOpenChange={(open) => {
          if (!open) setDeleting(null);
        }}
        title={fm(sm.deleteTitle, { name: doomed?.name ?? "" })}
        closeLabel={fm(sm.close)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleting(null)}>
              {fm(sm.cancel)}
            </Button>
            <Button
              disabled={tabs.length <= 1}
              onClick={() => {
                if (deleting) onDelete(deleting);
                setDeleting(null);
              }}
            >
              {fm(sm.deleteConfirm)}
            </Button>
          </>
        }
      >
        {tabs.length <= 1 ? (
          <p>{fm(sm.lastTab)}</p>
        ) : (
          <>
            <p>{fm(sm.deleteReferences, { count: broken.length })}</p>
            {broken.length ? (
              <ul className="mt-2 list-disc ps-6 font-mono text-sm">
                {broken.slice(0, 20).map((ref) => (
                  <li key={ref}>{ref}</li>
                ))}
              </ul>
            ) : null}
          </>
        )}
      </Dialog>
    </div>
  );
}
