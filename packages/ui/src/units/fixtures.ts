import type { CatalogueUnit, UnitCatalogueLabels } from "./UnitCatalogue";
import type { PickerUnit } from "./quantity";

/** The 14 default units (en-CA) with the aliases the units API sends (story and test data). */
export const sampleUnits: PickerUnit[] = [
  { id: "u-ea", code: "ea", name: "Each", dimension: "count", aliases: ["each", "pc", "pcs"] },
  { id: "u-box", code: "box", name: "Box", dimension: "count", aliases: ["boxes", "bx", "bxs"] },
  { id: "u-case", code: "case", name: "Case", dimension: "count", aliases: ["cases", "cs"] },
  { id: "u-dz", code: "dz", name: "Dozen", dimension: "count", aliases: ["doz", "dozen"] },
  { id: "u-pk", code: "pk", name: "Pack", dimension: "count", aliases: ["pack", "packs"] },
  { id: "u-pr", code: "pr", name: "Pair", dimension: "count", aliases: ["pair", "pairs"] },
  { id: "u-kg", code: "kg", name: "Kilogram", dimension: "mass", aliases: ["kgs", "kilo"] },
  { id: "u-g", code: "g", name: "Gram", dimension: "mass", aliases: ["gram", "grams"] },
  { id: "u-L", code: "L", name: "Litre", dimension: "volume", aliases: ["l", "litre", "litres"] },
  { id: "u-mL", code: "mL", name: "Millilitre", dimension: "volume", aliases: ["ml"] },
  { id: "u-m", code: "m", name: "Metre", dimension: "length", aliases: ["metre", "metres"] },
  { id: "u-cm", code: "cm", name: "Centimetre", dimension: "length", aliases: ["centimetre"] },
  { id: "u-h", code: "h", name: "Hour", dimension: "time", aliases: ["hour", "hours", "hr"] },
  { id: "u-min", code: "min", name: "Minute", dimension: "time", aliases: ["minute", "mins"] },
];

const USAGE: Record<string, [number, number]> = {
  ea: [212, 640],
  box: [18, 41],
  case: [6, 12],
  pk: [4, 0],
  kg: [9, 20],
  g: [2, 0],
  L: [3, 4],
};

const CONVERSIONS: Record<string, string[]> = {
  dz: ["1 dz = 12 ea"],
  ea: ["1 dz = 12 ea"],
  kg: ["1 kg = 1000 g"],
  g: ["1 kg = 1000 g"],
  L: ["1 L = 1000 mL"],
  mL: ["1 L = 1000 mL"],
  m: ["1 m = 100 cm"],
  cm: ["1 m = 100 cm"],
  h: ["1 h = 60 min"],
  min: ["1 h = 60 min"],
};

export const sampleCatalogue: CatalogueUnit[] = [
  ...sampleUnits.map((unit) => {
    const usage = USAGE[unit.code];
    return {
      ...unit,
      isSystem: true,
      inUse: usage ? { items: usage[0], lines: usage[1] } : { items: 0, lines: 0 },
      conversions: CONVERSIONS[unit.code] ?? [],
    };
  }),
  {
    id: "u-plt",
    code: "plt",
    name: "Pallet",
    dimension: "count",
    aliases: ["pallet", "pallets"],
    isSystem: false,
    inUse: { items: 1, lines: 0 },
    conversions: [],
  },
];

export const catalogueLabels: UnitCatalogueLabels = {
  dimensions: { count: "Count", mass: "Mass", volume: "Volume", length: "Length", time: "Time" },
  code: "Code",
  name: "Name",
  kind: "Kind",
  inUse: "In use",
  conversions: "Conversions",
  actions: "Actions",
  system: "System",
  custom: "Custom",
  items: (count) => (count === 1 ? "1 item" : `${count} items`),
  inUseDetail: (items, lines) => `Used by ${items} items and ${lines} document lines`,
  notInUse: "Not used",
  edit: "Edit",
  editUnit: (code) => `Edit ${code}`,
  delete: "Delete",
  deleteUnit: (code) => `Delete ${code}`,
};
