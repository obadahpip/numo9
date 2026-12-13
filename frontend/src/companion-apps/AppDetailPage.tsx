"use client";

import { ActivityPanel } from "./ActivityPanel";
import { AppDetailScreen } from "./AppDetailScreen";
import { UninstallButton } from "./UninstallDialog";

/** The app detail with the pieces of the later tasks plugged in (uninstall T21, activity T22). */
export function AppDetailPage({ org, appKey }: Readonly<{ org: string; appKey: string }>) {
  return (
    <AppDetailScreen
      org={org}
      appKey={appKey}
      uninstall={(app, onDone) => <UninstallButton org={org} app={app} onDone={onDone} />}
      activity={(app) =>
        app.current ? (
          <ActivityPanel key={app.current.id} org={org} installation={app.current.id} />
        ) : null
      }
    />
  );
}
