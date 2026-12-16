// Y-02-T25: the documents of a bill (or a claim's receipts) — one row each. An image opens full
// screen and zooms (pinch / double-tap, ZoomableImage); a PDF is downloaded from its signed URL and
// opened with the share sheet (open in another app, save, send). Each open asks the server for a
// fresh 5-minute signed URL (never cached — it expires, and the server logs who opened it).
import { useState } from "react";
import { ActivityIndicator, Modal, View } from "react-native";

import { ApiError } from "@/api";
import { useT } from "@/i18n";
import { useApi } from "@/shell/api";
import {
  Button,
  ErrorState,
  ListRow,
  shortReference,
  Text,
  useReducedMotion,
  useSnackbar,
  useTheme,
} from "@/ui";

import { signedUrl } from "./api";
import { documentKind, downloadAndShare } from "./files";
import { ZoomableImage } from "./ZoomableImage";

export interface ViewerDocument {
  id: string;
  name: string;
  mime: string;
}

export interface AttachmentViewerProps {
  orgId: string;
  documents: readonly ViewerDocument[];
  testID?: string;
}

/** `failed`: the support reference of the refused signed-URL request. */
type Open = { document: ViewerDocument; uri: string | null; failed: string | null };

function referenceOf(error: unknown): string {
  return shortReference(error instanceof ApiError ? error.reference : null);
}

export function AttachmentViewer({ orgId, documents, testID }: AttachmentViewerProps) {
  const theme = useTheme();
  const t = useT("mobileApprovals.attachments");
  const reduceMotion = useReducedMotion();
  const api = useApi();
  const snackbar = useSnackbar();
  const [open, setOpen] = useState<Open | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const showImage = async (document: ViewerDocument) => {
    setOpen({ document, uri: null, failed: null });
    try {
      const uri = await signedUrl(api, orgId, document.id);
      setOpen((current) => (current?.document.id === document.id ? { ...current, uri } : current));
    } catch (error) {
      setOpen((current) =>
        current?.document.id === document.id ? { ...current, failed: referenceOf(error) } : current,
      );
    }
  };

  const share = async (document: ViewerDocument) => {
    setBusy(document.id);
    try {
      const url = await signedUrl(api, orgId, document.id, true);
      const shared = await downloadAndShare(url, document);
      if (!shared) snackbar.show({ message: t("shareUnavailable") });
    } catch {
      snackbar.show({ message: t("openFailed", { name: document.name }) });
    } finally {
      setBusy(null);
    }
  };

  if (documents.length === 0) {
    return (
      <Text tone="muted" testID={testID ? `${testID}-empty` : undefined}>
        {t("none")}
      </Text>
    );
  }

  return (
    <View testID={testID}>
      {documents.map((document) => {
        const kind = documentKind(document.mime, document.name);
        const isImage = kind === "image";
        return (
          <ListRow
            key={document.id}
            testID={`attachment-${document.id}`}
            title={document.name}
            subtitle={t(isImage ? "image" : kind === "pdf" ? "pdf" : "file")}
            leadingIcon={isImage ? "eye" : "document"}
            value={
              busy === document.id ? (
                <ActivityIndicator accessibilityLabel={t("opening")} />
              ) : undefined
            }
            accessibilityLabel={t(isImage ? "viewLabel" : "openLabel", { name: document.name })}
            accessibilityHint={isImage ? t("viewHint") : t("openHint")}
            disabled={busy !== null}
            onPress={() => void (isImage ? showImage(document) : share(document))}
          />
        );
      })}
      <Modal
        visible={open !== null}
        animationType={reduceMotion ? "none" : "fade"}
        onRequestClose={() => setOpen(null)}
        testID="attachment-viewer"
      >
        <View style={{ flex: 1, backgroundColor: theme.colors.surface.default }}>
          <View
            style={{
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "space-between",
              padding: theme.space["3"],
              paddingTop: theme.space["10"],
              gap: theme.space["2"],
            }}
          >
            <Text
              variant="subheading"
              numberOfLines={1}
              style={{ flex: 1 }}
              accessibilityRole="header"
            >
              {open?.document.name ?? ""}
            </Text>
            <Button
              label={t("close")}
              variant="ghost"
              icon="close"
              testID="attachment-viewer-close"
              onPress={() => setOpen(null)}
            />
          </View>
          {open && open.failed !== null ? (
            <ErrorState
              testID="attachment-viewer-error"
              title={t("openFailed", { name: open.document.name })}
              reference={open.failed}
              onRetry={() => void showImage(open.document)}
            />
          ) : open?.uri ? (
            <ZoomableImage testID="attachment-image" uri={open.uri} name={open.document.name} />
          ) : (
            <ActivityIndicator
              testID="attachment-viewer-loading"
              accessibilityLabel={t("opening")}
              style={{ flex: 1 }}
            />
          )}
        </View>
      </Modal>
    </View>
  );
}
