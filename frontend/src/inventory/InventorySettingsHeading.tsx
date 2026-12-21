"use client";

import { useFormatMessage } from "@/i18n";

import { cm } from "./costingMessages";

/** Heading of the inventory settings page (H-05-T13). */
export function InventorySettingsHeading() {
  const fm = useFormatMessage();
  return <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(cm.settingsTitle)}</h1>;
}
