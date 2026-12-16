// Y-02-T28: the Capture hub — reachable in one tap from every owner tab (centre tab), its four
// actions, Import (Files / photos) queueing to the active organisation, and the uploads list with
// progress, "Uploaded — reading" and a failed upload's reason + Try again.
// Driven through the real routes (renderApp) with MSW and in-memory capture services.
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { resetConnectivityForTests } from "@/net";
import {
  clearJobHandlers,
  createSendQueue,
  getSendQueue,
  registerJobHandler,
  setSendQueueForTests,
} from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { usePendingLink } from "@/links";
import { createTestApiClient } from "@/test/api";
import { fakeCaptureServices, resetCaptureServices, uploadServer } from "@/test/capture";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import { setNetworkOnline } from "@/test/net";
import { notificationsMock } from "@/test/push";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

import { clearCaptureHistory } from "../history";
import { captureServices } from "../services";
import { createCaptureUploadHandler, type CaptureUploadPayload } from "../upload/captureUpload";
import { useUploadProgressStore } from "../upload/progress";

jest.setTimeout(30_000);

const birch = organisation();

beforeEach(() => {
  resetMockMMKV();
  resetConnectivityForTests();
  clearJobHandlers();
  clearCaptureHistory();
  setNetworkOnline(true);
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  usePendingLink.setState({ path: null });
  useUploadProgressStore.setState({ byJob: {} });
  notificationsMock().__setPermission({ granted: false, canAskAgain: false, status: "denied" });
  setSendQueueForTests(createSendQueue({ baseDelayMs: 5, maxDelayMs: 20, random: () => 0 }));
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

afterEach(() => {
  setSendQueueForTests(null);
  resetCaptureServices();
});

async function openApp(initialUrl = "/") {
  const { session } = await signedInSession();
  const api = createTestApiClient({ activeOrg: () => useOrgStore.getState().activeOrgId });
  registerJobHandler(
    "capture-upload",
    createCaptureUploadHandler({ api: () => api, services: captureServices }),
  );
  const app = await renderApp({ session, api, initialUrl });
  await waitFor(() => expect(app.getPathname()).toBe("/home"));
  return app;
}

test("the hub is one tap away from every owner tab", async () => {
  fakeCaptureServices();
  const app = await openApp();
  for (const tab of ["tab-home", "tab-sales", "tab-approvals", "tab-more"]) {
    await fireEvent.press(screen.getByTestId(tab));
    await waitFor(() => expect(app.getPathname()).not.toBe("/capture"));
    await fireEvent.press(screen.getByTestId("tab-capture")); // the one tap
    await waitFor(() => expect(app.getPathname()).toBe("/capture"));
    expect(screen.getByTestId("capture-hub")).toBeTruthy();
  }
  expect(screen.getByText("Photo")).toBeTruthy();
  expect(screen.getByText("Import PDF or image")).toBeTruthy();
  expect(screen.getByText("Spend money")).toBeTruthy();
  expect(screen.getByText("Receive money")).toBeTruthy();
  expect(screen.getByTestId("capture-uploads-empty")).toBeTruthy();
});

test.each([
  ["capture-action-photo", "/capture-camera"],
  ["capture-action-spend", "/spend-money"],
  ["capture-action-receive", "/receive-money"],
])("%s opens %s", async (action, route) => {
  fakeCaptureServices();
  const app = await openApp();
  await fireEvent.press(screen.getByTestId("tab-capture"));
  await waitFor(() => expect(app.getPathname()).toBe("/capture"));
  await fireEvent.press(screen.getByTestId(action));
  await waitFor(() => expect(app.getPathname()).toBe(route));
  if (route === "/capture-camera") expect(await screen.findByTestId("capture-camera")).toBeTruthy();
});

test("Import from Files queues PDFs and photos for the active organisation, refuses others", async () => {
  fakeCaptureServices({
    picked: [
      {
        uri: "file:///picked/hydro.pdf",
        name: "hydro.pdf",
        mimeType: "application/pdf",
        size: 900,
      },
      {
        uri: "file:///picked/IMG_0042.HEIC",
        name: "IMG_0042.HEIC",
        mimeType: "image/heic",
        size: 4_000_000,
        width: 4032,
        height: 3024,
      },
      { uri: "file:///picked/bank.csv", name: "bank.csv", mimeType: "text/csv", size: 10 },
    ],
  });
  const api = uploadServer();
  server.use(...api.handlers);
  const app = await openApp();
  await fireEvent.press(screen.getByTestId("tab-capture"));
  await waitFor(() => expect(app.getPathname()).toBe("/capture"));

  await fireEvent.press(await screen.findByTestId("capture-action-import"));
  await fireEvent.press(await screen.findByTestId("capture-import-files"));

  await waitFor(() => expect(getSendQueue().getJobs()).toHaveLength(2));
  const jobs = getSendQueue().getJobs();
  expect(jobs.every((job) => job.orgId === ORG_IDS.birch)).toBe(true);
  const payloads = jobs.map((job) => job.payload as unknown as CaptureUploadPayload);
  expect(payloads.map((p) => [p.name, p.contentType, p.source])).toEqual([
    ["hydro.pdf", "application/pdf", "import"],
    ["IMG_0042.jpg", "image/jpeg", "import"], // HEIC photo → ≤ 2 MB JPEG
  ]);
  expect(payloads[1]!.size).toBeLessThanOrEqual(2 * 1024 * 1024);
  expect(payloads[1]!.hash).toMatch(/^[0-9a-f]{16}$/);
  expect(
    await screen.findByText("bank.csv isn't a PDF or an image and wasn't imported."),
  ).toBeTruthy();
  await waitFor(() => expect(api.created).toHaveLength(2));
  expect([...api.sessions.values()].map((s) => s.org)).toEqual([ORG_IDS.birch, ORG_IDS.birch]);
});

test("uploads list: progress while sending, then 'Uploaded — reading'", async () => {
  const { files } = fakeCaptureServices();
  const api = uploadServer({ partSize: 1000 });
  server.use(...api.handlers);
  // Hold the first part half-way so the progress can be seen.
  let release: (() => void) | null = null;
  const realPut = captureServices().files.putPart.bind(captureServices().files);
  captureServices().files.putPart = async (uri, part, onProgress) => {
    if (part.offset === 0 && !release) {
      onProgress(500);
      await new Promise<void>((resolve) => {
        release = resolve;
      });
    }
    return realPut(uri, part, onProgress);
  };
  const app = await openApp();
  await fireEvent.press(screen.getByTestId("tab-capture"));
  await waitFor(() => expect(app.getPathname()).toBe("/capture"));

  files.set("file:///cache/r.jpg", new Uint8Array(2000).fill(3));
  const { queueCapture } = jest.requireActual<typeof import("../queueCapture")>("../queueCapture");
  let jobId = "";
  await act(async () => {
    jobId = (
      await queueCapture({
        orgId: ORG_IDS.birch,
        file: { uri: "file:///cache/r.jpg", name: "Receipt 1.jpg", mimeType: "image/jpeg" },
        hash: null,
        source: "camera",
      })
    ).id;
  });
  const row = await screen.findByTestId(`capture-upload-${jobId}`);
  await waitFor(() => expect(within(row).getByText("Uploading 25 %")).toBeTruthy());
  const bar = screen.getByTestId(`capture-upload-progress-${jobId}`);
  expect(bar.props.accessibilityValue).toEqual({ min: 0, max: 100, now: 25 });

  await act(async () => (release as unknown as () => void)());
  await waitFor(() => expect(within(row).getByText("Uploaded — reading")).toBeTruthy(), {
    timeout: 5000,
  });
  expect(api.created).toHaveLength(1);
});

test("a failed upload shows the server's reason and Try again sends it again", async () => {
  const { files } = fakeCaptureServices();
  let refuse = true;
  const api = uploadServer({ partSize: 1000 });
  const { http, HttpResponse, apiUrl } =
    jest.requireActual<typeof import("@/test/msw")>("@/test/msw");
  server.use(
    http.post(apiUrl("/api/v1/documents/upload-sessions"), () =>
      refuse
        ? HttpResponse.json(
            { code: "files.type_not_allowed", detail: "This type of file can't be uploaded." },
            { status: 415 },
          )
        : undefined,
    ),
    ...api.handlers,
  );
  const app = await openApp();
  await fireEvent.press(screen.getByTestId("tab-capture"));
  await waitFor(() => expect(app.getPathname()).toBe("/capture"));
  files.set("file:///cache/x.jpg", new Uint8Array(500).fill(1));
  const { queueCapture } = jest.requireActual<typeof import("../queueCapture")>("../queueCapture");
  let jobId = "";
  await act(async () => {
    jobId = (
      await queueCapture({
        orgId: ORG_IDS.birch,
        file: { uri: "file:///cache/x.jpg", name: "Receipt 2.jpg", mimeType: "image/jpeg" },
        hash: null,
        source: "camera",
      })
    ).id;
  });
  const row = await screen.findByTestId(`capture-upload-${jobId}`);
  await waitFor(() => expect(within(row).getByText("Couldn't upload")).toBeTruthy());
  expect(within(row).getByText("This type of file can't be uploaded.")).toBeTruthy();

  refuse = false;
  await fireEvent.press(within(row).getByTestId(`capture-upload-retry-${jobId}`));
  await waitFor(() => expect(within(row).getByText("Uploaded — reading")).toBeTruthy(), {
    timeout: 5000,
  });
  expect(api.created).toHaveLength(1);
});
