// Y-01-T24: the upload queue ("Waiting to send").
import { Stack } from "expo-router";

import { QueueScreen } from "@/features/queue";
import { useT } from "@/i18n";

export default function QueueRoute() {
  const t = useT("mobileData.queue");
  return (
    <>
      <Stack.Screen options={{ headerShown: true, title: t("title") }} />
      <QueueScreen />
    </>
  );
}
