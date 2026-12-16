// Y-02-T29: the receipt guide of the camera screen and the auto-crop to it.
//
// The preview fills its view ("cover": the camera image is scaled until it covers the view, the
// overflow is cut evenly on both sides). The guide is a portrait rectangle in the view; the photo
// is cropped to the part of the picture that was inside the guide on screen.
//
// True edge detection (finding the paper's corners in the picture) needs a native vision module:
// expo-camera's system document scanner (VisionKit on iOS, ML Kit on Android) provides it where
// the phone has one ("Detect edges" on the camera screen); elsewhere the guide crop applies.
import type { Rect } from "../image/processImage";

export interface Size {
  width: number;
  height: number;
}

/** The guide inside the preview (fractions of the view): wide margin for thumbs and controls. */
export const GUIDE_INSETS = { left: 0.07, right: 0.07, top: 0.1, bottom: 0.24 } as const;

export function guideRect(view: Size): Rect {
  return {
    originX: view.width * GUIDE_INSETS.left,
    originY: view.height * GUIDE_INSETS.top,
    width: view.width * (1 - GUIDE_INSETS.left - GUIDE_INSETS.right),
    height: view.height * (1 - GUIDE_INSETS.top - GUIDE_INSETS.bottom),
  };
}

/**
 * The guide in the picture's pixels. The picture is upright (expo-camera applies the EXIF
 * orientation); a picture in the other orientation than the view is compared turned.
 */
export function guideCropRect(picture: Size, view: Size, guide: Rect = guideRect(view)): Rect {
  if (picture.width <= 0 || picture.height <= 0 || view.width <= 0 || view.height <= 0) {
    return { originX: 0, originY: 0, width: picture.width, height: picture.height };
  }
  const scale = Math.max(view.width / picture.width, view.height / picture.height);
  const shownWidth = picture.width * scale;
  const shownHeight = picture.height * scale;
  const offsetX = (shownWidth - view.width) / 2;
  const offsetY = (shownHeight - view.height) / 2;
  const x0 = Math.max(0, (guide.originX + offsetX) / scale);
  const y0 = Math.max(0, (guide.originY + offsetY) / scale);
  const x1 = Math.min(picture.width, (guide.originX + guide.width + offsetX) / scale);
  const y1 = Math.min(picture.height, (guide.originY + guide.height + offsetY) / scale);
  return {
    originX: Math.round(x0),
    originY: Math.round(y0),
    width: Math.max(1, Math.round(x1 - x0)),
    height: Math.max(1, Math.round(y1 - y0)),
  };
}

export type FlashSetting = "off" | "on" | "auto";
export const FLASH_ORDER: readonly FlashSetting[] = ["off", "on", "auto"];

export function nextFlash(flash: FlashSetting): FlashSetting {
  return FLASH_ORDER[(FLASH_ORDER.indexOf(flash) + 1) % FLASH_ORDER.length]!;
}
