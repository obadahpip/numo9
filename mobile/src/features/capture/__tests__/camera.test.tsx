// Y-02-T29: the receipt camera (guide crop, flash, rotate, multi-page → PDF, duplicate
// warning, permission asked / refused with the Settings link, the system edge scanner) and files
// handed over by other apps (/capture-import). Real routes (renderApp), expo-camera mocked
// (src/test/setup/50-capture.ts), in-memory capture services. The real camera, the system
// scanner and "Open in Numo9" from another app need a device.
import { fireEvent, screen, waitFor } from "@testing-library/react-native";
import { Image } from "react-native";

import { usePendingLink } from "@/links";
import { resetConnectivityForTests } from "@/net";
import { clearJobHandlers, createSendQueue, getSendQueue, setSendQueueForTests } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  cameraMock,
  fakeCaptureServices,
  pngBytes,
  receiptPattern,
  resetCaptureServices,
} from "@/test/capture";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import { setNetworkOnline } from "@/test/net";
import { notificationsMock } from "@/test/push";
import { renderWithProviders } from "@/test/render";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";
import { SnackbarProvider } from "@/ui";

import { CaptureCamera } from "../camera/CaptureCamera";
import { guideCropRect, guideRect } from "../camera/guide";
import { captureServices } from "../services";
import { clearCaptureHistory, recordCapture } from "../history";
import { dHash } from "../image/dhash";
import { decodePngGray } from "../image/png";
import type { CaptureUploadPayload } from "../upload/captureUpload";

jest.setTimeout(30_000);

const birch = organisation();
const NOW = Date.UTC(2026, 11, 16, 15, 42);
const VIEW = { width: 390, height: 640 };

beforeEach(() => {
  resetMockMMKV();
  resetConnectivityForTests();
  clearJobHandlers(); // nothing is sent: the jobs stay in the queue to be inspected
  clearCaptureHistory();
  setNetworkOnline(true);
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  usePendingLink.setState({ path: null });
  notificationsMock().__setPermission({ granted: false, canAskAgain: false, status: "denied" });
  setSendQueueForTests(createSendQueue());
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

afterEach(() => {
  setSendQueueForTests(null);
  resetCaptureServices();
});

const payloads = () =>
  getSendQueue()
    .getJobs()
    .map((job) => job.payload as unknown as CaptureUploadPayload);

async function openCamera() {
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/" });
  await waitFor(() => expect(app.getPathname()).toBe("/home"), { timeout: 10_000 });
  await fireEvent.press(screen.getByTestId("tab-capture"));
  await fireEvent.press(await screen.findByTestId("capture-action-photo"));
  await waitFor(() => expect(app.getPathname()).toBe("/capture-camera"));
  await fireEvent.layout(await screen.findByTestId("capture-camera-frame"), {
    x: 0,
    y: 0,
    ...VIEW,
  });
  return app;
}

test("shutter: the photo is cropped to the guide, compressed, queued for the organisation", async () => {
  const fake = fakeCaptureServices({ now: () => NOW });
  const renders = jest.spyOn(fake.services.image, "render");
  const app = await openCamera();
  expect(
    await screen.findByTestId("capture-camera-guide", { includeHiddenElements: true }),
  ).toBeTruthy();

  await fireEvent.press(screen.getByTestId("capture-camera-shutter"));
  expect(await screen.findByTestId("capture-camera-review")).toBeTruthy();
  const crop = guideCropRect({ width: 3000, height: 4000 }, VIEW, guideRect(VIEW));
  expect(renders.mock.calls[0]![1][0]).toEqual({ crop });
  expect(crop.width).toBeLessThan(3000); // cut to the guide, not the whole photo
  expect(screen.getByText("1 page")).toBeTruthy();

  await fireEvent.press(screen.getByTestId("capture-camera-use"));
  await waitFor(() => expect(app.getPathname()).toBe("/capture"));
  const [payload] = payloads();
  expect(payload).toMatchObject({ contentType: "image/jpeg", pages: 1, source: "camera" });
  expect(payload!.name).toMatch(/^Receipt 2026-12-16 \d\d\.42\.00\.jpg$/);
  expect(payload!.size).toBeLessThanOrEqual(2 * 1024 * 1024);
  expect(payload!.hash).toBe(dHash(decodePngGray(pngBytes(9, 8, receiptPattern(1)))));
  expect(getSendQueue().getJobs()[0]!.orgId).toBe(ORG_IDS.birch);
  expect(
    await screen.findByText(
      "Receipt queued for Birch Garage. We'll tell you when it's ready to review.",
    ),
  ).toBeTruthy();
});

test("flash cycles off → on → auto; rotate and whole-photo re-make the page", async () => {
  const fake = fakeCaptureServices();
  const renders = jest.spyOn(fake.services.image, "render");
  await openCamera();
  expect(cameraMock().lastProps?.flash).toBe("off");
  expect(screen.getByText("Flash off")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("capture-camera-flash"));
  await waitFor(() => expect(cameraMock().lastProps?.flash).toBe("on"));
  expect(screen.getByText("Flash on")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("capture-camera-flash"));
  await waitFor(() => expect(cameraMock().lastProps?.flash).toBe("auto"));

  await fireEvent.press(screen.getByTestId("capture-camera-shutter"));
  await screen.findByTestId("capture-camera-review");
  renders.mockClear();
  await fireEvent.press(screen.getByTestId("capture-camera-rotate"));
  await waitFor(() => expect(renders).toHaveBeenCalled());
  expect(renders.mock.calls[0]![1].slice(0, 2)).toEqual([
    { crop: expect.any(Object) },
    { rotate: 90 },
  ]);
  renders.mockClear();
  await fireEvent.press(await screen.findByText("Use whole photo"));
  await waitFor(() => expect(renders).toHaveBeenCalled());
  expect(renders.mock.calls[0]![1][0]).toEqual({ rotate: 90 });
  expect(await screen.findByText("Crop to frame")).toBeTruthy();
});

test("several pages become one PDF (one receipt, one document)", async () => {
  const fake = fakeCaptureServices({ now: () => NOW });
  const app = await openCamera();
  await fireEvent.press(screen.getByTestId("capture-camera-shutter"));
  await fireEvent.press(await screen.findByTestId("capture-camera-add-page"));
  await fireEvent.press(await screen.findByTestId("capture-camera-shutter"));
  expect(await screen.findByText("2 pages")).toBeTruthy();
  await fireEvent.press(screen.getByText("Use 2 pages"));
  await waitFor(() => expect(app.getPathname()).toBe("/capture"));
  expect(fake.services.pagesToPdf).toHaveBeenCalledWith(
    expect.arrayContaining([expect.objectContaining({ hash: expect.any(String) })]),
  );
  expect(payloads()).toEqual([
    expect.objectContaining({ contentType: "application/pdf", pages: 2 }),
  ]);
  expect(payloads()[0]!.name).toMatch(/\.pdf$/);
});

test("the same receipt twice warns; Cancel keeps it off the queue, Upload anyway queues it", async () => {
  fakeCaptureServices({ now: () => NOW });
  const hash = dHash(decodePngGray(pngBytes(9, 8, receiptPattern(1))));
  recordCapture({ orgId: ORG_IDS.birch, hash, capturedAt: NOW - 2 * 86_400_000 }, NOW);
  await openCamera();
  await fireEvent.press(screen.getByTestId("capture-camera-shutter"));
  await fireEvent.press(await screen.findByTestId("capture-camera-use"));
  expect(await screen.findByText("This receipt looks familiar")).toBeTruthy();
  await fireEvent.press(screen.getByText("Cancel"));
  expect(await screen.findByText("Not uploaded.")).toBeTruthy();
  expect(payloads()).toHaveLength(0);

  const app2 = await openCamera();
  await fireEvent.press(screen.getByTestId("capture-camera-shutter"));
  await fireEvent.press(await screen.findByTestId("capture-camera-use"));
  await fireEvent.press(await screen.findByText("Upload anyway"));
  await waitFor(() => expect(payloads()).toHaveLength(1));
  await waitFor(() => expect(app2.getPathname()).toBe("/capture"));
});

test("permission refused for good: the reason and a link to Settings", async () => {
  const fake = fakeCaptureServices();
  cameraMock().permission = {
    granted: false,
    canAskAgain: false,
    status: "denied",
    expires: "never",
  };
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/" });
  await waitFor(() => expect(app.getPathname()).toBe("/home"), { timeout: 10_000 });
  await fireEvent.press(screen.getByTestId("tab-capture"));
  await fireEvent.press(await screen.findByTestId("capture-action-photo"));
  expect(
    await screen.findByText(
      "Numo9 needs camera access to photograph receipts. Turn it on in Settings › Numo9 › Camera.",
    ),
  ).toBeTruthy();
  await fireEvent.press(screen.getByText("Open Settings"));
  expect(fake.services.openSettings).toHaveBeenCalledTimes(1);
  await fireEvent.press(screen.getByText("Import a file instead"));
  await waitFor(() => expect(app.getPathname()).toBe("/capture"));
});

test("permission not asked yet: asked on the camera screen, then the camera opens", async () => {
  fakeCaptureServices();
  const camera = cameraMock();
  camera.permission = {
    granted: false,
    canAskAgain: true,
    status: "undetermined",
    expires: "never",
  };
  camera.requestPermission.mockImplementation(async () => {
    camera.permission = { granted: true, canAskAgain: true, status: "granted", expires: "never" };
    return camera.permission;
  });
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/" });
  await waitFor(() => expect(app.getPathname()).toBe("/home"), { timeout: 10_000 });
  await fireEvent.press(screen.getByTestId("tab-capture"));
  await fireEvent.press(await screen.findByTestId("capture-action-photo"));
  await fireEvent.press(await screen.findByText("Allow camera"));
  expect(await screen.findByTestId("capture-camera-shutter")).toBeTruthy();
  expect(camera.requestPermission).toHaveBeenCalledTimes(1);
});

test("Detect edges: the system scanner's pages are processed without another crop", async () => {
  const fake = fakeCaptureServices();
  captureServices().scanner = {
    available: true,
    scan: async () => ["file:///scanner/p1.jpg", "file:///scanner/p2.jpg"],
  };
  const renders = jest.spyOn(fake.services.image, "render");
  const getSize = jest.spyOn(Image, "getSize") as unknown as jest.SpyInstance<
    Promise<{ width: number; height: number }>,
    [string]
  >;
  getSize.mockResolvedValue({ width: 2480, height: 3508 });
  await openCamera();
  await fireEvent.press(screen.getByTestId("capture-camera-scan"));
  expect(await screen.findByText("2 pages")).toBeTruthy();
  const jpegRenders = renders.mock.calls.filter((call) => call[2].format === "jpeg");
  expect(jpegRenders.every((call) => !call[1].some((a) => "crop" in a))).toBe(true);
  getSize.mockRestore();
});

test("fr-CA: the refused-permission state in Canadian French", async () => {
  fakeCaptureServices();
  cameraMock().permission = {
    granted: false,
    canAskAgain: false,
    status: "denied",
    expires: "never",
  };
  await renderWithProviders(<CaptureCamera onDone={jest.fn()} onCancel={jest.fn()} />, {
    locale: "fr-CA",
    wrappers: [SnackbarProvider],
  });
  expect(
    await screen.findByText(
      "Numo9 a besoin de l’appareil photo pour photographier les reçus. Activez-le dans Réglages › Numo9 › Appareil photo.",
    ),
  ).toBeTruthy();
  expect(screen.getByText("Ouvrir les réglages")).toBeTruthy();
  expect(screen.getByText("L’accès à l’appareil photo est désactivé")).toBeTruthy();
});
