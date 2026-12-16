// Y-02-T33: registered when the capture feature is imported (the routes in app/ import it at
// start): the send-queue sender of "capture-upload", and the sign-out clean-up of what capture
// keeps on the phone (kept files, the duplicate guard's hashes).
import { registerSignOutHook } from "@/auth";
import { registerJobHandler } from "@/queue";
import { appApiClient } from "@/shell/api";

import { clearCaptureHistory } from "./history";
import { captureServices } from "./services";
import { createCaptureUploadHandler } from "./upload/captureUpload";

let registered = false;

export function registerCaptureFeature(): void {
  if (registered) return;
  registered = true;
  registerJobHandler(
    "capture-upload",
    createCaptureUploadHandler({ api: appApiClient, services: captureServices }),
  );
  registerSignOutHook(() => {
    clearCaptureHistory();
    captureServices().files.purge();
  });
}

registerCaptureFeature();
