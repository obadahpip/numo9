// Y-02-T29…T31: queue captured / imported files for the active organisation, with the 90-day
// duplicate guard in between:
//
//   const capture = useCaptureSubmit({ onSettled: () => router.back() });
//   await capture.submit([{ file, hash, pages: 1, source: "camera" }]);
//   …
//   {capture.sheet}
//
// A file that looks like one captured in the same organisation in the last 90 days opens a sheet
// ("This receipt looks familiar — captured Dec 2") with Upload anyway / Don't upload. Queued →
// snackbar naming the organisation; too large (> 25 MB) → snackbar with the limit.
import { useCallback, useState } from "react";

import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useActiveOrgId } from "@/state";
import { ConfirmSheet, useSnackbar } from "@/ui";

import type { DuplicateMatch } from "./history";
import {
  CaptureTooLargeError,
  checkDuplicate,
  queueCapture,
  type CaptureFileInput,
} from "./queueCapture";
import type { CaptureSource } from "./upload/captureUpload";

export interface PendingCapture {
  file: CaptureFileInput;
  hash: string | null;
  pages?: number;
  source: CaptureSource;
}

export type SubmitOutcome = "queued" | "duplicate" | "none";

export interface UseCaptureSubmitOptions {
  /** After the files were queued, or the person chose not to upload a duplicate. */
  onSettled?: (outcome: "queued" | "discarded") => void;
}

export function useCaptureSubmit({ onSettled }: UseCaptureSubmitOptions = {}) {
  const t = useT("mobileCapture.submit");
  const orgId = useActiveOrgId();
  const shell = useShell();
  const format = useFormat(shell.activeOrg?.time_zone ?? undefined);
  const snackbar = useSnackbar();
  const [busy, setBusy] = useState(false);
  const [held, setHeld] = useState<{ items: PendingCapture[]; match: DuplicateMatch } | null>(null);

  const queueAll = useCallback(
    async (items: PendingCapture[]) => {
      if (!orgId) return 0;
      setBusy(true);
      let queued = 0;
      try {
        for (const item of items) {
          try {
            await queueCapture({ orgId, ...item });
            queued += 1;
          } catch (error) {
            snackbar.show({
              message:
                error instanceof CaptureTooLargeError
                  ? t("tooLarge", { name: item.file.name })
                  : t("failed", { name: item.file.name }),
            });
          }
        }
      } finally {
        setBusy(false);
      }
      if (queued > 0) {
        snackbar.show({
          message: t("queued", { count: queued, org: shell.activeOrg?.name ?? "" }),
        });
      }
      return queued;
    },
    [orgId, snackbar, t, shell.activeOrg?.name],
  );

  const submit = useCallback(
    async (items: PendingCapture[]): Promise<SubmitOutcome> => {
      if (!orgId || items.length === 0) return "none";
      const match = items
        .map((item) => checkDuplicate(orgId, item.hash))
        .find((found): found is DuplicateMatch => found !== null);
      if (match) {
        setHeld({ items, match });
        return "duplicate";
      }
      const queued = await queueAll(items);
      onSettled?.("queued");
      return queued > 0 ? "queued" : "none";
    },
    [orgId, queueAll, onSettled],
  );

  const sheet = (
    <ConfirmSheet
      visible={held !== null}
      title={t("duplicate.title")}
      rows={
        held
          ? [
              {
                label: t("duplicate.capturedRow"),
                value: format.dateTime(new Date(held.match.record.capturedAt)),
              },
            ]
          : []
      }
      message={t("duplicate.message")}
      confirmLabel={t("duplicate.uploadAnyway")}
      loading={busy}
      onConfirm={() => {
        const items = held?.items ?? [];
        setHeld(null);
        void queueAll(items).then(() => onSettled?.("queued"));
      }}
      onCancel={() => {
        setHeld(null);
        snackbar.show({ message: t("duplicate.discarded") });
        onSettled?.("discarded");
      }}
      testID="capture-duplicate-sheet"
    />
  );

  return { submit, sheet, busy, orgId };
}
