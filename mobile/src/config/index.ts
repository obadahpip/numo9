// Y-01-T31 (remote config, forced update, kill-switches) and Y-04-T17 (release name) — "@/config".
export { currentReleaseName, PRODUCTION_APP_ID, releaseName } from "./release";
export {
  compareVersions,
  DEFAULT_REMOTE_CONFIG,
  fetchRemoteConfig,
  isFeatureEnabled,
  isUpdateRequired,
  parseRemoteConfig,
  readCachedConfig,
  REMOTE_CONFIG_PATH,
  REMOTE_CONFIG_STORAGE_KEY,
  storeLinks,
  writeCachedConfig,
  type CachedRemoteConfig,
  type FetchRemoteConfigOptions,
  type MobilePlatform,
  type RemoteConfig,
  type RemoteConfigStorage,
  type StoreLinks,
} from "./remoteConfig";
export {
  RemoteConfigProvider,
  runningAppVersion,
  useFeature,
  useRemoteConfig,
  type RemoteConfigContextValue,
  type RemoteConfigProviderProps,
  type RemoteConfigStatus,
} from "./RemoteConfigProvider";
export {
  ForcedUpdateGate,
  ForcedUpdateScreen,
  type ForcedUpdateScreenProps,
} from "./ForcedUpdateScreen";
export {
  FeatureUnavailable,
  withFeature,
  type FeatureUnavailableProps,
  type WithFeatureOptions,
} from "./withFeature";
export { deviceStore, type KeyValueStore } from "./storage";
