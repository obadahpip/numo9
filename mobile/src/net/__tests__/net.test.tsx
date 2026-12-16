// Y-01-T25: online state, the online-only action guard and the ConnectivityGate (ADR-0024).
import NetInfo from "@react-native-community/netinfo";
import { fireEvent, renderHook, screen } from "@testing-library/react-native";
import { Text } from "react-native";

import {
  ConnectivityGate,
  isOnline,
  isOnlineState,
  onReconnect,
  resetConnectivityForTests,
  useOnlineAction,
} from "@/net";
import { createSendQueue, setSendQueueForTests, type SendQueue } from "@/queue";
import { resetMockMMKV } from "@/test/mmkv";
import { goOnline, setNetworkOnline } from "@/test/net";
import { providersWrapper, renderWithProviders } from "@/test/render";
import { Button } from "@/ui";

const ORG = "11111111-1111-4111-8111-111111111111";
let queue: SendQueue;

beforeEach(() => {
  resetMockMMKV();
  resetConnectivityForTests();
  setNetworkOnline(true);
  queue = createSendQueue();
  setSendQueueForTests(queue);
});

afterEach(() => setSendQueueForTests(null));

test("isOnlineState: offline only when NetInfo says so (unknown counts as online)", () => {
  expect(isOnlineState({ isConnected: true, isInternetReachable: true })).toBe(true);
  expect(isOnlineState({ isConnected: null, isInternetReachable: null })).toBe(true);
  expect(isOnlineState({ isConnected: true, isInternetReachable: false })).toBe(false);
  expect(isOnlineState({ isConnected: false, isInternetReachable: null })).toBe(false);
});

test("onReconnect fires on offline → online only", () => {
  const listener = jest.fn();
  onReconnect(listener);
  setNetworkOnline(true);
  expect(listener).not.toHaveBeenCalled();
  setNetworkOnline(false);
  expect(isOnline()).toBe(false);
  setNetworkOnline(true);
  expect(listener).toHaveBeenCalledTimes(1);
});

function ApproveBill({ onApprove }: { onApprove: () => void }) {
  const action = useOnlineAction();
  return (
    <Button
      label="Approve $1,250.00"
      disabledReason={action.disabledReason}
      onPress={action.guard(onApprove)}
      testID="approve"
    />
  );
}

test("Approve button shows 'Needs connection' when offline and nothing runs", async () => {
  const approve = jest.fn();
  await renderWithProviders(<ApproveBill onApprove={approve} />);
  expect(screen.queryByText("Needs connection", { includeHiddenElements: true })).toBeNull();

  await goOnline(false);
  expect(screen.getByText("Needs connection", { includeHiddenElements: true })).toBeTruthy();
  const button = screen.getByTestId("approve");
  expect(button).toBeDisabled();
  expect(button.props.accessibilityHint).toBe("Needs connection");
  await fireEvent.press(button);
  expect(approve).not.toHaveBeenCalled();
  expect(queue.getJobs()).toHaveLength(0); // nothing queued for a ledger action

  await goOnline(true);
  expect(screen.queryByText("Needs connection", { includeHiddenElements: true })).toBeNull();
  await fireEvent.press(screen.getByTestId("approve"));
  expect(approve).toHaveBeenCalledTimes(1);
});

test("Needs connection in fr-CA", async () => {
  setNetworkOnline(false);
  await renderWithProviders(<ApproveBill onApprove={jest.fn()} />, { locale: "fr-CA" });
  expect(screen.getByRole("button", { name: "Approve $1,250.00" }).props.accessibilityHint).toBe(
    "Connexion requise",
  );
  expect(screen.getByText("Connexion requise", { includeHiddenElements: true })).toBeTruthy();
});

test("guard() ignores a press that races the connection drop", async () => {
  const handler = jest.fn();
  const { result } = await renderHook(() => useOnlineAction(), { wrapper: providersWrapper() });
  const pressedBeforeRender = result.current.guard(handler);
  await goOnline(false);
  pressedBeforeRender();
  expect(handler).not.toHaveBeenCalled();
});

test("ConnectivityGate: offline → full-screen offline state with the queue count and Retry", async () => {
  setNetworkOnline(false);
  await queue.enqueue({ type: "capture-upload", orgId: ORG, payload: {} });
  await queue.enqueue({ type: "expense-draft", orgId: ORG, payload: {} });
  await renderWithProviders(
    <ConnectivityGate>
      <Text>Home</Text>
    </ConnectivityGate>,
  );
  expect(screen.queryByText("Home")).toBeNull();
  expect(screen.getByText("You're offline")).toBeTruthy();
  expect(screen.getByTestId("offline-screen-queue")).toHaveTextContent(
    /2 items are waiting to send/,
  );

  // Retry while still offline: asks NetInfo, stays on the offline screen.
  (NetInfo.refresh as jest.Mock).mockClear();
  await fireEvent.press(screen.getByText("Try again"));
  expect(NetInfo.refresh).toHaveBeenCalledTimes(1);
  expect(screen.getByText("You're offline")).toBeTruthy();

  // Retry once the connection is back: the children return.
  (NetInfo.refresh as jest.Mock).mockResolvedValueOnce({
    type: "wifi",
    isConnected: true,
    isInternetReachable: true,
    details: null,
  });
  await fireEvent.press(screen.getByText("Try again"));
  expect(screen.getByText("Home")).toBeTruthy();
});

test("ConnectivityGate: online → children; going offline swaps to the offline screen", async () => {
  await renderWithProviders(
    <ConnectivityGate>
      <Text>Home</Text>
    </ConnectivityGate>,
  );
  expect(screen.getByText("Home")).toBeTruthy();
  await goOnline(false);
  expect(screen.getByText("You're offline")).toBeTruthy();
  expect(screen.getByTestId("offline-screen-queue")).toHaveTextContent(/Nothing is waiting/);
  await goOnline(true);
  expect(screen.getByText("Home")).toBeTruthy();
});
