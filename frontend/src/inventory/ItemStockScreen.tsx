"use client";

/** The item's Stock tab (H-03-T12), `/o/:org/inventory/items/:id/stock`: heading, the
 * Details | Stock tabs, the reorder card (H-07-T12) and the stock card (H-03-T11), opened at
 * `?location=` from the pivot. */
import { useEffect, useState } from "react";

import { useFeatureAllowed } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";
import { itemsApi, type Item } from "@/items/api";
import { iem } from "@/items/editorMessages";

import { ReorderCard } from "./ReorderCard";
import { ItemTabs, StockCard } from "./StockCard";

export function ItemStockScreen({
  org,
  id,
  location = "",
}: Readonly<{ org: string; id: string; location?: string }>) {
  const fm = useFormatMessage();
  const analytics = useFeatureAllowed("inventory.analytics.read"); // H-09-T10
  const [item, setItem] = useState<Item | null>(null);
  useEffect(() => {
    void itemsApi.get(org, id).then((r) => {
      if (r.status === 200) setItem(r.body);
    });
  }, [org, id]);
  return (
    <div className="flex max-w-6xl flex-col gap-4" data-item-stock="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">
        {item ? fm(iem.title, { code: item.code, name: item.name }) : null}
      </h1>
      <ItemTabs
        org={org}
        item={id}
        current="stock"
        tracking={(item?.tracking_mode ?? "none") !== "none"}
        analytics={analytics}
      />
      {/* H-07-T12: reorder points per location, with the low-stock chips. */}
      <ReorderCard org={org} item={id} />
      <StockCard org={org} item={id} initialLocation={location} />
    </div>
  );
}
