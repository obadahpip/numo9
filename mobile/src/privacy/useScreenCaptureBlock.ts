/**
 * Y-01-T29: block screenshots and screen recording while a sensitive screen (SIN, bank account,
 * pay stub, T4 slip) is mounted — Android FLAG_SECURE (also blanks the recents preview), iOS
 * screen-capture protection. Each screen holds its own key, so leaving one sensitive screen for
 * another keeps the block on.
 *
 *   function PayStubScreen() { useScreenCaptureBlock(); … }
 */
import * as ScreenCapture from "expo-screen-capture";
import { useEffect, useId } from "react";

export function useScreenCaptureBlock(enabled = true): void {
  const key = `numo9-sensitive-${useId()}`;
  useEffect(() => {
    if (!enabled) return;
    void ScreenCapture.preventScreenCaptureAsync(key).catch(() => undefined);
    return () => void ScreenCapture.allowScreenCaptureAsync(key).catch(() => undefined);
  }, [enabled, key]);
}
