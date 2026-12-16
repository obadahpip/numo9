// Y-03-T15 × Y-02-T29 — the employee's receipt photo goes through the SHARED capture pieces by
// default: "Take photo" opens the owner capture's CaptureCamera (guide, crop, one page) in a
// modal, "Choose photo" the capture's photo picker; both are processed by processImage (≤ 2 MB
// JPEG) and kept in the capture folder.
import { fireEvent, screen, waitFor } from "@testing-library/react-native";

import { fakeCaptureServices, resetCaptureServices } from "@/test/capture";
import { renderWithProviders } from "@/test/render";

import { ReceiptPhotoField, receiptCapture, sharedReceiptCapture, type ReceiptPhoto } from "..";

jest.setTimeout(30_000);

afterEach(() => resetCaptureServices());

const VIEW = { width: 390, height: 640 };

async function renderField() {
  const onChange = jest.fn<void, [ReceiptPhoto | null]>();
  await renderWithProviders(
    <ReceiptPhotoField value={null} onChange={onChange} testID="receipt" />,
  );
  return onChange;
}

test("the default receipt capture is the shared one", () => {
  expect(receiptCapture()).toBe(sharedReceiptCapture);
});

test("Take photo: the shared CaptureCamera, cropped and ≤ 2 MB, kept in the capture folder", async () => {
  const fake = fakeCaptureServices();
  const renders = jest.spyOn(fake.services.image, "render");
  const onChange = await renderField();
  expect(screen.queryByTestId("claim-camera-frame")).toBeNull();
  await fireEvent.press(screen.getByTestId("receipt-camera"));
  await fireEvent.layout(await screen.findByTestId("claim-camera-frame"), {
    x: 0,
    y: 0,
    ...VIEW,
  });
  await fireEvent.press(screen.getByTestId("claim-camera-shutter"));
  expect(await screen.findByTestId("claim-camera-review")).toBeTruthy();
  expect(renders.mock.calls[0]![1][0]).toHaveProperty("crop"); // cut to the receipt guide
  expect(screen.queryByTestId("claim-camera-add-page")).toBeNull(); // one page per receipt
  await fireEvent.press(screen.getByTestId("claim-camera-use"));
  await waitFor(() => expect(onChange).toHaveBeenCalledTimes(1));
  const photo = onChange.mock.calls[0]![0]!;
  expect(photo).toMatchObject({ id: null, mimeType: "image/jpeg" });
  expect(photo.name).toMatch(/^receipt-\d+\.jpg$/);
  expect(photo.uri).toContain("/documents/captures/");
  expect(photo.size).toBeLessThanOrEqual(2 * 1024 * 1024);
  await waitFor(() => expect(screen.queryByTestId("claim-camera-frame")).toBeNull());
});

test("closing the camera leaves the field empty", async () => {
  fakeCaptureServices();
  const onChange = await renderField();
  await fireEvent.press(screen.getByTestId("receipt-camera"));
  await fireEvent.layout(await screen.findByTestId("claim-camera-frame"), {
    x: 0,
    y: 0,
    ...VIEW,
  });
  await fireEvent.press(screen.getByTestId("claim-camera-close"));
  await waitFor(() => expect(screen.queryByTestId("claim-camera-frame")).toBeNull());
  expect(onChange).not.toHaveBeenCalled();
  expect(screen.queryByTestId("receipt-error")).toBeNull();
});

test("Choose photo: the capture's picker, processed by processImage", async () => {
  const fake = fakeCaptureServices({
    photos: [
      {
        uri: "file:///photos/IMG_1.jpg",
        name: "IMG_1.jpg",
        mimeType: "image/jpeg",
        size: 6_000_000,
        width: 3000,
        height: 4000,
      },
    ],
  });
  const renders = jest.spyOn(fake.services.image, "render");
  const onChange = await renderField();
  await fireEvent.press(screen.getByTestId("receipt-library"));
  await waitFor(() => expect(onChange).toHaveBeenCalledTimes(1));
  expect(renders).toHaveBeenCalled();
  expect(renders.mock.calls[0]![0]).toBe("file:///photos/IMG_1.jpg");
  const photo = onChange.mock.calls[0]![0]!;
  expect(photo.uri).toContain("/documents/captures/");
  expect(photo.size).toBeLessThanOrEqual(2 * 1024 * 1024);
});

test("Choose photo cancelled: nothing changes", async () => {
  fakeCaptureServices({ photos: undefined });
  const onChange = await renderField();
  await fireEvent.press(screen.getByTestId("receipt-library"));
  await new Promise((resolve) => setTimeout(resolve, 50));
  expect(onChange).not.toHaveBeenCalled();
});
