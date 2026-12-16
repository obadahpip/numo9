// Y-02-T29: expo-camera in Jest — a CameraView that renders a plain view and answers
// takePictureAsync() with the picture the test sets, and a permission hook the test controls
// (`cameraMock()` in src/test/capture.ts). The real module needs the native camera.
jest.mock("expo-camera", () => {
  const React = jest.requireActual<typeof import("react")>("react");
  const { View } = jest.requireActual<typeof import("react-native")>("react-native");
  type MockPermission = { granted: boolean; canAskAgain: boolean; status: string; expires: string };
  type MockPicture = { uri: string; width: number; height: number };
  const state: {
    permission: MockPermission | null;
    requestPermission: jest.Mock<Promise<MockPermission | null>, []>;
    takePicture: jest.Mock<Promise<MockPicture>, [unknown?]>;
    lastProps: Record<string, unknown> | null;
    scannerAvailable: boolean;
    scan: jest.Mock<Promise<{ pages: string[] } | null>, []>;
  } = {
    permission: {
      granted: true,
      canAskAgain: true,
      status: "granted",
      expires: "never",
    },
    requestPermission: jest.fn(async () => state.permission),
    takePicture: jest.fn(async (_options?: unknown) => ({
      uri: "file:///camera/photo-1.jpg",
      width: 3000,
      height: 4000,
    })),
    lastProps: null,
    scannerAvailable: false,
    scan: jest.fn(async () => null),
  };
  const CameraView = React.forwardRef<unknown, Record<string, unknown>>(
    function CameraView(props, ref) {
      state.lastProps = props;
      React.useImperativeHandle(ref, () => ({
        takePictureAsync: (options?: unknown) => state.takePicture(options),
      }));
      return React.createElement(View, { testID: props.testID as string });
    },
  );
  Object.defineProperty(CameraView, "isDocumentScannerAvailable", {
    get: () => state.scannerAvailable,
  });
  Object.assign(CameraView, { scanDocumentAsync: () => state.scan() });
  const useCameraPermissions = () => {
    const [, rerender] = React.useState(0);
    return [
      state.permission,
      async () => {
        const answer = await state.requestPermission();
        rerender((n) => n + 1);
        return answer;
      },
      async () => state.permission,
    ] as const;
  };
  return { __camera: state, CameraView, useCameraPermissions };
});

beforeEach(() => {
  const { __camera: state } = jest.requireMock<{
    __camera: {
      permission: unknown;
      scannerAvailable: boolean;
      lastProps: unknown;
      takePicture: jest.Mock;
      scan: jest.Mock;
      requestPermission: jest.Mock;
    };
  }>("expo-camera");
  state.permission = { granted: true, canAskAgain: true, status: "granted", expires: "never" };
  state.scannerAvailable = false;
  state.lastProps = null;
  state.takePicture.mockClear();
  state.scan.mockClear();
  state.requestPermission.mockClear();
});
