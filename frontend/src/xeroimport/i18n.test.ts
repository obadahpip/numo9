import enCA from "../../messages/en-CA.json";
import frCA from "../../messages/fr-CA.json";
import { am } from "./auditMessages";
import { em } from "./exceptionsMessages";
import { fnm } from "./finaliseMessages";
import { xm } from "./messages";
import { tm } from "./tieoutMessages";
import { um } from "./undoMessages";
import { mm } from "../migrations/messages";

/**
 * T-01-T54 — i18n of the Move to Numo9 wizard, its reports and the migrations board: every
 * message descriptor has its key in en-CA (the source text, ICU placeholders intact) and in fr-CA
 * (filled — no empty value, the same placeholders).
 */
type Tree = { [key: string]: string | Tree };

function flat(tree: Tree, prefix = ""): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((all, [key, value]) => {
    const id = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" ? { ...all, [id]: value } : { ...all, ...flat(value, id) };
  }, {});
}

const en = flat(enCA as Tree);
const fr = flat(frCA as Tree);
const descriptors = [xm, tm, em, um, fnm, am, mm].flatMap((group) => Object.values(group));

function placeholders(text: string): string[] {
  return [...new Set([...text.matchAll(/\{([a-z_]\w*)\s*[,}]/g)].map((m) => m[1] ?? ""))].sort();
}

it("every wizard, report and board message is in en-CA and filled in fr-CA", () => {
  expect(descriptors.length).toBeGreaterThan(250);
  for (const d of descriptors) {
    expect(en[d.id], d.id).toBe(d.defaultMessage);
    expect(fr[d.id], d.id).toBeTruthy();
    expect(placeholders(fr[d.id] ?? ""), d.id).toEqual(placeholders(d.defaultMessage));
  }
});
