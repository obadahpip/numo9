"use client";

/**
 * Barcode field of the item editor (H-01-T18): typed or scanned. "Scan" opens the camera and
 * reads EAN-13 / EAN-8 / UPC-A / UPC-E / Code 128 / QR with the browser's `BarcodeDetector`, or —
 * where the browser has none (Safari, Firefox) — the `@zxing/browser` reader, loaded only then.
 * The code is kept as text (leading zeros stay, spaces go). While the person types, the field
 * checks the catalog and warns before saving when another item already has the barcode (the
 * server refuses it too: unique per organisation, H-01-T04).
 */
import { Button, Dialog, Input } from "@numo9/ui";
import { useEffect, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { itemUrl, itemsApi, type ItemRow } from "./api";
import { bcm } from "./barcodeMessages";

/** Barcode formats asked of `BarcodeDetector` (retail and shelf labels). */
export const BARCODE_FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e", "code_128", "qr_code"];
export const DUPLICATE_DEBOUNCE_MS = 300;

interface DetectedBarcode {
  rawValue: string;
}
interface Detector {
  detect: (source: HTMLVideoElement) => Promise<DetectedBarcode[]>;
}
type DetectorClass = new (options?: { formats?: string[] }) => Detector;

/** The browser's barcode detector class, when it has one. */
export function nativeDetector(): DetectorClass | null {
  const candidate = (globalThis as { BarcodeDetector?: DetectorClass }).BarcodeDetector;
  return typeof candidate === "function" ? candidate : null;
}

/** Keep a barcode as the text it is: digits and letters, no spaces. */
export function cleanBarcode(value: string): string {
  return value.replace(/\s+/g, "");
}

/**
 * Read one code from the camera into `video`: the native detector polled every 120 ms, else the
 * zxing reader. Resolves with the text, or null when stopped (`signal`).
 */
export async function scanOnce(
  video: HTMLVideoElement,
  signal: AbortSignal,
): Promise<string | null> {
  const Native = nativeDetector();
  if (Native) {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment" },
      audio: false,
    });
    try {
      video.srcObject = stream;
      await video.play().catch(() => undefined);
      const detector = new Native({ formats: BARCODE_FORMATS });
      while (!signal.aborted) {
        const found = await detector.detect(video).catch(() => [] as DetectedBarcode[]);
        const text = found.find((code) => code.rawValue)?.rawValue;
        if (text) return cleanBarcode(text);
        await new Promise((resolve) => setTimeout(resolve, 120));
      }
      return null;
    } finally {
      stream.getTracks().forEach((track) => track.stop());
      video.srcObject = null;
    }
  }
  const { BrowserMultiFormatReader } = await import("@zxing/browser");
  const reader = new BrowserMultiFormatReader();
  return new Promise<string | null>((resolve, reject) => {
    let controls: { stop: () => void } | null = null;
    let done = false;
    const finish = (text: string | null) => {
      if (done) return;
      done = true;
      controls?.stop();
      resolve(text);
    };
    signal.addEventListener("abort", () => finish(null), { once: true });
    reader
      .decodeFromVideoDevice(undefined, video, (result) => {
        if (result) finish(cleanBarcode(result.getText()));
      })
      .then((started) => {
        controls = started;
        if (done) started.stop();
      })
      .catch(reject);
  });
}

export interface BarcodeFieldProps {
  org: string;
  id: string;
  label: string;
  value: string;
  onChange: (barcode: string) => void;
  error?: string;
  /** The item being edited (left out of the duplicate check). */
  exclude?: string;
  /** Open the scanner on arrival (`?scan=1`). */
  autoScan?: boolean;
  /** Tests: replace the camera reader. */
  scan?: (video: HTMLVideoElement, signal: AbortSignal) => Promise<string | null>;
}

export function BarcodeField({
  org,
  id,
  label,
  value,
  onChange,
  error,
  exclude,
  autoScan = false,
  scan = scanOnce,
}: Readonly<BarcodeFieldProps>) {
  const fm = useFormatMessage();
  const [open, setOpen] = useState(autoScan);
  const [problem, setProblem] = useState("");
  const [duplicate, setDuplicate] = useState<ItemRow | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  // Duplicate warning while typing (exact barcode, any status).
  useEffect(() => {
    const code = cleanBarcode(value);
    if (code.length < 4) {
      setDuplicate(null);
      return;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      void itemsApi
        .list(org, { q: code, status: "all", limit: 5 })
        .then((result) => {
          if (cancelled || result.status !== 200) return;
          const other = result.body.results.find((r) => r.barcode === code && r.id !== exclude);
          setDuplicate(other ?? null);
        })
        .catch(() => undefined);
    }, DUPLICATE_DEBOUNCE_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [org, value, exclude]);

  // The scanner runs while the dialog is open.
  useEffect(() => {
    if (!open) return;
    const stop = new AbortController();
    setProblem("");
    const start = () => {
      const video = videoRef.current;
      if (!video) {
        if (!stop.signal.aborted) setTimeout(start, 30);
        return;
      }
      scan(video, stop.signal)
        .then((text) => {
          if (stop.signal.aborted || text === null) return;
          onChange(text);
          setOpen(false);
        })
        .catch(() => {
          if (!stop.signal.aborted) setProblem(fm(bcm.noCamera));
        });
    };
    start();
    return () => stop.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one scan per opening
  }, [open]);

  const described =
    [error ? `${id}-error` : "", duplicate ? `${id}-duplicate` : ""].filter(Boolean).join(" ") ||
    undefined;

  return (
    <div className="flex flex-col gap-1" data-barcode-field="">
      <label htmlFor={id} className="text-sm font-semibold text-fg">
        {label}
      </label>
      <div className="flex items-center gap-2">
        <Input
          id={id}
          value={value}
          inputMode="numeric"
          autoComplete="off"
          aria-invalid={error ? true : undefined}
          aria-describedby={described}
          onChange={(event) => onChange(cleanBarcode(event.target.value))}
        />
        <Button type="button" onClick={() => setOpen(true)} data-scan-barcode="">
          {fm(bcm.scan)}
        </Button>
      </div>
      {duplicate ? (
        <p
          id={`${id}-duplicate`}
          className="flex flex-wrap gap-1 text-sm text-fg-warning"
          role="status"
        >
          <span>{fm(bcm.duplicate, { code: duplicate.code, name: duplicate.name })}</span>
          <a href={itemUrl(org, duplicate.id)} className="underline">
            {fm(bcm.open)}
          </a>
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="text-sm text-fg-danger" role="alert">
          {error}
        </p>
      ) : null}
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={fm(bcm.title)}
        description={fm(bcm.body)}
        closeLabel={fm(bcm.close)}
        size="sm"
        footer={
          <Button type="button" onClick={() => setOpen(false)}>
            {fm(bcm.typeInstead)}
          </Button>
        }
      >
        {problem ? (
          <p className="text-sm text-fg-danger" role="alert">
            {problem}
          </p>
        ) : null}
        <video
          ref={videoRef}
          className="aspect-video w-full rounded-md bg-surface-inverse"
          muted
          playsInline
          aria-label={fm(bcm.camera)}
        />
      </Dialog>
    </div>
  );
}
