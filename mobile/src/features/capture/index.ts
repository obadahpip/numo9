// Y-02-T28…T34: receipt and bill capture — screens for the routes in app/, and the camera and
// image-processing pieces the employee's expense claim reuses (Y-03-T15).
import "./register";

// Screens (routes: /capture tab, /capture-camera, /capture-import, /captures/:id).
export { CaptureTab } from "./CaptureTab";
export { CaptureCameraScreen } from "./CaptureCameraScreen";
export { CaptureImportScreen } from "./CaptureImportScreen";
export { CaptureReviewScreen, captureItemKey } from "./review/CaptureReviewScreen";

// Reusable capture components and processing.
export { CaptureCamera, type CaptureCameraProps, type CapturedPage } from "./camera/CaptureCamera";
export {
  FLASH_ORDER,
  guideCropRect,
  guideRect,
  nextFlash,
  type FlashSetting,
} from "./camera/guide";
export {
  MAX_UPLOAD_BYTES,
  clampRect,
  compressToLimit,
  editActions,
  perceptualHash,
  processImage,
  type CompressOptions,
  type CompressedImage,
  type ImageAction,
  type ImageEdits,
  type ImageOps,
  type ProcessedImage,
  type QuarterTurn,
  type Rect,
  type SourceImage,
} from "./image/processImage";
export { DUPLICATE_DISTANCE, dHash, hammingDistance } from "./image/dhash";
export { decodePngGray, type GrayImage } from "./image/png";
export {
  DUPLICATE_WINDOW_DAYS,
  clearCaptureHistory,
  findDuplicate,
  recordCapture,
  type CaptureRecord,
  type DuplicateMatch,
} from "./history";
export {
  MAX_FILE_BYTES,
  CaptureTooLargeError,
  captureFileName,
  checkDuplicate,
  queueCapture,
  type CaptureFileInput,
  type QueueCaptureInput,
} from "./queueCapture";
export { isReadable, prepareImports, sharedFile } from "./importFiles";
export { useCaptureSubmit, type PendingCapture } from "./useCaptureSubmit";
export {
  DEVICE_CAPTURE_SERVICES,
  PartUploadError,
  captureServices,
  mimeFromName,
  setCaptureServices,
  type CaptureFiles,
  type CaptureServices,
  type PartRange,
  type PickedFile,
} from "./services";
export {
  UPLOAD_SESSIONS_PATH,
  createCaptureUploadHandler,
  type CaptureSource,
  type CaptureUploadPayload,
  type CaptureUploadResult,
} from "./upload/captureUpload";
export { useUploadProgress } from "./upload/progress";
