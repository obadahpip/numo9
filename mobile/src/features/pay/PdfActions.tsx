// Y-03-T07 / T09: "Save PDF on this phone", then "Open" and "Share" from the saved copy — no
// connection needed once it is saved (ADR-0024). Saving fetches a fresh 5-minute signed URL
// first; while offline the save button says "Needs connection". A document without a PDF yet
// shows the server's reason (the figures on screen are the official ones).
import { useCallback, useState } from "react";
import { View } from "react-native";

import { ApiError } from "@/api";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { Button, Card, Text, useSnackbar, useTheme } from "@/ui";

import type { SignedPdf } from "./api";
import { pdfDevice } from "./pdfFiles";

export interface PdfActionsProps {
  orgId: string;
  /** File name on the phone (pdfFileName()). */
  fileName: string;
  /** The PDF exists on the server (`pdf_available`). */
  available: boolean;
  /** Fetch the signed URL (download = as an attachment). */
  fetchLink: () => Promise<SignedPdf>;
  /** Share sheet title ("Pay stub of December 12, 2026"). */
  title: string;
  /** Shown instead of the buttons when `available` is false. */
  unavailableMessage: string;
  testID?: string;
}

export function PdfActions({
  orgId,
  fileName,
  available,
  fetchLink,
  title,
  unavailableMessage,
  testID = "pdf-actions",
}: PdfActionsProps) {
  const theme = useTheme();
  const t = useT("mobileEmployee.pdf");
  const snackbar = useSnackbar();
  const online = useOnlineAction();
  const [savedUri, setSavedUri] = useState<string | null>(() =>
    pdfDevice().savedUri(orgId, fileName),
  );
  const [busy, setBusy] = useState<"save" | "share" | "open" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const save = useCallback(async (): Promise<string | null> => {
    setError(null);
    try {
      const link = await fetchLink();
      const uri = await pdfDevice().download(link.url, orgId, fileName);
      setSavedUri(uri);
      return uri;
    } catch (failure) {
      setError(failure instanceof ApiError && failure.message ? failure.message : t("failed"));
      return null;
    }
  }, [fetchLink, orgId, fileName, t]);

  const run = useCallback(
    async (what: "save" | "share" | "open") => {
      setBusy(what);
      try {
        let uri = savedUri;
        if (what === "save" || !uri) {
          uri = await save();
          if (uri && what === "save") snackbar.show({ message: t("savedToast") });
        }
        if (!uri) return;
        if (what === "share") await pdfDevice().share(uri, title);
        if (what === "open") await pdfDevice().open(uri);
      } catch {
        setError(t("failed"));
      } finally {
        setBusy(null);
      }
    },
    [savedUri, save, snackbar, t, title],
  );

  if (!available) {
    return (
      <Card tone="subtle" testID={`${testID}-unavailable`}>
        <Text tone="muted">{unavailableMessage}</Text>
      </Card>
    );
  }

  // Not saved yet: every action needs the connection (it downloads first).
  const needs = savedUri ? undefined : online.disabledReason;
  return (
    <View testID={testID} style={{ gap: theme.space["2"] }}>
      {savedUri ? (
        <Text variant="caption" tone="success" testID={`${testID}-saved`}>
          {t("saved")}
        </Text>
      ) : null}
      {savedUri ? (
        <Button
          label={t("open")}
          icon="eye"
          onPress={() => void run("open")}
          loading={busy === "open"}
          testID={`${testID}-open`}
        />
      ) : (
        <Button
          label={t("save")}
          icon="document"
          onPress={online.guard(() => void run("save"))}
          loading={busy === "save"}
          disabledReason={needs}
          testID={`${testID}-save`}
        />
      )}
      <Button
        label={t("share")}
        icon="external"
        variant="secondary"
        onPress={() => void run("share")}
        loading={busy === "share"}
        disabledReason={needs}
        testID={`${testID}-share`}
      />
      {savedUri ? (
        <Button
          label={t("saveAgain")}
          variant="ghost"
          onPress={online.guard(() => void run("save"))}
          loading={busy === "save"}
          disabledReason={online.disabledReason}
          testID={`${testID}-refresh`}
        />
      ) : null}
      {error ? (
        <Text tone="danger" accessibilityRole="alert" testID={`${testID}-error`}>
          {error}
        </Text>
      ) : null}
    </View>
  );
}
