/**
 * Upload queue screen (Y-01-T24): what is waiting to send (captures, uploads, drafts, timesheet
 * entries — ADR-0024), with each item's status. A failed item shows the server's reason and is
 * sent again on tap (same idempotency key); an item not yet sent can be deleted after a
 * confirmation.
 */
import { useCallback, useMemo, useState } from "react";
import { ScrollView, View } from "react-native";

import { formatTime } from "@/format";
import { useLocale, useT } from "@/i18n";
import { useOnline } from "@/net";
import { deviceTimeZone } from "@/query";
import { getSendQueue, useQueue, type JobStatus, type QueueJob, type SendQueue } from "@/queue";
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  ListRow,
  StatusChip,
  Text,
  useTheme,
  type StatusTone,
} from "@/ui";

const TYPE_KEYS: Record<string, string> = {
  "capture-upload": "captureUpload",
  "expense-draft": "expenseDraft",
  "leave-draft": "leaveDraft",
  "timesheet-entry": "timesheetEntry",
  "invoice-draft": "invoiceDraft",
};

const STATUS_TONES: Record<JobStatus, StatusTone> = {
  pending: "neutral",
  sending: "info",
  failed: "danger",
  done: "success",
};

export interface QueueScreenProps {
  /** Default: the app-wide queue. */
  queue?: SendQueue;
  /** Default: the phone's time zone. */
  timeZone?: string;
}

export function QueueScreen({ queue = getSendQueue(), timeZone }: QueueScreenProps) {
  const theme = useTheme();
  const t = useT("mobileData.queue");
  const locale = useLocale();
  const online = useOnline();
  const tOnline = useT("mobileData.online");
  const { items, counts } = useQueue(queue);
  const [toDelete, setToDelete] = useState<QueueJob | null>(null);
  const zone = timeZone ?? deviceTimeZone();

  const typeLabel = useCallback(
    (job: QueueJob) => t(`type.${TYPE_KEYS[job.type] ?? "other"}`),
    [t],
  );
  const added = useCallback(
    (job: QueueJob) =>
      t("added", { time: formatTime(new Date(job.createdAt), locale, { timeZone: zone }) }),
    [t, locale, zone],
  );
  // Newest first on screen.
  const ordered = useMemo(() => [...items].reverse(), [items]);

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.default }}>
      <ScrollView
        contentInsetAdjustmentBehavior="automatic"
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["3"] }}
      >
        <Text tone="muted">{t("intro")}</Text>
        <Text variant="bodyStrong" accessibilityLiveRegion="polite" testID="queue-summary">
          {t("summary", { count: counts.waiting })}
        </Text>
        {counts.pending > 0 ? (
          <Button
            label={t("sendNow")}
            icon="refresh"
            variant="secondary"
            onPress={() => void queue.flush({ resetBackoff: true })}
            disabledReason={online ? undefined : tOnline("needsConnection")}
            testID="queue-send-now"
          />
        ) : null}
        {ordered.length === 0 ? (
          <EmptyState
            title={t("empty.title")}
            body={t("empty.body")}
            icon="success"
            testID="queue-empty"
          />
        ) : (
          ordered.map((job) => (
            <QueueItem
              key={job.id}
              job={job}
              title={typeLabel(job)}
              added={added(job)}
              onRetry={() => void queue.retry(job.id)}
              onDelete={() => setToDelete(job)}
            />
          ))
        )}
      </ScrollView>
      <ConfirmSheet
        visible={toDelete !== null}
        title={t("deleteConfirm.title")}
        rows={
          toDelete
            ? [
                { label: t("deleteConfirm.itemRow"), value: typeLabel(toDelete) },
                ...(toDelete.description
                  ? [{ label: t("deleteConfirm.detailsRow"), value: toDelete.description }]
                  : []),
                {
                  label: t("deleteConfirm.addedRow"),
                  value: formatTime(new Date(toDelete.createdAt), locale, { timeZone: zone }),
                },
              ]
            : []
        }
        message={t("deleteConfirm.message")}
        confirmLabel={t("deleteConfirm.confirm")}
        destructive
        onConfirm={() => {
          const job = toDelete;
          setToDelete(null);
          if (job) void queue.remove(job.id);
        }}
        onCancel={() => setToDelete(null)}
        testID="queue-delete-sheet"
      />
    </View>
  );
}

interface QueueItemProps {
  job: QueueJob;
  title: string;
  added: string;
  onRetry: () => void;
  onDelete: () => void;
}

function QueueItem({ job, title, added, onRetry, onDelete }: QueueItemProps) {
  const theme = useTheme();
  const t = useT("mobileData.queue");
  const status = t(`status.${job.status}`);
  const failed = job.status === "failed";
  const reason = failedReason(job, t);
  const canDelete = job.status === "pending" || failed;
  const subtitle = [job.description, added].filter(Boolean).join(" · ");
  return (
    <Card testID={`queue-item-${job.id}`} padded={false}>
      <ListRow
        title={title}
        subtitle={subtitle}
        detail={<StatusChip label={status} tone={STATUS_TONES[job.status]} />}
        accessibilityValueText={[status, reason].filter(Boolean).join(", ")}
        onPress={failed ? onRetry : undefined}
        accessibilityHint={failed ? t("retryHint") : undefined}
        showChevron={false}
        testID={`queue-row-${job.id}`}
      />
      {reason || canDelete ? (
        <View
          style={{
            gap: theme.space["2"],
            paddingHorizontal: theme.space["4"],
            paddingBottom: theme.space["3"],
          }}
        >
          {reason ? (
            <Text tone={failed ? "danger" : "muted"} testID={`queue-reason-${job.id}`}>
              {reason}
            </Text>
          ) : null}
          {failed && job.lastError?.reference ? (
            <Text variant="caption" tone="muted" selectable>
              {t("reference", { code: job.lastError.reference })}
            </Text>
          ) : null}
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
            {failed ? (
              <Button
                label={t("retry")}
                icon="refresh"
                variant="secondary"
                fullWidth={false}
                accessibilityHint={t("retryLabel", { item: title })}
                onPress={onRetry}
                testID={`queue-retry-${job.id}`}
              />
            ) : null}
            {canDelete ? (
              <Button
                label={t("delete")}
                variant="ghost"
                fullWidth={false}
                accessibilityHint={t("deleteLabel", { item: title })}
                onPress={onDelete}
                testID={`queue-delete-${job.id}`}
              />
            ) : null}
          </View>
        </View>
      ) : null}
    </Card>
  );
}

function failedReason(job: QueueJob, t: (key: string) => string): string | null {
  const error = job.lastError;
  if (job.status === "failed") {
    if (error?.message) return error.message;
    return error?.status && error.status >= 400 ? t("reason.generic") : t("reason.unreachable");
  }
  if (job.status === "pending" && error) return t("reason.willRetry");
  return null;
}
