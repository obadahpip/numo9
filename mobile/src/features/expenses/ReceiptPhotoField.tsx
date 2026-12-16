// Y-03-T15: the receipt photo of a claim line — "Take photo" (camera) or "Choose photo" (library),
// compressed to a JPEG of at most 2 MB and kept in the app's documents folder (so a draft saved
// while the connection drops still has its photo when the send queue uploads it).
//
// The device layer is the `ReceiptCapture` interface. The default is `sharedReceiptCapture`
// (./sharedReceiptCapture.tsx): the owner capture's CaptureCamera (receipt guide, crop, scanner)
// and processImage from @/features/capture, the camera hosted by `ReceiptCameraHost` below.
// `expoReceiptCapture` (expo-image-picker + expo-image-manipulator) is kept as a fallback;
// `setReceiptCapture(…)` replaces the default (tests) — the field and the claim form don't change.
import * as ImageManipulator from "expo-image-manipulator";
import * as ImagePicker from "expo-image-picker";
import { Directory, File, Paths } from "expo-file-system";
import { useState } from "react";
import { Image, View } from "react-native";

import { useT } from "@/i18n";
import { Button, Text, useTheme } from "@/ui";

import { ReceiptCameraHost, sharedReceiptCapture } from "./sharedReceiptCapture";

/** A receipt picture on the phone, or one already uploaded (`id`). */
export interface ReceiptPhoto {
  /** Uploaded document id (null until uploaded). */
  id: string | null;
  name: string;
  /** Local file (null for a receipt already on the server). */
  uri: string | null;
  size: number;
  mimeType: string;
}

export interface ReceiptCapture {
  /** Take or choose a picture; null when the person cancels. Throws `ReceiptPermissionError`. */
  take(source: "camera" | "library"): Promise<ReceiptPhoto | null>;
}

export class ReceiptPermissionError extends Error {
  constructor() {
    super("receipt.permission");
    this.name = "ReceiptPermissionError";
  }
}

/** The upload limit of a receipt picture (the owner capture's rule: ≤ 2 MB). */
export const RECEIPT_MAX_BYTES = 2 * 1024 * 1024;
const WIDTHS = [2000, 1600, 1200, 900];
const FOLDER = "numo9-receipts";

/** Resize / recompress until the JPEG is at most 2 MB (the last try is kept regardless). */
export async function compressReceipt(uri: string): Promise<{ uri: string; size: number }> {
  let last = { uri, size: Number.POSITIVE_INFINITY };
  for (const [index, width] of WIDTHS.entries()) {
    const result = await ImageManipulator.manipulateAsync(uri, [{ resize: { width } }], {
      compress: index === 0 ? 0.7 : 0.6,
      format: ImageManipulator.SaveFormat.JPEG,
    });
    const size = new File(result.uri).size ?? 0;
    last = { uri: result.uri, size };
    if (size > 0 && size <= RECEIPT_MAX_BYTES) break;
  }
  return last;
}

function keep(uri: string): string {
  const dir = new Directory(Paths.document, FOLDER);
  if (!dir.exists) dir.create({ intermediates: true, idempotent: true });
  const target = new File(dir, `receipt-${Date.now()}.jpg`);
  new File(uri).copy(target);
  return target.uri;
}

export const expoReceiptCapture: ReceiptCapture = {
  async take(source) {
    const permission =
      source === "camera"
        ? await ImagePicker.requestCameraPermissionsAsync()
        : await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!permission.granted) throw new ReceiptPermissionError();
    const options: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 1 };
    const picked =
      source === "camera"
        ? await ImagePicker.launchCameraAsync(options)
        : await ImagePicker.launchImageLibraryAsync(options);
    const asset = picked.canceled ? null : picked.assets[0];
    if (!asset) return null;
    const compressed = await compressReceipt(asset.uri);
    return {
      id: null,
      name: `receipt-${Date.now()}.jpg`,
      uri: keep(compressed.uri),
      size: compressed.size,
      mimeType: "image/jpeg",
    };
  },
};

let capture: ReceiptCapture = sharedReceiptCapture;

export function receiptCapture(): ReceiptCapture {
  return capture;
}

/** Replace the device layer (the shared capture components, tests); returns the previous one. */
export function setReceiptCapture(next: ReceiptCapture): ReceiptCapture {
  const previous = capture;
  capture = next;
  return previous;
}

export interface ReceiptPhotoFieldProps {
  value: ReceiptPhoto | null;
  onChange: (photo: ReceiptPhoto | null) => void;
  disabled?: boolean;
  testID: string;
}

export function ReceiptPhotoField({ value, onChange, disabled, testID }: ReceiptPhotoFieldProps) {
  const theme = useTheme();
  const t = useT("mobileEmployee.claims.receipt");
  const [error, setError] = useState<string | null>(null);

  const take = async (source: "camera" | "library") => {
    setError(null);
    try {
      const photo = await receiptCapture().take(source);
      if (photo) onChange(photo);
    } catch (failure) {
      setError(failure instanceof ReceiptPermissionError ? t("permission") : t("failed"));
    }
  };

  return (
    <View style={{ gap: theme.space["2"] }} testID={testID}>
      <Text variant="label">{t("label")}</Text>
      {value ? (
        <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["3"] }}>
          {value.uri ? (
            <Image
              source={{ uri: value.uri }}
              accessibilityIgnoresInvertColors
              accessible
              accessibilityLabel={t("preview")}
              style={{ width: 56, height: 72, borderRadius: theme.radius.sm }}
            />
          ) : null}
          <Text style={{ flex: 1 }} numberOfLines={1} testID={`${testID}-name`}>
            {value.name}
          </Text>
          <Button
            label={t("remove")}
            variant="ghost"
            fullWidth={false}
            disabled={disabled}
            onPress={() => onChange(null)}
            testID={`${testID}-remove`}
          />
        </View>
      ) : (
        <View style={{ flexDirection: "row", gap: theme.space["2"] }}>
          <View style={{ flex: 1 }}>
            <Button
              label={t("camera")}
              icon="camera"
              variant="secondary"
              disabled={disabled}
              onPress={() => void take("camera")}
              testID={`${testID}-camera`}
            />
          </View>
          <View style={{ flex: 1 }}>
            <Button
              label={t("library")}
              variant="secondary"
              disabled={disabled}
              onPress={() => void take("library")}
              testID={`${testID}-library`}
            />
          </View>
        </View>
      )}
      {error ? (
        <Text tone="danger" accessibilityRole="alert" testID={`${testID}-error`}>
          {error}
        </Text>
      ) : null}
      <ReceiptCameraHost />
    </View>
  );
}
