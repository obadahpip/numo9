"use client";

import { Button } from "@numo9/ui";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import type { EngagementDetail as Detail } from "./api";
import { CancelDialog } from "./CancelDialog";
import { EngagementDetail } from "./EngagementDetail";
import { m } from "./messages";

/** The engagement page's client part (O-02-T14) with the cancel flow (O-02-T15). */
export function EngagementPage({ engagementId }: { engagementId: string }) {
  const t = useFormatMessage();
  const [cancelling, setCancelling] = useState<{
    engagement: Detail;
    reload: () => Promise<void>;
  } | null>(null);
  return (
    <>
      <EngagementDetail
        engagementId={engagementId}
        extraActions={(engagement, reload) =>
          engagement.next.includes("cancelled") ? (
            <Button variant="secondary" onClick={() => setCancelling({ engagement, reload })}>
              {t(m.cancelButton)}
            </Button>
          ) : null
        }
      />
      {cancelling ? (
        <CancelDialog
          engagement={cancelling.engagement}
          onClose={() => setCancelling(null)}
          onCancelled={() => {
            const reload = cancelling.reload;
            setCancelling(null);
            void reload();
          }}
        />
      ) : null}
    </>
  );
}
