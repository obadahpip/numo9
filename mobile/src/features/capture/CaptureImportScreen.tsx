// Y-02-T31: route /capture-import?uri=… — a PDF or image another app handed to Numo9 ("Open in
// Numo9" on iOS, "Open with" on Android; src/links/nativeIntent.ts). One tap queues it for the
// active organisation (named on the button, so a person with several organisations sees where it
// goes); the person can switch organisation first from the header.
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { ScrollView, View } from "react-native";

import { useShell } from "@/features/shell/ShellProvider";
import { useT } from "@/i18n";
import { clearPendingLink } from "@/links/pending";
import { Button, Card, EmptyState, ListRow, Text, useTheme } from "@/ui";

import { isReadable, prepareImports, sharedFile } from "./importFiles";
import { captureServices } from "./services";
import { useCaptureSubmit } from "./useCaptureSubmit";

export function CaptureImportScreen() {
  const theme = useTheme();
  const t = useT("mobileCapture.share");
  const router = useRouter();
  const shell = useShell();
  const { uri } = useLocalSearchParams<{ uri?: string }>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const done = () => router.replace("/capture");
  const capture = useCaptureSubmit({ onSettled: done });

  // Opened from a remembered link: forget it so "/" doesn't open it again.
  useEffect(() => clearPendingLink(), []);

  const file = useMemo(
    () => (uri ? sharedFile(uri, captureServices().files.describe(uri)) : null),
    [uri],
  );
  const org = shell.activeOrg;

  if (!file || !isReadable(file.mimeType)) {
    return (
      <View style={{ flex: 1, padding: theme.space["4"], justifyContent: "center" }}>
        <EmptyState
          icon="document"
          title={t("unsupported.title")}
          body={t("unsupported.body")}
          action={{ label: t("close"), onPress: done }}
          testID="capture-import-unsupported"
        />
      </View>
    );
  }

  const upload = async () => {
    setBusy(true);
    setFailed(false);
    try {
      const { ready } = await prepareImports([file], "share");
      await capture.submit(ready);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }} testID="capture-import">
      <ScrollView contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["3"] }}>
        <Text variant="title" accessibilityRole="header">
          {t("title")}
        </Text>
        <Card padded={false}>
          <ListRow
            title={file.name}
            subtitle={t(file.mimeType === "application/pdf" ? "kind.pdf" : "kind.image")}
            leadingIcon="document"
            testID="capture-import-file"
          />
        </Card>
        <Text tone="muted">{t("body", { org: org?.name ?? "" })}</Text>
        {failed ? (
          <Text tone="danger" accessibilityRole="alert" testID="capture-import-error">
            {t("failed")}
          </Text>
        ) : null}
        <Button
          label={t("upload", { org: org?.name ?? "" })}
          icon="check"
          loading={busy}
          disabled={!org}
          onPress={() => void upload()}
          testID="capture-import-upload"
        />
        <Button label={t("cancel")} variant="ghost" onPress={done} testID="capture-import-cancel" />
      </ScrollView>
      {capture.sheet}
    </View>
  );
}
