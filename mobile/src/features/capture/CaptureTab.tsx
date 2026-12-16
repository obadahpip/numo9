// Y-02-T28: the Capture tab (centre, raised — one tap from every owner tab): Photo, Import PDF or
// image, Spend money, Receive money; under them the receipts of this organisation on their way
// (waiting / uploading with progress / uploaded — reading / couldn't upload + Retry).
import { useRouter } from "expo-router";
import { useMemo, useState } from "react";
import { ScrollView, View } from "react-native";

import { useT } from "@/i18n";
import { retryJob, useQueue, type QueueJob } from "@/queue";
import { useActiveOrgId } from "@/state";
import {
  Button,
  Card,
  Icon,
  ListRow,
  Sheet,
  StatusChip,
  Text,
  useSnackbar,
  useTheme,
  type IconName,
  type StatusTone,
} from "@/ui";

import { prepareImports } from "./importFiles";
import { captureServices } from "./services";
import type { CaptureUploadPayload, CaptureUploadResult } from "./upload/captureUpload";
import { useUploadProgress } from "./upload/progress";
import { useCaptureSubmit } from "./useCaptureSubmit";

/** Uploads listed on the hub (the queue screen lists them all). */
const RECENT_UPLOADS = 5;

interface HubAction {
  key: "photo" | "import" | "spend" | "receive";
  icon: IconName;
  onPress: () => void;
}

export function CaptureTab() {
  const theme = useTheme();
  const t = useT("mobileCapture.hub");
  const router = useRouter();
  const snackbar = useSnackbar();
  const orgId = useActiveOrgId();
  const capture = useCaptureSubmit();
  const [importing, setImporting] = useState(false);
  const [busy, setBusy] = useState(false);
  // Kept on screen (a snackbar would be replaced by "queued" at once).
  const [refusedNotice, setRefusedNotice] = useState<string | null>(null);
  const { items } = useQueue();

  const uploads = useMemo(
    () =>
      items
        .filter((job) => job.type === "capture-upload" && job.orgId === orgId)
        .slice()
        .reverse()
        .slice(0, RECENT_UPLOADS),
    [items, orgId],
  );

  const importFrom = async (from: "files" | "photos") => {
    setImporting(false);
    setRefusedNotice(null);
    setBusy(true);
    try {
      const services = captureServices();
      const picked =
        from === "files" ? await services.pickDocuments() : await services.pickImages();
      if (!picked || picked.length === 0) return;
      const { ready, refused } = await prepareImports(picked, "import");
      if (refused.length > 0) {
        setRefusedNotice(t("import.refused", { count: refused.length, name: refused[0] }));
      }
      await capture.submit(ready);
    } catch {
      snackbar.show({ message: t("import.failed") });
    } finally {
      setBusy(false);
    }
  };

  const actions: HubAction[] = [
    { key: "photo", icon: "camera", onPress: () => router.push("/capture-camera") },
    { key: "import", icon: "document", onPress: () => setImporting(true) },
    { key: "spend", icon: "wallet", onPress: () => router.push("/spend-money") },
    { key: "receive", icon: "swap", onPress: () => router.push("/receive-money") },
  ];

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }} testID="capture-hub">
      <ScrollView
        contentInsetAdjustmentBehavior="automatic"
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["3"] }}
      >
        <Text variant="title" accessibilityRole="header">
          {t("title")}
        </Text>
        <Text tone="muted">{t("intro")}</Text>
        {actions.map((action) => (
          <Card
            key={action.key}
            onPress={action.onPress}
            accessibilityLabel={t(`actions.${action.key}.title`)}
            accessibilityHint={t(`actions.${action.key}.hint`)}
            tone={action.key === "photo" ? "accent" : "default"}
            testID={`capture-action-${action.key}`}
          >
            <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["3"] }}>
              <Icon name={action.icon} size={28} color={theme.colors.text.default} />
              <View style={{ flex: 1, gap: theme.space["1"] }}>
                <Text variant="bodyStrong">{t(`actions.${action.key}.title`)}</Text>
                <Text tone={action.key === "photo" ? "default" : "muted"}>
                  {t(`actions.${action.key}.hint`)}
                </Text>
              </View>
              <Icon name="chevronRight" size={20} color={theme.colors.text.muted} />
            </View>
          </Card>
        ))}
        {refusedNotice ? (
          <Text tone="warning" accessibilityRole="alert" testID="capture-import-refused">
            {refusedNotice}
          </Text>
        ) : null}
        {busy ? (
          <Text tone="muted" accessibilityLiveRegion="polite" testID="capture-import-busy">
            {t("import.preparing")}
          </Text>
        ) : null}

        <View
          style={{
            flexDirection: "row",
            alignItems: "center",
            justifyContent: "space-between",
            marginTop: theme.space["2"],
          }}
        >
          <Text variant="heading" accessibilityRole="header">
            {t("uploads.title")}
          </Text>
          <Button
            label={t("uploads.all")}
            variant="ghost"
            fullWidth={false}
            onPress={() => router.push("/queue")}
            testID="capture-uploads-all"
          />
        </View>
        {uploads.length === 0 ? (
          <Text tone="muted" testID="capture-uploads-empty">
            {t("uploads.empty")}
          </Text>
        ) : (
          uploads.map((job) => <UploadRow key={job.id} job={job as QueueJob<"capture-upload">} />)
        )}
      </ScrollView>

      <Sheet
        visible={importing}
        onClose={() => setImporting(false)}
        title={t("import.title")}
        testID="capture-import-sheet"
      >
        <View style={{ gap: theme.space["2"] }}>
          <Text tone="muted">{t("import.body")}</Text>
          <Button
            label={t("import.files")}
            icon="document"
            onPress={() => void importFrom("files")}
            testID="capture-import-files"
          />
          <Button
            label={t("import.photos")}
            icon="camera"
            variant="secondary"
            onPress={() => void importFrom("photos")}
            testID="capture-import-photos"
          />
        </View>
      </Sheet>
      {capture.sheet}
    </View>
  );
}

const TONES: Record<QueueJob["status"], StatusTone> = {
  pending: "neutral",
  sending: "info",
  failed: "danger",
  done: "success",
};

function UploadRow({ job }: { job: QueueJob<"capture-upload"> }) {
  const theme = useTheme();
  const t = useT("mobileCapture.hub.uploads");
  const progress = useUploadProgress(job.id);
  const result = job.result as CaptureUploadResult | null;
  const { name } = job.payload as unknown as CaptureUploadPayload;
  const percent = progress === null ? null : Math.round(progress * 100);
  const status =
    job.status === "sending"
      ? percent === null
        ? t("status.sending")
        : t("status.sendingPercent", { percent })
      : job.status === "done"
        ? t(result?.duplicate ? "status.duplicate" : "status.done")
        : job.status === "failed"
          ? t("status.failed")
          : t(job.lastError ? "status.retrying" : "status.pending");
  const reason =
    job.status === "failed" ? (job.lastError?.message ?? t("status.failedGeneric")) : null;
  return (
    <Card padded={false} testID={`capture-upload-${job.id}`}>
      <ListRow
        title={name}
        subtitle={reason ?? undefined}
        detail={<StatusChip label={status} tone={TONES[job.status]} />}
        accessibilityValueText={[status, reason].filter(Boolean).join(", ")}
        showChevron={false}
        testID={`capture-upload-row-${job.id}`}
      />
      {job.status === "sending" && percent !== null ? (
        <View
          accessible
          accessibilityRole="progressbar"
          accessibilityLabel={t("progressLabel", { name })}
          accessibilityValue={{ min: 0, max: 100, now: percent }}
          style={{
            height: 6,
            marginHorizontal: theme.space["4"],
            marginBottom: theme.space["3"],
            borderRadius: theme.radius.full,
            backgroundColor: theme.colors.surface.muted,
            overflow: "hidden",
          }}
          testID={`capture-upload-progress-${job.id}`}
        >
          <View
            style={{
              width: `${percent}%`,
              height: "100%",
              backgroundColor: theme.colors.text.default,
            }}
          />
        </View>
      ) : null}
      {job.status === "failed" ? (
        <View style={{ paddingHorizontal: theme.space["4"], paddingBottom: theme.space["3"] }}>
          <Button
            label={t("retry")}
            icon="refresh"
            variant="secondary"
            fullWidth={false}
            onPress={() => void retryJob(job.id)}
            testID={`capture-upload-retry-${job.id}`}
          />
        </View>
      ) : null}
    </Card>
  );
}
