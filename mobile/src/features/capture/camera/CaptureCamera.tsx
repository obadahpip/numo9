// Y-02-T29: the receipt camera — reused by the employee's expense claim (Y-03-T15):
//
//   <CaptureCamera onDone={(pages) => …} onCancel={() => router.back()} />
//
// - expo-camera preview with a receipt guide; the shutter crops the photo to the guide
//   (camera/guide.ts) and processes it (crop → rotate → ≤ 2 MB JPEG → perceptual hash);
// - "Detect edges": the system document scanner (VisionKit / ML Kit, real edge detection and
//   auto-crop, several pages) where the phone has one;
// - flash Off / On / Auto; several pages per receipt ("Add page"), up to `maxPages`;
// - after each shot: Rotate, Use whole photo / Crop to guide, Retake, Add page, Use photo;
// - permission: asked here (never at launch); refused for good → "Numo9 needs camera access…"
//   with a link to the phone's Settings.
//
// Volume-button shutter: Expo has no API for the hardware volume keys (it needs a native module
// such as react-native-volume-manager, not in the app) — the on-screen shutter is the only one.
import { CameraView, useCameraPermissions } from "expo-camera";
import { useCallback, useRef, useState } from "react";
import { Image, Pressable, View, type LayoutChangeEvent } from "react-native";

import { useT } from "@/i18n";
import { TOUCH_TARGET } from "@/theme";
import { Button, EmptyState, IconButton, Text, useTheme } from "@/ui";

import {
  processImage,
  type ImageEdits,
  type ProcessedImage,
  type QuarterTurn,
  type SourceImage,
} from "../image/processImage";
import { captureServices } from "../services";

import { guideCropRect, guideRect, nextFlash, type FlashSetting, type Size } from "./guide";

/** One page ready to queue: the processed JPEG, and how it was made (to adjust it again). */
export interface CapturedPage extends ProcessedImage {
  source: SourceImage;
  edits: ImageEdits;
  /** The crop used by "Crop to guide" (null when there was no guide, e.g. the scanner). */
  guideCrop: ImageEdits["crop"];
}

export interface CaptureCameraProps {
  onDone: (pages: CapturedPage[]) => void;
  onCancel: () => void;
  /** Default 10. 1 → no "Add page". */
  maxPages?: number;
  /** Offered when the camera can't be used (permission refused). */
  onUseFilesInstead?: () => void;
  testID?: string;
}

type Mode = "camera" | "review";

function quarter(rotate: QuarterTurn | undefined): QuarterTurn {
  return (((rotate ?? 0) + 90) % 360) as QuarterTurn;
}

export function CaptureCamera({
  onDone,
  onCancel,
  maxPages = 10,
  onUseFilesInstead,
  testID = "capture-camera",
}: CaptureCameraProps) {
  const theme = useTheme();
  const t = useT("mobileCapture.camera");
  const [permission, requestPermission] = useCameraPermissions();
  const camera = useRef<CameraView>(null);
  const [view, setView] = useState<Size>({ width: 0, height: 0 });
  const [flash, setFlash] = useState<FlashSetting>("off");
  const [pages, setPages] = useState<CapturedPage[]>([]);
  const [mode, setMode] = useState<Mode>("camera");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const services = captureServices();

  const process = useCallback(
    async (source: SourceImage, edits: ImageEdits, guideCrop: ImageEdits["crop"]) => {
      const processed = await processImage(source, edits, services.image);
      return { ...processed, source, edits, guideCrop } satisfies CapturedPage;
    },
    [services.image],
  );

  const run = useCallback(
    async (work: () => Promise<void>) => {
      setBusy(true);
      setError(null);
      try {
        await work();
      } catch {
        setError(t("error"));
      } finally {
        setBusy(false);
      }
    },
    [t],
  );

  const shoot = () =>
    run(async () => {
      const picture = await camera.current?.takePictureAsync({ quality: 1, exif: false });
      if (!picture) throw new Error("no picture");
      const source = { uri: picture.uri, width: picture.width, height: picture.height };
      const crop = view.width > 0 ? guideCropRect(source, view, guideRect(view)) : null;
      const page = await process(source, { crop }, crop);
      services.image.remove(picture.uri);
      setPages((current) => [...current, page]);
      setMode("review");
    });

  const scan = () =>
    run(async () => {
      const uris = await services.scanner.scan();
      if (!uris || uris.length === 0) return;
      const room = Math.max(0, maxPages - pages.length);
      const scanned: CapturedPage[] = [];
      for (const uri of uris.slice(0, room)) {
        // The scanner already cropped to the detected edges; only compress and hash.
        const size = await probeSize(uri);
        scanned.push(await process({ uri, ...size }, {}, null));
      }
      setPages((current) => [...current, ...scanned]);
      setMode("review");
    });

  /** Re-make the last page from its original photo with other adjustments. */
  const adjustLast = (change: (page: CapturedPage) => ImageEdits) =>
    run(async () => {
      const last = pages.at(-1);
      if (!last) return;
      const next = await process(last.source, change(last), last.guideCrop);
      services.image.remove(last.uri);
      setPages((current) => [...current.slice(0, -1), next]);
    });

  const retake = () => {
    const last = pages.at(-1);
    if (last) services.image.remove(last.uri);
    setPages((current) => current.slice(0, -1));
    setMode("camera");
  };

  const onLayout = (event: LayoutChangeEvent) => {
    const { width, height } = event.nativeEvent.layout;
    setView({ width, height });
  };

  // ---- permission states ----
  if (!permission) {
    return (
      <View
        style={{ flex: 1, backgroundColor: theme.colors.surface.inverse }}
        testID={`${testID}-loading`}
      />
    );
  }
  if (!permission.granted) {
    const denied = !permission.canAskAgain;
    return (
      <View
        style={{
          flex: 1,
          justifyContent: "center",
          padding: theme.space["4"],
          gap: theme.space["3"],
        }}
        testID={`${testID}-permission`}
      >
        <EmptyState
          icon="camera"
          title={t(denied ? "denied.title" : "ask.title")}
          body={t(denied ? "denied.body" : "ask.body")}
          action={
            denied
              ? { label: t("denied.openSettings"), onPress: services.openSettings }
              : { label: t("ask.allow"), onPress: () => void requestPermission() }
          }
          {...(onUseFilesInstead
            ? { secondaryAction: { label: t("useFiles"), onPress: onUseFilesInstead } }
            : {})}
          testID={`${testID}-permission-state`}
        />
        <Button label={t("close")} variant="ghost" onPress={onCancel} testID={`${testID}-close`} />
      </View>
    );
  }

  const last = pages.at(-1);
  const canAdd = pages.length < maxPages;
  const black = theme.colors.surface.inverse;
  const onBlack = theme.colors.text.inverse;

  // ---- review the last page ----
  if (mode === "review" && last) {
    const cropped = !!last.edits.crop;
    return (
      <View style={{ flex: 1, backgroundColor: black }} testID={`${testID}-review`}>
        <View style={{ flex: 1, padding: theme.space["4"] }}>
          <Image
            source={{ uri: last.uri }}
            resizeMode="contain"
            style={{ flex: 1 }}
            accessibilityRole="image"
            accessibilityLabel={t("review.imageLabel", { page: pages.length })}
            testID={`${testID}-review-image`}
          />
        </View>
        <View style={{ padding: theme.space["4"], gap: theme.space["2"] }}>
          <Text tone="inverse" accessibilityLiveRegion="polite" testID={`${testID}-page-count`}>
            {t("review.pages", { count: pages.length })}
          </Text>
          {error ? (
            <Text tone="inverse" accessibilityRole="alert">
              {error}
            </Text>
          ) : null}
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}>
            <Button
              label={t("review.rotate")}
              icon="refresh"
              variant="secondary"
              fullWidth={false}
              loading={busy}
              onPress={() =>
                void adjustLast((page) => ({ ...page.edits, rotate: quarter(page.edits.rotate) }))
              }
              testID={`${testID}-rotate`}
            />
            {last.guideCrop ? (
              <Button
                label={t(cropped ? "review.wholePhoto" : "review.cropToGuide")}
                variant="secondary"
                fullWidth={false}
                disabled={busy}
                onPress={() =>
                  void adjustLast((page) => ({
                    ...page.edits,
                    crop: page.edits.crop ? null : page.guideCrop,
                  }))
                }
                testID={`${testID}-crop-toggle`}
              />
            ) : null}
            <Button
              label={t("review.retake")}
              variant="ghost"
              fullWidth={false}
              disabled={busy}
              onPress={retake}
              testID={`${testID}-retake`}
            />
          </View>
          {canAdd ? (
            <Button
              label={t("review.addPage")}
              icon="plus"
              variant="secondary"
              disabled={busy}
              onPress={() => setMode("camera")}
              testID={`${testID}-add-page`}
            />
          ) : null}
          <Button
            label={t("review.use", { count: pages.length })}
            icon="check"
            disabled={busy}
            onPress={() => onDone(pages)}
            testID={`${testID}-use`}
          />
        </View>
      </View>
    );
  }

  // ---- the camera ----
  const guide = view.width > 0 ? guideRect(view) : null;
  return (
    <View style={{ flex: 1, backgroundColor: black }} testID={testID}>
      <View style={{ flex: 1 }} onLayout={onLayout} testID={`${testID}-frame`}>
        <CameraView
          ref={camera}
          style={{ flex: 1 }}
          facing="back"
          flash={flash}
          mode="picture"
          testID={`${testID}-preview`}
        />
        {guide ? (
          <View
            pointerEvents="none"
            accessibilityElementsHidden
            importantForAccessibility="no-hide-descendants"
            style={{
              position: "absolute",
              left: guide.originX,
              top: guide.originY,
              width: guide.width,
              height: guide.height,
              borderWidth: 3,
              borderRadius: theme.radius.md,
              borderColor: theme.colors.border.accent,
            }}
            testID={`${testID}-guide`}
          />
        ) : null}
        <View
          style={{
            position: "absolute",
            top: theme.space["4"],
            left: theme.space["4"],
            right: theme.space["4"],
            flexDirection: "row",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <IconButton
            icon="close"
            accessibilityLabel={t("close")}
            onPress={onCancel}
            variant="filled"
            testID={`${testID}-close`}
          />
          <Button
            label={t(`flash.${flash}`)}
            variant="secondary"
            fullWidth={false}
            accessibilityHint={t("flash.hint")}
            onPress={() => setFlash(nextFlash(flash))}
            testID={`${testID}-flash`}
          />
        </View>
        <Text
          tone="inverse"
          style={{
            position: "absolute",
            bottom: theme.space["4"],
            left: 0,
            right: 0,
            textAlign: "center",
          }}
        >
          {t("hint")}
        </Text>
      </View>
      <View
        style={{
          padding: theme.space["4"],
          gap: theme.space["3"],
          alignItems: "center",
          backgroundColor: black,
        }}
      >
        {error ? (
          <Text style={{ color: onBlack }} accessibilityRole="alert" testID={`${testID}-error`}>
            {error}
          </Text>
        ) : null}
        <View
          style={{
            flexDirection: "row",
            alignItems: "center",
            justifyContent: "space-between",
            alignSelf: "stretch",
          }}
        >
          <View style={{ flex: 1, alignItems: "flex-start" }}>
            {services.scanner.available ? (
              <Button
                label={t("detectEdges")}
                variant="secondary"
                fullWidth={false}
                disabled={busy || !canAdd}
                onPress={() => void scan()}
                testID={`${testID}-scan`}
              />
            ) : null}
          </View>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={t("shutter")}
            accessibilityState={{ disabled: busy || !canAdd, busy }}
            disabled={busy || !canAdd}
            onPress={() => void shoot()}
            testID={`${testID}-shutter`}
            style={{
              width: TOUCH_TARGET + 28,
              height: TOUCH_TARGET + 28,
              borderRadius: theme.radius.full,
              borderWidth: 5,
              borderColor: onBlack,
              backgroundColor: busy ? theme.colors.text.disabled : theme.colors.surface.accent,
            }}
          />
          <View style={{ flex: 1, alignItems: "flex-end" }}>
            {pages.length > 0 ? (
              <Button
                label={t("review.use", { count: pages.length })}
                variant="secondary"
                fullWidth={false}
                disabled={busy}
                onPress={() => onDone(pages)}
                testID={`${testID}-done`}
              />
            ) : null}
          </View>
        </View>
      </View>
    </View>
  );
}

/** Pixel size of an image file (the scanner gives only URIs); 0 × 0 when unknown (measured by
 * the first compression render instead). */
async function probeSize(uri: string): Promise<{ width: number; height: number }> {
  try {
    const { width, height } = await Image.getSize(uri);
    return { width: width || 0, height: height || 0 };
  } catch {
    return { width: 0, height: 0 };
  }
}
