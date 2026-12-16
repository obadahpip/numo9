// Y-03-T15 × Y-02-T29: the claim's receipt photo through the SHARED capture pieces
// (@/features/capture) — the default `ReceiptCapture` of ReceiptPhotoField:
//
// - "Take photo" opens the owner capture's `CaptureCamera` (receipt guide, crop to the guide,
//   flash, rotate, retake, the system document scanner where the phone has one; one page) in a
//   full-screen modal, hosted by `ReceiptCameraHost` (rendered by ReceiptPhotoField);
// - "Choose photo" uses the capture's system photo picker (no media permission needed);
// - both go through `processImage` (≤ 2 MB JPEG) and the capture's file keeping
//   (`captureServices().files.keep`, purged at sign-out like every capture).
//
// The camera asks for its permission itself and offers the phone's Settings when it was refused,
// so `take("camera")` never throws ReceiptPermissionError; cancelling resolves null.
import { useEffect, useState } from "react";
import { Modal } from "react-native";

import {
  CaptureCamera,
  captureServices,
  processImage,
  type CapturedPage,
} from "@/features/capture";

import type { ReceiptCapture, ReceiptPhoto } from "./ReceiptPhotoField";

interface CameraRequest {
  resolve: (photo: ReceiptPhoto | null) => void;
  reject: (error: unknown) => void;
}

type Host = (request: CameraRequest | null) => void;

const hosts: Host[] = [];
let pending: CameraRequest | null = null;

function show(request: CameraRequest | null): void {
  pending = request;
  hosts[0]?.(request); // one modal, even with several receipt fields on the form
}

async function keepPhoto(uri: string): Promise<ReceiptPhoto> {
  const services = captureServices();
  const name = `receipt-${services.now()}.jpg`;
  const kept = await services.files.keep(uri, name);
  if (kept.uri !== uri) services.image.remove(uri);
  return { id: null, name, uri: kept.uri, size: kept.size, mimeType: "image/jpeg" };
}

/** The default ReceiptCapture: the owner capture's camera, picker and image processing. */
export const sharedReceiptCapture: ReceiptCapture = {
  async take(source) {
    if (source === "library") {
      const services = captureServices();
      const picked = await services.pickImages();
      const first = picked?.[0];
      if (!first) return null;
      const processed = await processImage(
        { uri: first.uri, width: first.width ?? 0, height: first.height ?? 0 },
        {},
        services.image,
      );
      return keepPhoto(processed.uri);
    }
    if (!hosts.length) throw new Error("receipt.camera.unavailable");
    pending?.resolve(null); // a second request replaces an unanswered one
    return new Promise<ReceiptPhoto | null>((resolve, reject) => show({ resolve, reject }));
  },
};

/** The full-screen receipt camera; ReceiptPhotoField renders it (only the first one shows). */
export function ReceiptCameraHost() {
  const [request, setRequest] = useState<CameraRequest | null>(null);
  useEffect(() => {
    const host: Host = setRequest;
    hosts.push(host);
    return () => {
      hosts.splice(hosts.indexOf(host), 1);
      if (!hosts.length && pending) {
        pending.resolve(null);
        pending = null;
      }
    };
  }, []);

  const finish = (answer: (current: CameraRequest) => void) => {
    const current = request;
    show(null);
    if (current) answer(current);
  };

  const onDone = (pages: CapturedPage[]) => {
    const first = pages[0];
    finish((current) => {
      if (!first) return current.resolve(null);
      keepPhoto(first.uri).then(current.resolve, current.reject);
    });
  };

  return (
    <Modal
      visible={request !== null}
      animationType="slide"
      presentationStyle="fullScreen"
      onRequestClose={() => finish((current) => current.resolve(null))}
    >
      {request ? (
        <CaptureCamera
          testID="claim-camera"
          maxPages={1}
          onDone={onDone}
          onCancel={() => finish((current) => current.resolve(null))}
        />
      ) : null}
    </Modal>
  );
}
