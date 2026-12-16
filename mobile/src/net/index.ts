// Y-01-T25: connectivity — import from "@/net".
export {
  checkConnection,
  isOnline,
  isOnlineState,
  onReconnect,
  resetConnectivityForTests,
  startConnectivity,
  subscribeOnline,
  useOnline,
} from "./connectivity";
export { useOnlineAction, type OnlineAction } from "./useOnlineAction";
export { ConnectivityGate, type ConnectivityGateProps } from "./ConnectivityGate";
