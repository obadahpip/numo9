# EOQ: how much to order and when

*For owners, purchasing staff and the accountants who set up the formulas (H-11). Beyond Xero —
EXTRA X4.*

Numo9 can suggest **how much** to reorder — the economic order quantity (EOQ) — and **when** — the
reorder point, with a safety stock for demand swings during the supplier's lead time. The
equations come from the **Formula Registry**: Numo9 ships the textbook defaults, and your
accountant can replace them with the client's own formula, versioned and approved by a second
person.

## 1. Turn EOQ on for an item

On the item's *Stock* tab, in the reorder card, tick **Use EOQ** on the location's reorder rule
([Reorder points, suggestions and stock takes](reorder-and-stock-takes.md)). The rule's reorder
point still decides *when* the item shows in the suggestions; the EOQ decides *how much*.

## 2. Enter the parameters — Inventory › EOQ parameters

One row per tracked item for **all locations**, plus a row per location when one differs:

| Column | Meaning | Empty means |
|---|---|---|
| **Annual demand (D)** | Units sold a year. "Derived" when it came from the sales history. | Worked out from the sales history when the suggestion is made |
| **σ daily demand** | How much daily sales vary (standard deviation, units/day) — feeds the safety stock. | From the sales history |
| **Ordering cost (S)** | What placing one order costs (CAD). | The organisation default |
| **H as / Holding cost (H)** | The yearly cost of keeping one unit: an amount, or a % of the unit cost. **Must be above 0.** | The default % (25 %) of the current unit cost |
| **Service level %** | How often stock should cover demand during the lead time (50–99.99). | The default (95 %) |
| **Safety stock** | Type a safety stock to use instead of the formula. | The safety-stock formula |
| **Lead time (days)** | Days from order to delivery. The placeholder shows the preferred supplier's. | The preferred supplier's, else the organisation default (14 days) — flagged |

- Edit cells freely; **Save changes** saves every changed row at once — or none, with each problem
  shown under its cell.
- Select items and press **Derive from history**: annual demand = the average daily sales of the
  last 365 days (net of returns) × 365, and σ their standard deviation — from the same figures as
  *Stock movement analysis*. A new item with less history is flagged.
- The defaults (lead time, service level, ordering cost, holding %, the history window,
  auto-draft and the weekly digest) are the organisation's **EOQ settings**.

## 3. Read the suggestions — Inventory › Reorder

For a "Use EOQ" rule the suggestions screen shows:

- the **banner** "Using EOQ formula v2 — Profitex, approved 2026-11-12" (or "Numo9 default —
  replace with client formula") with a link to the Formula Registry;
- **EOQ 244.95** under the reorder quantity, rounded up to whole units and to the supplier's
  minimum order / pack (D 1200, S 50, H 2 → 244.95 → 245; packs of 12 → 252);
- **SS** (safety stock) and **ROP (EOQ)** — demand during the lead time plus safety stock, shown
  beside the rule's own reorder point for you to adopt;
- the **ⓘ explainer**: each formula with its version, the inputs with their units and values,
  the result, the rounding and the notes (lead time from the default, demand from history…).

When the EOQ can't be worked out the row says **EOQ withheld — reorder qty used** and the
explainer tells you why: no demand (D = 0), no holding cost (0, or no cost to take a % of), no
ordering cost, no approved formula, or the formula gave no usable number (it is then logged).

**Create PO** on a row creates one draft purchase order and opens it; **Create PO for
<supplier>** does it for the supplier's whole group; the selection and **Create draft POs**
work as before. Every draft PO's history records the formula versions its quantities came from.
Suggestions never create purchase orders by themselves, unless **auto-draft** is on in the EOQ
settings — and then only drafts, never submitted.

Every Monday the people who keep the books get a **reorder digest** (in Numo9 and by email, as
their notification preferences say) with how many items still need ordering.

## 4. The formulas — Settings › Formula Registry

| Key | Numo9 default | Meaning |
|---|---|---|
| `inventory.eoq` | `sqrt(2*D*S/H)` | Wilson economic order quantity |
| `inventory.safety_stock` | `z*sigma_d*sqrt(L)` | z = `norm_ppf(service level)` |
| `inventory.reorder_point` | `d*L + SS` | d = D ÷ 365 |

A formula is one expression with numbers, its declared inputs, `+ - * / **` and the functions
`sqrt ln exp min max abs round ceil floor norm_ppf` — nothing else is accepted
([ADR-0014](../adr/0014-formula-registry.md)). Each input has a label, a unit, an optional range
and a sample value. Only an **approved** version is used; the version for a date is your
organisation's, else your accounting practice's, else Numo9's.

### How to replace a formula with the client's

1. Open the formula (e.g. `inventory.eoq`) and press **New version**. Type the client's
   expression, declare its inputs (name, label, unit, minimum, sample), the result unit, the
   **effective from** date and the source (e.g. "Client EOQ memo, 12 Nov 2026").
2. Press **Verify**: the formula is parsed, every variable must be a declared input, and it is
   run on the samples. Fix what it reports, then **Save draft**.
3. Try it in the **Test console** with the client's worked example; the result must match.
4. **Another person approves it** — the author can't. From the effective date every suggestion
   uses it; an approved version is never changed (write a new version instead), and older figures
   keep the version they used. **Version history** compares any two versions.

For the client's own worked example (Agreement 9.1(b)) the project keeps an acceptance test and a
loading command for the whole platform or a practice — see
[the EOQ client-formula checklist](../specs/eoq-client-formula.md).
