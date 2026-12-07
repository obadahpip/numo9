# Items and price lists

The items catalogue holds what you sell and buy. Pick an item on an invoice, quote, bill or
purchase order line and Numo9 fills the description, the account, the tax code and the price.

## Three kinds of item

- **Tracked stock** — Numo9 counts it and posts the cost of goods sold when you sell it. Needs
  the Inventory product.
- **Untracked goods** — things you buy or sell without counting them, such as supplies.
- **Service** — work or time you bill. A service never affects stock.

A tracked item with stock movements keeps its type: archive it and add a new item instead.

## Adding an item

**Inventory → Items → Add item** (or press **N** on the list). Start with the basics — name,
code, type, sale price and sales tax code; the other sections (identifiers, purchasing, accounts,
description) are optional.

- **Code, SKU and barcode** are three separate fields, each unique in the organisation (case
  doesn't matter). Type or **scan** a barcode with the camera; Numo9 warns if another item
  already has it.
- **Your first tracked item** doesn't need any chart-of-accounts setup: the editor shows the
  Inventory and Cost of goods sold accounts the item will use. When they don't exist yet
  (*1500 Inventory*, *5000 Cost of goods sold*, with their GIFI codes), saving creates them.
- **Accounts and tax codes** only offer what fits: revenue accounts for sales, expense and asset
  accounts for purchases, tax codes of the right side in force today.

## Finding items

The list searches names, codes, SKUs and barcodes (a scanned barcode finds its item first),
filters by category (with its sub-categories), type and status, and keeps your **saved views**.
Keys: **/** searches, **J** / **K** move, **Enter** opens, **X** selects. Items also appear in
the global search.

## Price lists

**Inventory → Price lists** holds lists such as *Retail* or *Wholesale*, each in one currency.
A list's prices can start and end on given dates and can have **quantity breaks** (a price from
10 units). Assign a customer to a list: their invoices then take its prices.

The price on a line comes from, in this order:

1. the customer's own price for the item;
2. the customer's price list;
3. the default price list;
4. the item's base sale price.

The line says where its price came from (for example *Price: Wholesale price list*).

**Change every price by a percentage**: enter *5* (or *-10*), choose **Preview** to see each old
and new price (rounded to the cent), then **Apply**. Nothing changes before Apply, and the change
is one entry in the audit log.

## Importing, exporting and bulk changes

- **Import or export** (from the items list): export the catalogue as CSV or Excel, edit it, and
  import it back. Rows match items by **code**, then **SKU** — never by name. A blank cell leaves
  a field as it is; `__CLEAR__` empties it. **Review the file** shows what will be created,
  changed or refused before anything is saved.
- **Bulk edit**: select items on the list and set their category, sales tax code or sales
  account, or archive them. The result lists every item that couldn't be changed, and why.

Every change to an item, a price or a supplier link is in the audit log with its old and new
values (**Settings → Audit log**).

Items can be bought, stocked and sold in different units (a box of 12, a case of 2 boxes): see
[Units of measure](units-of-measure.md).
