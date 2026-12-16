// Y-01-T25: drive the NetInfo mock (src/test/setup/21-data-layer.ts).
import { act } from "@testing-library/react-native";

interface NetInfoMock {
  __setState(state: { isConnected?: boolean | null; isInternetReachable?: boolean | null }): void;
}

const netInfo = () => jest.requireMock<NetInfoMock>("@react-native-community/netinfo");

/** Switch the phone online / offline and notify listeners (no act()). */
export function setNetworkOnline(online: boolean): void {
  netInfo().__setState({ isConnected: online, isInternetReachable: online });
}

/** setNetworkOnline inside act() (rendered components update). */
export async function goOnline(online: boolean): Promise<void> {
  await act(async () => {
    setNetworkOnline(online);
  });
}
