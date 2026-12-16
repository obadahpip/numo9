// Y-01-T19: biometric unlock (expo-local-authentication + expo-secure-store).
//
// Enrolment writes a random marker into the keychain item `numo9.auth.biometricMarker` with
// `requireAuthentication: true`. expo-secure-store protects it with
//   iOS      kSecAccessControlBiometryCurrentSet — the item becomes unreadable as soon as a
//            fingerprint / face is added or removed;
//   Android  a Keystore key that requires user authentication and is invalidated by a new
//            biometric enrolment (KeyPermanentlyInvalidatedException → the read returns null).
// Unlocking = reading that item (the OS shows the biometric prompt). A read that returns nothing
// while unlock is enabled means the biometric set changed → biometric unlock is switched off and
// the password is required (UX: "new fingerprint forces password").
//
// Where the keychain cannot tell (a device whose Keystore keys survive a new enrolment), the
// enrolled level / sensor types recorded at enrolment are compared too
// (`biometricSetChanged`): a removed enrolment, a different security level or sensor type
// also forces the password. Adding a second fingerprint of the same kind is only detected by
// the keychain invalidation above.
import * as LocalAuthentication from "expo-local-authentication";
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

export const MARKER_KEY = "numo9.auth.biometricMarker";

export interface BiometricEnvironment {
  hasHardware: boolean;
  isEnrolled: boolean;
  /** LocalAuthentication.SecurityLevel. */
  level: number;
  /** LocalAuthentication.AuthenticationType values, sorted. */
  types: number[];
}

/** What enrolment recorded (stored as JSON in the keychain, KEYS.biometric). */
export interface BiometricSnapshot {
  marker: string;
  level: number;
  types: number[];
}

export type MarkerRead =
  { ok: true; value: string | null } | { ok: false; error: BiometricFailure };

export type BiometricFailure = "cancelled" | "lockout" | "failed" | "unavailable";

export interface Biometrics {
  environment(): Promise<BiometricEnvironment>;
  /** Write the marker behind the current biometric set (may show the prompt on Android). */
  writeMarker(
    marker: string,
    prompt: string,
  ): Promise<{ ok: true } | { ok: false; error: BiometricFailure }>;
  /** Read it back: shows the biometric prompt. */
  readMarker(prompt: string): Promise<MarkerRead>;
  deleteMarker(): Promise<void>;
  /** The OS prompt with the device passcode allowed (no keychain item involved). */
  confirmWithDevicePasscode(
    prompt: string,
    cancelLabel: string,
  ): Promise<{ ok: true } | { ok: false; error: BiometricFailure }>;
  /** Confirm with the biometric only (iOS enrolment: the keychain write itself does not prompt). */
  confirm(
    prompt: string,
    cancelLabel: string,
  ): Promise<{ ok: true } | { ok: false; error: BiometricFailure }>;
}

/** How the phone's biometric is called in the texts (`mobileAuth.biometric.method`). */
export type BiometricMethod = "faceId" | "touchId" | "face" | "fingerprint" | "other";

export function biometricMethod(
  env: Pick<BiometricEnvironment, "types"> | null,
  os: string = Platform.OS,
): BiometricMethod {
  const types = env?.types ?? [];
  const face = types.includes(LocalAuthentication.AuthenticationType.FACIAL_RECOGNITION);
  const finger = types.includes(LocalAuthentication.AuthenticationType.FINGERPRINT);
  if (os === "ios") return face ? "faceId" : finger ? "touchId" : "other";
  // Android phones often have both: the fingerprint is the strong (class 3) one.
  return finger ? "fingerprint" : face ? "face" : "other";
}

/** Biometric unlock can be offered: a sensor with at least one enrolled face / finger. */
export function canOfferBiometrics(env: BiometricEnvironment): boolean {
  return (
    env.hasHardware &&
    env.isEnrolled &&
    env.level >= LocalAuthentication.SecurityLevel.BIOMETRIC_WEAK
  );
}

/** The enrolled biometrics are no longer the ones unlock was set up with (detectable part). */
export function biometricSetChanged(
  snapshot: BiometricSnapshot,
  env: BiometricEnvironment,
): boolean {
  if (!env.hasHardware || !env.isEnrolled) return true;
  if (env.level !== snapshot.level) return true;
  const a = [...snapshot.types].sort();
  const b = [...env.types].sort();
  return a.length !== b.length || a.some((type, i) => type !== b[i]);
}

export type UnlockDecision = "unlocked" | "invalidated" | BiometricFailure;

/** The outcome of a biometric unlock from the marker read (the invalidation rule). */
export function decideBiometricUnlock(
  snapshot: BiometricSnapshot,
  read: MarkerRead,
): UnlockDecision {
  if (!read.ok) return read.error;
  // Unreadable item (biometric set changed, keychain reset) or a different marker: password.
  return read.value !== null && read.value === snapshot.marker ? "unlocked" : "invalidated";
}

export function parseSnapshot(value: string | null): BiometricSnapshot | null {
  if (value === null) return null;
  try {
    const data = JSON.parse(value) as Partial<BiometricSnapshot>;
    if (
      typeof data.marker !== "string" ||
      typeof data.level !== "number" ||
      !Array.isArray(data.types)
    ) {
      return null;
    }
    return {
      marker: data.marker,
      level: data.level,
      types: data.types.filter((t) => typeof t === "number"),
    };
  } catch {
    return null;
  }
}

function failure(error: string | undefined): BiometricFailure {
  switch (error) {
    case "user_cancel":
    case "system_cancel":
    case "app_cancel":
    case "user_fallback":
      return "cancelled";
    case "lockout":
      return "lockout";
    case "not_enrolled":
    case "not_available":
    case "passcode_not_set":
      return "unavailable";
    default:
      return "failed";
  }
}

/** Errors of an auth-protected keychain read are native strings: classify the common ones. */
function keychainFailure(error: unknown): BiometricFailure {
  const message = error instanceof Error ? error.message.toLowerCase() : "";
  if (message.includes("cancel")) return "cancelled";
  if (message.includes("lockout") || message.includes("too many")) return "lockout";
  if (message.includes("not available") || message.includes("not enrolled")) return "unavailable";
  return "failed";
}

const AUTH_OPTIONS = (prompt: string): SecureStore.SecureStoreOptions => ({
  requireAuthentication: true,
  authenticationPrompt: prompt,
  keychainAccessible: SecureStore.WHEN_PASSCODE_SET_THIS_DEVICE_ONLY,
});

export const expoBiometrics: Biometrics = {
  async environment() {
    const [hasHardware, isEnrolled, level, types] = await Promise.all([
      LocalAuthentication.hasHardwareAsync(),
      LocalAuthentication.isEnrolledAsync(),
      LocalAuthentication.getEnrolledLevelAsync(),
      LocalAuthentication.supportedAuthenticationTypesAsync(),
    ]);
    return { hasHardware, isEnrolled, level, types: [...types].sort() };
  },
  async writeMarker(marker, prompt) {
    try {
      await SecureStore.setItemAsync(MARKER_KEY, marker, AUTH_OPTIONS(prompt));
      return { ok: true };
    } catch (error) {
      return { ok: false, error: keychainFailure(error) };
    }
  },
  async readMarker(prompt) {
    try {
      return { ok: true, value: await SecureStore.getItemAsync(MARKER_KEY, AUTH_OPTIONS(prompt)) };
    } catch (error) {
      return { ok: false, error: keychainFailure(error) };
    }
  },
  async deleteMarker() {
    try {
      await SecureStore.deleteItemAsync(MARKER_KEY, AUTH_OPTIONS(""));
    } catch {
      // Nothing to delete, or the key is already invalidated: either way it is gone.
    }
  },
  async confirmWithDevicePasscode(prompt, cancelLabel) {
    const result = await LocalAuthentication.authenticateAsync({
      promptMessage: prompt,
      cancelLabel,
      disableDeviceFallback: false,
    });
    return result.success ? { ok: true } : { ok: false, error: failure(result.error) };
  },
  async confirm(prompt, cancelLabel) {
    // Android: writing the marker shows the biometric prompt itself — no second prompt.
    if (Platform.OS === "android") return { ok: true };
    const result = await LocalAuthentication.authenticateAsync({
      promptMessage: prompt,
      cancelLabel,
      disableDeviceFallback: true,
    });
    return result.success ? { ok: true } : { ok: false, error: failure(result.error) };
  },
};
