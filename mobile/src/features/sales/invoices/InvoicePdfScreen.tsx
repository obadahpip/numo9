// Y-02-T19: the invoice PDF (route /invoices/[id]/pdf[?revision=n]) — the backend's PDF of the
// current revision (stamped "Revision n of invoice 101"; a superseded revision watermarked
// "Superseded"), saved on the phone so it opens later without a connection (ADR-0024: "offline"
// = a saved file, not an offline app), opened in the system viewer and shared with the share
// sheet. Saving needs a connection; opening / sharing a saved copy doesn't.
import { Stack, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";

import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { useApi } from "@/shell/api";
import { Button, Card, Icon, SkeletonList, StatusChip, Text, useSnackbar, useTheme } from "@/ui";

import { fetchInvoicePdf, useInvoice, useRevisions } from "./api";
import { openPdf, savedPdf, savePdf, sharePdf, type SavedPdf } from "./device";

export function InvoicePdfScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.pdf");
  const f = useFormat();
  const api = useApi();
  const snackbar = useSnackbar();
  const online = useOnlineAction();
  const params = useLocalSearchParams<{ id?: string; revision?: string }>();
  const id = typeof params.id === "string" ? params.id : null;
  const asked =
    typeof params.revision === "string" && /^\d{1,4}$/.test(params.revision)
      ? Number(params.revision)
      : null;
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const invoice = useInvoice(orgId, id);
  const revisions = useRevisions(orgId, id, asked !== null);
  const revision = asked ?? invoice.data?.revision ?? null;
  const [saved, setSaved] = useState<SavedPdf | null>(() =>
    id ? savedPdf(id, asked ?? null) : null,
  );
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  const row = revisions.data?.revisions.find((r) => r.revision === asked);
  const number = row?.number_display ?? invoice.data?.number_display ?? invoice.data?.number ?? "";
  const base = invoice.data?.number ?? "";
  const superseded = !!row && !row.current;
  const title = t("title", { number });
  // A saved copy is looked up again once the current revision is known.
  const current = saved ?? (id && revision !== null ? savedPdf(id, revision) : null);

  const download = online.guard(() => {
    if (!orgId || !id) return;
    setSaving(true);
    setFailed(false);
    void fetchInvoicePdf(api, orgId, id, asked)
      .then((bytes) => savePdf(id, revision, bytes))
      .then((file) => {
        setSaved(file);
        snackbar.show({ message: t("savedNow") });
      })
      .catch(() => setFailed(true))
      .finally(() => setSaving(false));
  });

  if (!id) return null;
  if (invoice.isPending && !current) {
    return (
      <View testID="pdf-loading" style={{ padding: theme.space["4"] }}>
        <SkeletonList rows={3} />
      </View>
    );
  }

  return (
    <ScrollView
      testID="invoice-pdf"
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Stack.Screen options={{ title }} />
      <Card testID="pdf-card">
        <View style={{ gap: theme.space["3"], alignItems: "flex-start" }}>
          <Icon name="document" size={32} />
          <Text variant="title" accessibilityRole="header">
            {title}
          </Text>
          {revision !== null && base ? (
            <Text testID="pdf-stamp">{t("stamp", { revision, number, base })}</Text>
          ) : null}
          {superseded ? <StatusChip label={t("superseded")} tone="warning" icon="warning" /> : null}
          {current ? (
            <Text testID="pdf-saved" tone="muted">
              {current.savedAt
                ? t("saved", { when: f.relative(new Date(current.savedAt)) })
                : t("savedNow")}
            </Text>
          ) : (
            <Text tone="muted">{t("offlineHint")}</Text>
          )}
          {failed ? (
            <Text testID="pdf-failed" tone="danger" accessibilityRole="alert">
              {t("failed")}
            </Text>
          ) : null}
        </View>
      </Card>
      {current ? (
        <View style={{ gap: theme.space["2"] }}>
          <Button
            testID="pdf-open"
            label={t("open")}
            icon="eye"
            onPress={() =>
              void openPdf(current, title).catch(() => snackbar.show({ message: t("openFailed") }))
            }
          />
          <Button
            testID="pdf-share"
            variant="secondary"
            label={t("share")}
            icon="external"
            onPress={() => void sharePdf(current, title)}
          />
          <Button
            testID="pdf-download"
            variant="ghost"
            label={saving ? t("downloading") : t("replace")}
            loading={saving}
            disabledReason={online.disabledReason}
            onPress={download}
          />
        </View>
      ) : (
        <Button
          testID="pdf-download"
          label={saving ? t("downloading") : t("download")}
          icon="inbox"
          loading={saving}
          disabledReason={online.disabledReason}
          onPress={download}
        />
      )}
    </ScrollView>
  );
}
