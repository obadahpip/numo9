// Y-02-T29: route /capture-camera — the receipt camera, then the pages go to the send queue of
// the active organisation (one page → JPEG; several → one PDF, one receipt = one document).
import { useRouter } from "expo-router";
import { useRef } from "react";
import { View } from "react-native";

import { CaptureCamera, type CapturedPage } from "./camera/CaptureCamera";
import { captureFileName } from "./queueCapture";
import { captureServices } from "./services";
import { useCaptureSubmit, type PendingCapture } from "./useCaptureSubmit";

export function CaptureCameraScreen() {
  const router = useRouter();
  const taken = useRef<CapturedPage[]>([]);
  const close = () => {
    if (router.canGoBack()) router.back();
    else router.replace("/capture");
  };
  const capture = useCaptureSubmit({
    onSettled: () => {
      // The queue kept its own copy: the camera's files can go.
      const { image } = captureServices();
      for (const page of taken.current) image.remove(page.uri);
      taken.current = [];
      close();
    },
  });

  const onDone = async (pages: CapturedPage[]) => {
    const services = captureServices();
    taken.current = pages;
    const first = pages[0];
    if (!first) return;
    const now = services.now();
    let item: PendingCapture;
    if (pages.length === 1) {
      item = {
        file: { uri: first.uri, name: captureFileName(now, "jpg"), mimeType: "image/jpeg" },
        hash: first.hash,
        pages: 1,
        source: "camera",
      };
    } else {
      const pdf = await services.pagesToPdf(pages);
      item = {
        file: { uri: pdf, name: captureFileName(now, "pdf"), mimeType: "application/pdf" },
        hash: first.hash,
        pages: pages.length,
        source: "camera",
      };
    }
    await capture.submit([item]);
  };

  return (
    <View style={{ flex: 1 }}>
      <CaptureCamera
        onDone={(pages) => void onDone(pages)}
        onCancel={close}
        onUseFilesInstead={close}
      />
      {capture.sheet}
    </View>
  );
}
