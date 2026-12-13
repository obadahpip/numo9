"use client";

import { AppDetailScreen } from "./AppDetailScreen";

/** The app detail with the pieces of the later tasks plugged in (uninstall T21, activity T22). */
export function AppDetailPage({ org, appKey }: Readonly<{ org: string; appKey: string }>) {
  return <AppDetailScreen org={org} appKey={appKey} />;
}
