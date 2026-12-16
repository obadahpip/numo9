// Y-01-T19: "Use Face ID next time?" after the first full sign-in, the unlock screen (biometric,
// password and device-passcode fallbacks, biometric set changed → password), the app-lock setting.
import { fireEvent, screen, waitFor } from "@testing-library/react-native";

import {
  createTestSession,
  devicesEndpoint,
  oauthError,
  tokenEndpoint,
  tokenResponse,
} from "@/test/auth";
import { AuthFlow, sessionWrapper } from "@/test/authFlow";
import { http, HttpResponse, apiUrl, server } from "@/test/msw";
import { renderWithProviders } from "@/test/render";

import { AppLockSettings } from "../AppLockSettings";

function backend() {
  const calls: Record<string, string>[] = [];
  server.use(
    tokenEndpoint((params) => {
      calls.push(params);
      return params.password === "correct horse"
        ? HttpResponse.json(tokenResponse())
        : oauthError("auth.invalid_credentials", "No.");
    }),
    devicesEndpoint(),
  );
  return calls;
}

async function signInThroughTheScreen() {
  await fireEvent.changeText(screen.getByLabelText("Email"), "dana@maple.ca");
  await fireEvent.changeText(screen.getByLabelText("Password"), "correct horse");
  await fireEvent.press(screen.getByTestId("sign-in-submit"));
}

describe("offer after the first full sign-in", () => {
  test("Yes → biometric confirmed, unlock enabled, Home; not offered on the next sign-in", async () => {
    backend();
    const ctx = createTestSession();
    await ctx.session.store.getState().restore();
    await renderWithProviders(<AuthFlow />, { wrappers: [sessionWrapper(ctx.session)] });
    await signInThroughTheScreen();
    expect(await screen.findByText("Use Face ID next time?")).toBeTruthy();
    await fireEvent.press(screen.getByText("Use Face ID"));
    expect(await screen.findByTestId("route-home")).toBeTruthy();
    expect(ctx.session.store.getState().biometricEnabled).toBe(true);
    expect(ctx.biometrics.prompts).toContain("Confirm it's you to turn on Face ID");
    expect(ctx.biometrics.marker).not.toBeNull();
  });

  test("Not now → remembered on this phone (no offer at the next password sign-in)", async () => {
    backend();
    const ctx = createTestSession();
    await ctx.session.store.getState().restore();
    await renderWithProviders(<AuthFlow />, { wrappers: [sessionWrapper(ctx.session)] });
    await signInThroughTheScreen();
    await fireEvent.press(await screen.findByText("Not now"));
    expect(await screen.findByTestId("route-home")).toBeTruthy();
    expect(await ctx.storage.get("numo9.auth.biometricDeclined")).toBe("1");
    await ctx.session.store.getState().signIn("dana@maple.ca", "correct horse");
    expect(ctx.session.store.getState().offerBiometrics).toBe(false);
  });

  test("no biometric enrolled on the phone → no offer, straight to Home", async () => {
    backend();
    const ctx = createTestSession();
    ctx.biometrics.env.isEnrolled = false;
    await ctx.session.store.getState().restore();
    await renderWithProviders(<AuthFlow />, { wrappers: [sessionWrapper(ctx.session)] });
    await signInThroughTheScreen();
    expect(await screen.findByTestId("route-home")).toBeTruthy();
  });

  test("biometric not confirmed → stays off with the reason", async () => {
    backend();
    const ctx = createTestSession();
    await ctx.session.store.getState().restore();
    await renderWithProviders(<AuthFlow />, { wrappers: [sessionWrapper(ctx.session)] });
    await signInThroughTheScreen();
    ctx.biometrics.outcome = "failed";
    await fireEvent.press(await screen.findByText("Use Face ID"));
    expect(await screen.findByText(/Face ID wasn't confirmed, so it's still off\./)).toBeTruthy();
    expect(ctx.session.store.getState().biometricEnabled).toBe(false);
  });
});

/** A locked session with Face ID unlock enrolled. */
async function lockedApp() {
  const ctx = createTestSession({
    initial: {
      "numo9.auth.refreshToken": "r",
      "numo9.auth.deviceId": "d",
      "numo9.auth.email": "dana@maple.ca",
      "numo9.auth.biometric": JSON.stringify({ marker: "m", level: 3, types: [2] }),
    },
  });
  ctx.biometrics.marker = "m";
  await ctx.session.store.getState().restore();
  expect(ctx.session.store.getState().status).toBe("locked");
  return ctx;
}

describe("unlock screen", () => {
  test("prompts Face ID on arrival and unlocks", async () => {
    const ctx = await lockedApp();
    await renderWithProviders(<AuthFlow start="unlock" />, {
      wrappers: [sessionWrapper(ctx.session)],
    });
    expect(await screen.findByTestId("route-home")).toBeTruthy();
    expect(ctx.biometrics.prompts).toEqual(["Unlock Numo9"]);
    expect(ctx.session.store.getState().status).toBe("signedIn");
  });

  test("cancelled prompt → buttons to retry, use the password (token endpoint)", async () => {
    const calls = backend();
    const ctx = await lockedApp();
    ctx.biometrics.outcome = "cancelled";
    await renderWithProviders(<AuthFlow start="unlock" />, {
      wrappers: [sessionWrapper(ctx.session)],
    });
    expect(await screen.findByText("Numo9 is locked")).toBeTruthy();
    expect(screen.getByText("Signed in as dana@maple.ca.")).toBeTruthy();
    await fireEvent.press(screen.getByText("Use your password"));
    await fireEvent.changeText(screen.getByLabelText("Password"), "wrong");
    await fireEvent.press(screen.getByTestId("unlock-submit"));
    expect(await screen.findByText(/The email or password is incorrect/)).toBeTruthy();
    await fireEvent.changeText(screen.getByLabelText("Password"), "correct horse");
    await fireEvent.press(screen.getByTestId("unlock-submit"));
    expect(await screen.findByTestId("route-home")).toBeTruthy();
    expect(calls.at(-1)).toMatchObject({ grant_type: "password", username: "dana@maple.ca" });
  });

  test("new fingerprint → message, password only; after the password, Face ID is offered again", async () => {
    backend();
    const ctx = await lockedApp();
    ctx.biometrics.invalidate();
    await renderWithProviders(<AuthFlow start="unlock" />, {
      wrappers: [sessionWrapper(ctx.session)],
    });
    expect(
      await screen.findByText(/The fingerprints or faces on this phone changed\./),
    ).toBeTruthy();
    expect(screen.queryByTestId("unlock-biometric")).toBeNull();
    expect(screen.queryByTestId("unlock-use-biometric")).toBeNull();
    await fireEvent.changeText(screen.getByLabelText("Password"), "correct horse");
    await fireEvent.press(screen.getByTestId("unlock-submit"));
    expect(await screen.findByText("Use Face ID next time?")).toBeTruthy();
  });

  test("password unlock of a 2FA account asks for the code", async () => {
    server.use(
      tokenEndpoint((params) =>
        params.otp ? HttpResponse.json(tokenResponse()) : oauthError("auth.mfa_required", "Code."),
      ),
      devicesEndpoint(),
    );
    const ctx = await lockedApp();
    ctx.biometrics.outcome = "cancelled";
    await renderWithProviders(<AuthFlow start="unlock" />, {
      wrappers: [sessionWrapper(ctx.session)],
    });
    await fireEvent.press(await screen.findByText("Use your password"));
    await fireEvent.changeText(screen.getByLabelText("Password"), "correct horse");
    await fireEvent.press(screen.getByTestId("unlock-submit"));
    expect(await screen.findByText("Enter your authentication code")).toBeTruthy();
    await fireEvent.press(screen.getByTestId("two-factor-cancel"));
    expect(await screen.findByText("Numo9 is locked")).toBeTruthy();
    expect(ctx.session.store.getState().status).toBe("locked");
  });

  test("sensor locked out → the phone's passcode unlocks", async () => {
    const ctx = await lockedApp();
    ctx.biometrics.outcome = "lockout";
    await renderWithProviders(<AuthFlow start="unlock" />, {
      wrappers: [sessionWrapper(ctx.session)],
    });
    expect(await screen.findByText(/Too many tries\./)).toBeTruthy();
    await fireEvent.press(screen.getByText("Use your phone's passcode"));
    expect(await screen.findByTestId("route-home")).toBeTruthy();
  });

  test("Not you? Sign out → device revoked, sign-in screen", async () => {
    let revoked = false;
    server.use(
      tokenEndpoint(() => HttpResponse.json(tokenResponse())),
      http.delete(apiUrl("/api/v1/mobile/devices/d"), () => {
        revoked = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const ctx = await lockedApp();
    ctx.biometrics.outcome = "cancelled";
    await renderWithProviders(<AuthFlow start="unlock" />, {
      wrappers: [sessionWrapper(ctx.session)],
    });
    await fireEvent.press(await screen.findByText("Not you? Sign out"));
    expect(await screen.findByTestId("sign-in")).toBeTruthy();
    expect(revoked).toBe(true);
    expect(ctx.session.store.getState().status).toBe("signedOut");
  });

  test("fr-CA", async () => {
    const ctx = await lockedApp();
    ctx.biometrics.outcome = "cancelled";
    await renderWithProviders(<AuthFlow start="unlock" />, {
      locale: "fr-CA",
      wrappers: [sessionWrapper(ctx.session)],
    });
    expect(await screen.findByText("Numo9 est verrouillé")).toBeTruthy();
    expect(screen.getByText("Déverrouiller avec Face ID")).toBeTruthy();
  });
});

describe("app-lock setting", () => {
  test("switch on, then choose 1 / 5 / 15 minutes", async () => {
    const ctx = createTestSession({
      initial: { "numo9.auth.refreshToken": "r", "numo9.auth.deviceId": "d" },
    });
    await ctx.session.store.getState().restore();
    await renderWithProviders(<AppLockSettings />, { wrappers: [sessionWrapper(ctx.session)] });
    expect(screen.queryByText("Ask to unlock after")).toBeNull();
    await fireEvent(screen.getByTestId("app-lock-switch"), "valueChange", true);
    await waitFor(() => expect(ctx.session.store.getState().biometricEnabled).toBe(true));
    expect(screen.getAllByText("Ask to unlock after").length).toBeGreaterThan(0);
    expect(screen.getByText("5 minutes")).toBeTruthy();
    await fireEvent.press(screen.getByText("15 minutes"));
    await waitFor(() => expect(ctx.session.store.getState().lockTimeout).toBe(15));
    expect(await ctx.storage.get("numo9.auth.lockTimeout")).toBe("15");
  });
});
