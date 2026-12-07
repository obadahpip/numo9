# UAT scripts — Component H · Inventory and quantity management

Items and price lists, units of measure, locations and stock on hand, stock movements, costing,
batches / serials, reorder and stock reports, assemblies, and the v2.1 analytics deliverables
H-09 … H-13 (best-seller rankings, stock-movement analysis, EOQ reorder engine, margins and
price scenarios, management KPIs). User guides: `docs/user-guide/items-and-price-lists.md`,
`units-of-measure.md`, `locations-and-stock-on-hand.md`, `inventory-costing.md`,
`batches-and-serial-numbers.md`, `reorder-and-stock-takes.md`,
`assemblies-and-bills-of-materials.md`, `which-products-make-money.md`, `eoq.md`, `pricing.md`;
`docs/analytics/kpis.md`. H-09 … H-13 have no Plan §3 card: their rows quote the Phase 2 plan.
Data set and conventions: [UAT test scripts](index.md).

## H-01 · Items catalog

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-01-AC1 | SKU unique | 1. At `/o/<org>/inventory/items/new` create tracked item "Cedar deck board 2×6×8", SKU "CDB-268", barcode 0628123456781, category Lumber.<br>2. Create another item with SKU "cdb-268 " (case and a space). | Automated: `backend/tests/test_items_acceptance.py` | The second SKU is refused as already used (case and spaces ignored); SKU and barcode are separate from the item code; the inventory account was created on the first tracked item. | gap-18 |
| H-01-AC2 | service items never affect stock | 1. Create service item "Delivery" and invoice 3 × Delivery to Lakeshore Hardware Ltd.<br>2. Open `/o/<org>/inventory/stock` and `/o/<org>/inventory/movements`. | Automated: `backend/tests/test_items_acceptance.py` | The service has no stock on hand and no movement; the invoice posts revenue only. | gap-18 |
| H-01-AC3 | price list applies on a document for a contact assigned to it | 1. At `/o/<org>/inventory/price-lists` create "Contractors" with CDB-268 at 14.50 (default price 16.00) and assign it to Huron Builders Co-operative.<br>2. Invoice CDB-268 to Huron, then to Lakeshore. | Automated: `backend/tests/test_items_acceptance.py` | Huron's line is priced 14.50 (from the price list), Lakeshore's 16.00. | gap-18 |

## H-02 · Units of measure

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-02-AC1 | 2 boxes of 12 add 24 | 1. At `/o/<org>/inventory/units` define "box = 12 each" for item "Deck screws #8 (each)".<br>2. Receive a PO line of 2 box (`/o/<org>/purchases/orders/<id>/receive`).<br>3. Open the item's stock. | Automated: `backend/tests/test_inventory_units_acceptance.py` | On hand rises by 24 each; the PO line shows 2 box (24 each). | gap-18 |

## H-03 · Locations and stock on hand

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-03-AC1 | on-hand equals sum of movements | 1. At `/o/<org>/inventory/locations` add "Toronto store" under Main warehouse; transfer 5 CDB-268 there (`/o/<org>/inventory/transfers/new`); issue 2 by invoice; adjust −1 (`/o/<org>/inventory/adjustments/new`).<br>2. Open the stock card of CDB-268 per location and the movements list.<br>3. Try an issue larger than on hand with back-ordering off. | Automated: `backend/tests/test_inventory_asof.py` | Each location's on hand equals the sum of its movements on the stock card; the over-issue is refused (negative stock blocked) unless back-ordering is on. | gap-18 |

## H-04 · Stock movements

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-04-AC1 | GL inventory equals valuation report | 1. After the movements above, run `/o/<org>/reports/inventory-valuation` as at today.<br>2. Compare with 1200 Inventory on `/o/<org>/reports/trial-balance`. | Automated: `backend/tests/test_inventory_tieout.py` | The valuation total equals the GL balance of 1200 Inventory to the cent; every receipt, issue, adjustment and transfer has posted its journal. | gap-18 |

## H-05 · Costing

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-05-AC1 | fixtures with known answers | 1. Open the CI run of `tests/test_inventory_costing_fixtures.py` (10 average, 10 FIFO, 5 landed-cost, 5 back-dated fixtures).<br>2. On staging: receive 10 @ 5.00 and 10 @ 7.00 of a moving-average item, issue 5; then add a 20.00 freight landed cost to the second receipt. | Automated: `backend/tests/test_inventory_costing_fixtures.py` | Every fixture matches its known answer; on staging the issue is costed at 6.00 (moving average) and the 20.00 landed cost is added to the second receipt's cost, the item's average recalculated on the stock card and the journal posted to 1200 Inventory. | gap-18 |

## H-06 · Batch / serial and expiry

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-06-AC1 | a serial can exist in one location only | 1. Set tracking *Serial* on item "Cordless drill" (`/o/<org>/inventory/items/<id>/tracking`); receive serials DR-001 … DR-003 into Main warehouse.<br>2. Receive DR-001 again into Toronto store; transfer DR-002 to Toronto store.<br>3. Open `/o/<org>/inventory/trace` for DR-002. | Automated: `backend/tests/test_inventory_tracking_acceptance.py` | Receiving DR-001 a second time is refused (it already exists); DR-002 is only in Toronto store after the transfer; the trace shows its movements both ways (receipt → transfer). | gap-18 |

## H-07 · Reorder and stock reports

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-07-AC1 | alert when on-hand < reorder point | 1. At `/o/<org>/inventory/reorder` set CDB-268's reorder point to 20 at Main warehouse.<br>2. Issue stock until on hand is 19.<br>3. Open the reorder page and the notifications; run the stock-take at `/o/<org>/inventory/stock-takes`. | Automated: `backend/tests/test_inventory_reorder_acceptance.py` | The item is flagged below its reorder point with a suggested PO quantity, the low-stock alert is delivered; valuation, movement and aging reports tie to the stock. | gap-18 |

## H-08 · Simple assemblies (BOM)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-08-AC1 | build of 10 units consumes components per BOM and increases finished stock by 10 | 1. At `/o/<org>/inventory/items/<id>/bom` define "Planter box kit" = 4 × CDB-268 + 16 × deck screws.<br>2. Build 10 kits. | Automated: `backend/tests/test_inventory_assembly_acceptance.py` | CDB-268 −40, screws −160, kits +10; the build posts component issues and the finished-goods receipt at the components' cost. | gap-18 |

## H-09 · Best-selling SKU rankings

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-09-AC1 | rankings by quantity, net revenue (current invoice revision only, net of credit notes) and gross margin tie to the sales and COGS postings for the period; Pareto A/B/C by revenue share (phase plan H-09) | 1. Open `/o/<org>/inventory/analytics/best-sellers` for this month; rank by quantity, revenue and margin; compare to the previous period.<br>2. Revise one invoice (D-03b) and issue a credit note on another; refresh.<br>3. Compare the revenue total with the sales report for the month. | Automated: `backend/tests/test_inventory_analytics_property.py` | Rankings move with the revision (current revision only) and the credit note; revenue and COGS totals equal the postings; each item has its A/B/C class (80 / 15 / 5 by default); services show margin "n/a" without cost. | — |

## H-10 · Stock-movement analysis

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-10-AC1 | velocity, days of cover, sell-through, turnover and DIO per item × location reproduce on fixtures with known movements; Fast / Normal / Slow / Dead classification (phase plan H-10) | 1. Open the CI run of `tests/test_inventory_movement_fixtures.py`.<br>2. Open `/o/<org>/inventory/analytics/movement`, window 90 days, then 30 days with stock-out days excluded. | Automated: `backend/tests/test_inventory_movement_fixtures.py` | The fixtures match their spreadsheet values; on staging each item shows velocity, cover (on hand ÷ velocity), last sale and receipt dates, sell-through, turnover, DIO and its class, changing with the window. | — |

## H-11 · EOQ reorder engine

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-11-AC1 | EOQ output equals the client's worked example; formulas are versioned data and only an approved version is used; a suggestion becomes a PO only on a user action (phase plan H-11) | 1. Open `/o/<org>/settings/formulas`: the EOQ and safety-stock formulas, their versions and approval.<br>2. Open `/o/<org>/inventory/eoq` for an item with D 1,200, S 50.00, H 2.00.<br>3. Create a PO from the suggestion. | Client's EOQ worked example (Agreement 9.1(b)); Wilson default.<br>Automated: `backend/tests/test_inventory_eoq_client_example.py` | EOQ 244.95 → 245 with the formula version shown; the client's worked example matches; edge cases (D = 0, H = 0) explain why there is no suggestion; the PO is a draft created only by the click. | — |

## H-12 · COGS-to-profit and price optimisation

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-12-AC1 | contribution margin = revenue − variable costs per SKU / category / location; price scenarios project before applying; applying creates effective-dated price-list rows, never overwriting history (phase plan H-12) | 1. Open `/o/<org>/inventory/analytics/margins` grouped by category.<br>2. At `/o/<org>/inventory/pricing/scenarios` create a +5 % scenario on Lumber, project it, compare with a −5 % scenario.<br>3. Apply the first (permission `inventory.pricing.apply`). | Automated: `backend/tests/test_inventory_pricing_fixtures.py` | Margins show revenue, COGS, variable costs, CM and CM %; projections are labelled estimates; guard rails flag lines below landed cost or the minimum margin; applying writes new price-list rows effective tomorrow, the old price ending today. | — |

## H-13 · Management-accounting KPIs and dashboard

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| H-13-AC1 | each KPI matches the client's source formula on a fixture; divide-by-zero returns "n/a" with the reason (phase plan H-13) | 1. Open the CI run of `tests/test_kpis_client_fixtures.py` (fixtures `tests/fixtures/analytics/client_kpis.yaml`).<br>2. Open `/o/<org>/reports/kpis` for this month and the previous; open `/o/<org>/reports/kpis/cost-accounts`. | Automated: `backend/tests/test_kpis_client_fixtures.py` | Each KPI (gross margin %, contribution margin %, turnover, DIO, GMROI, sell-through, stock-out rate, break-even units…) matches the client's fixture; a KPI without data shows "n/a" with the reason; the fixed costs come from the configured account groups. | — |
