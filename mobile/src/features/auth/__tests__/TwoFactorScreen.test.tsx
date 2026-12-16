// Y-01-T17: mfa_required → 2FA screen → wrong code / rate limit / success (MSW).
import { fireEvent, screen } from "@testing-library/react-native";

import {
  createTestSession,
  devicesEndpoint,
  oauthError,
  tokenEndpoint,
  tokenResponse,
} from "@/test/auth";
import { AuthFlow, sessionWrapper } from "@/test/authFlow";
import { HttpResponse, server } from "@/test/msw";
import { renderWithProviders } from "@/test/render";

const GOOD = "123456";
const RECOVERY = "k7m2p-x9qrt";

/** Backend: password ok, the person has an authenticator app. */
function twoFactorBackend(extra: (otp: string) => Response | null = () => null) {
  const otps: string[] = [];
  server.use(
    tokenEndpoint((params) => {
      if (params.password !== "correct horse") return oauthError("auth.invalid_credentials", "No.");
      const otp = params.otp ?? "";
      if (otp === "") return oauthError("auth.mfa_required", "Enter the 6-digit code…");
      otps.push(otp);
      const custom = extra(otp);
      if (custom) return custom;
      return otp === GOOD || otp === RECOVERY
        ? HttpResponse.json(tokenResponse())
        : oauthError("auth.mfa_invalid", "That code didn't work.");
    }),
    devicesEndpoint(),
  );
  return otps;
}

async function toTwoFactor() {
  const ctx = createTestSession();
  await ctx.session.store.getState().restore();
  await renderWithProviders(<AuthFlow />, { wrappers: [sessionWrapper(ctx.session)] });
  await fireEvent.changeText(screen.getByLabelText("Email"), "dana@maple.ca");
  await fireEvent.changeText(screen.getByLabelText("Password"), "correct horse");
  await fireEvent.press(screen.getByTestId("sign-in-submit"));
  expect(await screen.findByText("Enter your authentication code")).toBeTruthy();
  expect(ctx.session.store.getState().status).toBe("needsTwoFactor");
  return ctx;
}

test("one-time-code autofill on the code field", async () => {
  twoFactorBackend();
  await toTwoFactor();
  expect(screen.getByLabelText("Authentication code").props).toMatchObject({
    textContentType: "oneTimeCode",
    autoComplete: "one-time-code",
    keyboardType: "number-pad",
    maxLength: 6,
  });
});

test("mfa_required → wrong code shows the message → correct code continues", async () => {
  const otps = twoFactorBackend();
  const { session } = await toTwoFactor();

  await fireEvent.changeText(screen.getByLabelText("Authentication code"), "111111"); // auto-submits
  expect(
    await screen.findByText(/That code didn't work\. Codes change every 30 seconds/),
  ).toBeTruthy();
  expect(screen.getByLabelText("Authentication code").props.value).toBe("");

  await fireEvent.changeText(screen.getByLabelText("Authentication code"), "123 456");
  expect(await screen.findByTestId("enable-biometrics")).toBeTruthy();
  expect(otps).toEqual(["111111", GOOD]);
  expect(session.store.getState().status).toBe("signedIn");
});

test("wrong code shows the remaining attempts when the backend sends them", async () => {
  twoFactorBackend((otp) =>
    otp === "222222"
      ? HttpResponse.json(
          { error: "invalid_grant", code: "auth.mfa_invalid", remaining_attempts: 1 },
          { status: 400 },
        )
      : null,
  );
  await toTwoFactor();
  await fireEvent.changeText(screen.getByLabelText("Authentication code"), "222222");
  expect(await screen.findByText(/1 attempt left before the account is locked\./)).toBeTruthy();
});

test("too many wrong codes: rate-limit message with the wait", async () => {
  twoFactorBackend((otp) =>
    otp === "999999" ? oauthError("auth.account_locked", "Locked.", 429, 300) : null,
  );
  await toTwoFactor();
  await fireEvent.changeText(screen.getByLabelText("Authentication code"), "999999");
  expect(
    await screen.findByText(
      "Too many wrong codes. For your security, this account is locked for 5 minutes. Then sign in again.",
    ),
  ).toBeTruthy();
});

test("incomplete code is caught before sending", async () => {
  const otps = twoFactorBackend();
  await toTwoFactor();
  await fireEvent.changeText(screen.getByLabelText("Authentication code"), "123");
  await fireEvent.press(screen.getByTestId("two-factor-submit"));
  expect(screen.getByText("Enter all 6 digits of the code.")).toBeTruthy();
  expect(otps).toEqual([]);
});

test("recovery code instead of the app", async () => {
  const otps = twoFactorBackend();
  await toTwoFactor();
  await fireEvent.press(screen.getByText("Use a recovery code instead"));
  await fireEvent.press(screen.getByTestId("two-factor-submit"));
  expect(screen.getByText("Enter a recovery code.")).toBeTruthy();

  await fireEvent.changeText(screen.getByLabelText("Recovery code"), "zzzzz-zzzzz");
  await fireEvent.press(screen.getByTestId("two-factor-submit"));
  expect(await screen.findByText(/That recovery code didn't work\./)).toBeTruthy();

  await fireEvent.changeText(screen.getByLabelText("Recovery code"), RECOVERY);
  await fireEvent.press(screen.getByTestId("two-factor-submit"));
  expect(await screen.findByTestId("enable-biometrics")).toBeTruthy();
  expect(otps).toEqual(["zzzzz-zzzzz", RECOVERY]);
});

test("cancel goes back to sign-in and forgets the pending password", async () => {
  twoFactorBackend();
  const { session } = await toTwoFactor();
  await fireEvent.press(screen.getByTestId("two-factor-cancel"));
  expect(screen.getByTestId("sign-in")).toBeTruthy();
  expect(session.store.getState().status).toBe("signedOut");
  await expect(session.store.getState().submitTwoFactor(GOOD)).rejects.toMatchObject({
    kind: "session_ended",
  });
});

test("fr-CA texts", async () => {
  twoFactorBackend();
  const ctx = createTestSession();
  await ctx.session.store.getState().restore();
  await renderWithProviders(<AuthFlow />, {
    locale: "fr-CA",
    wrappers: [sessionWrapper(ctx.session)],
  });
  await fireEvent.changeText(screen.getByLabelText("Courriel"), "dana@maple.ca");
  await fireEvent.changeText(screen.getByLabelText("Mot de passe"), "correct horse");
  await fireEvent.press(screen.getByTestId("sign-in-submit"));
  expect(await screen.findByText("Entrez votre code d’authentification")).toBeTruthy();
  await fireEvent.changeText(screen.getByLabelText("Code d’authentification"), "111111");
  expect(await screen.findByText(/Ce code n’a pas fonctionné\./)).toBeTruthy();
});
