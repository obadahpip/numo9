// Y-02-T31: files handed over by other apps (/capture-import, "Open in Numo9" / "Open with") and
// the app config that declares them (document types, intent filter, purpose strings). Real routes
// (renderApp), in-memory capture services. "Open in Numo9" from a real app needs a device.
import { fireEvent, screen, waitFor } from "@testing-library/react-native";

import { usePendingLink, redirectLink } from "@/links";
import { resetConnectivityForTests } from "@/net";
import { clearJobHandlers, createSendQueue, getSendQueue, setSendQueueForTests } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { fakeCaptureServices, resetCaptureServices } from "@/test/capture";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import { setNetworkOnline } from "@/test/net";
import { notificationsMock } from "@/test/push";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

import buildConfig, {
  CAMERA_PURPOSE,
  DOCUMENT_TYPES,
  OPEN_WITH_INTENT_FILTER,
} from "../../../../app.config";
import { clearCaptureHistory } from "../history";
import type { CaptureUploadPayload } from "../upload/captureUpload";

jest.setTimeout(30_000);

const birch = organisation();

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

test("'Open in Numo9' (iOS file URL): one tap queues the PDF for the active organisation", async () => {
  fakeCaptureServices();
  const url =
    "file:///private/var/mobile/Containers/Data/Application/X/Documents/Inbox/Hydro%20bill.pdf";
  expect(redirectLink(url)).toBe("/");
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/" });
  await waitFor(() => expect(app.getPathname()).toBe("/capture-import"));
  expect(screen.getByText("Hydro bill.pdf")).toBeTruthy();
  await fireEvent.press(screen.getByText("Upload to Birch Garage"));
  await waitFor(() => expect(app.getPathname()).toBe("/capture"));
  expect(payloads()).toEqual([
    expect.objectContaining({
      name: "Hydro bill.pdf",
      contentType: "application/pdf",
      source: "share",
    }),
  ]);
  expect(getSendQueue().getJobs()[0]!.orgId).toBe(ORG_IDS.birch);
  expect(usePendingLink.getState().path).toBeNull();
});

test("Android 'Open with' (content:// URI): the type the system knows names the file", async () => {
  const uri = "content://com.android.providers.downloads.documents/document/1042";
  fakeCaptureServices({ describe: { [uri]: { name: "statement", mimeType: "application/pdf" } } });
  redirectLink(uri);
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/" });
  await waitFor(() => expect(app.getPathname()).toBe("/capture-import"));
  await fireEvent.press(await screen.findByText("Upload to Birch Garage"));
  await waitFor(() => expect(payloads()).toHaveLength(1));
  expect(payloads()[0]).toMatchObject({ name: "statement.pdf", contentType: "application/pdf" });
});

test("a file that isn't a PDF or an image is refused", async () => {
  fakeCaptureServices();
  redirectLink("file:///Inbox/archive.zip");
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: "/" });
  expect(await screen.findByText("Numo9 can't read this file")).toBeTruthy();
  expect(payloads()).toHaveLength(0);
});

test("app config: camera / photos purposes, iOS document types, Android 'Open with'", () => {
  const cfg = buildConfig({ config: {} } as Parameters<typeof buildConfig>[0]);
  const camera = (cfg.plugins ?? []).find((p) => Array.isArray(p) && p[0] === "expo-camera");
  expect(camera).toEqual([
    "expo-camera",
    expect.objectContaining({ cameraPermission: CAMERA_PURPOSE, microphonePermission: false }),
  ]);
  expect(cfg.ios?.infoPlist?.CFBundleDocumentTypes).toEqual(DOCUMENT_TYPES);
  expect(cfg.android?.intentFilters).toContainEqual(OPEN_WITH_INTENT_FILTER);
  expect(JSON.stringify(cfg.android?.intentFilters)).not.toContain('"SEND"');
});
