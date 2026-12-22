"use client";

import { Badge } from "../primitives/Badge";
import { Button } from "../primitives/Button";
import { UNIT_DIMENSIONS, type PickerUnit, type UnitDimension } from "./quantity";

/** A row of the unit catalogue (H-02-T11). */
export interface CatalogueUnit extends PickerUnit {
  isSystem: boolean;
  /** Items and document lines using the unit; null while unknown. */
  inUse: { items: number; lines: number } | null;
  /** Global conversions the unit takes part in ("1 kg = 1000 g"). */
  conversions: readonly string[];
}

export interface UnitCatalogueLabels {
  dimensions: Record<UnitDimension, string>;
  code: string;
  name: string;
  kind: string;
  inUse: string;
  conversions: string;
  actions: string;
  system: string;
  custom: string;
  /** (items) → "18 items". */
  items: (count: number) => string;
  /** The in-use badge's accessible text: (items, lines) → "Used by 18 items and 41 lines". */
  inUseDetail: (items: number, lines: number) => string;
  notInUse: string;
  edit: string;
  /** (code) → "Edit box". */
  editUnit: (code: string) => string;
  delete: string;
  /** (code) → "Delete box". */
  deleteUnit: (code: string) => string;
}

export interface UnitCatalogueProps {
  units: readonly CatalogueUnit[];
  labels: UnitCatalogueLabels;
  onEdit?: (unit: CatalogueUnit) => void;
  onDelete?: (unit: CatalogueUnit) => void;
  readOnly?: boolean;
}

/**
 * Unit catalogue (H-02-T11): one table per dimension (count, mass, volume, length, time) —
 * code, name, system or custom, the in-use badge (how many items; lines in its accessible text)
 * and the global conversions. An in-use unit can be edited; its delete is offered and the server
 * explains the refusal (H-02-T09). Codes are shown as they are (never translated).
 */
export function UnitCatalogue({
  units,
  labels,
  onEdit,
  onDelete,
  readOnly = false,
}: UnitCatalogueProps) {
  const groups = UNIT_DIMENSIONS.map((dimension) => ({
    dimension,
    units: units.filter((u) => u.dimension === dimension),
  })).filter((g) => g.units.length > 0);
  return (
    <div className="flex flex-col gap-6" data-unit-catalogue="">
      {groups.map((group) => (
        <section key={group.dimension} aria-labelledby={`units-${group.dimension}`}>
          <h2 id={`units-${group.dimension}`} className="mb-2 text-base font-semibold text-fg">
            {labels.dimensions[group.dimension]}
          </h2>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-dimension={group.dimension}>
              <thead>
                <tr className="border-b border-border text-fg-muted">
                  <th scope="col" className="py-2 text-start">
                    {labels.code}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {labels.name}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {labels.kind}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {labels.inUse}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {labels.conversions}
                  </th>
                  <th scope="col" className="py-2 text-end">
                    <span className="sr-only">{labels.actions}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {group.units.map((unit) => {
                  const used = unit.inUse && (unit.inUse.items > 0 || unit.inUse.lines > 0);
                  return (
                    <tr key={unit.id} className="border-b border-border" data-unit={unit.code}>
                      <td className="py-2 font-mono" translate="no">
                        {unit.code}
                      </td>
                      <td className="py-2">{unit.name}</td>
                      <td className="py-2">
                        <Badge tone={unit.isSystem ? "neutral" : "info"}>
                          {unit.isSystem ? labels.system : labels.custom}
                        </Badge>
                      </td>
                      <td className="py-2">
                        {used && unit.inUse ? (
                          <Badge
                            tone="accent"
                            data-in-use=""
                            title={labels.inUseDetail(unit.inUse.items, unit.inUse.lines)}
                            aria-label={labels.inUseDetail(unit.inUse.items, unit.inUse.lines)}
                          >
                            {labels.items(unit.inUse.items)}
                          </Badge>
                        ) : (
                          <span className="text-fg-muted">{labels.notInUse}</span>
                        )}
                      </td>
                      <td className="py-2 tabular-nums">{unit.conversions.join(" · ")}</td>
                      <td className="py-2 text-end whitespace-nowrap">
                        {!readOnly && onEdit ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            aria-label={labels.editUnit(unit.code)}
                            onClick={() => onEdit(unit)}
                          >
                            {labels.edit}
                          </Button>
                        ) : null}
                        {!readOnly && onDelete ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            aria-label={labels.deleteUnit(unit.code)}
                            onClick={() => onDelete(unit)}
                          >
                            {labels.delete}
                          </Button>
                        ) : null}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  );
}
