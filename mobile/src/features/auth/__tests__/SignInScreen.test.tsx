// Y-01-T16: the native sign-in screen against the token endpoint (MSW).
import { fireEvent, screen, waitFor } from "@testing-library/react-native";

import {
  createTestSession,
  devicesEndpoint,
  oauthError,
  tokenEndpoint,
  tokenResponse,
} from "@/test/auth";
import { HttpResponse, server } from "@/test/msw";
import { renderWithProviders } from "@/test/render";

import { AuthFlow, sessionWrapper } from "@/test/authFlow";

async function setup(locale: "en-CA" | "fr-CA" = "en-CA") {
  const ctx = createTestSession();
  await ctx.session.store.getState().restore();
  await renderWithProviders(<AuthFlow />, { locale, wrappers: [sessionWrapper(ctx.session)] });
  return ctx;
}

async function signIn(email = "dana@maple.ca", password = "correct horse battery") {
  await fireEvent.changeText(screen.getByLabelText("Email"), email);
  await fireEvent.changeText(screen.getByLabelText("Password"), password);
  await fireEvent.press(screen.getByTestId("sign-in-submit"));
}

test("password autofill hints on the fields", async () => {
  await setup();
  const email = screen.getByLabelText("Email");
  const password = screen.getByLabelText("Password");
  expect(email.props).toMatchObject({
    textContentType: "username",
    autoComplete: "email",
    keyboardType: "email-address",
  });
  expect(password.props).toMatchObject({
    textContentType: "password",
    autoComplete: "current-password",
    secureTextEntry: true,
  });
  await fireEvent.press(screen.getByLabelText("Show password"));
  expect(screen.getByLabelText("Password").props.secureTextEntry).toBe(false);
});

test("success: token endpoint form, device registered, then 'Use Face ID next time?'", async () => {
  let form: Record<string, string> = {};
  let language: string | null = null;
  let device: unknown = null;
  let bearer: string | null = null;
  server.use(
    tokenEndpoint((params, request) => {
      form = params;
      language = request.headers.get("Accept-Language");
      return HttpResponse.json({ ...tokenResponse(), access_token: "access-ok" });
    }),
    devicesEndpoint((body, request) => {
      device = body;
      bearer = request.headers.get("Authorization");
    }),
  );
  const { session, storage } = await setup();
  await signIn(" dana@maple.ca ");
  expect(await screen.findByTestId("enable-biometrics")).toBeTruthy();
  expect(screen.getByText("Use Face ID next time?")).toBeTruthy();
  expect(form).toEqual({
    grant_type: "password",
    client_id: "numo9-mobile",
    scope: "mobile",
    username: "dana@maple.ca",
    password: "correct horse battery",
  });
  expect(language).toBe("en-CA");
  expect(bearer).toBe("Bearer access-ok");
  expect(device).toMatchObject({ platform: "ios", app_version: expect.stringMatching(/^\d/) });
  expect((device as { device_id: string }).device_id).toMatch(/^[A-Za-z0-9._:-]{8,128}$/);
  expect(session.store.getState().status).toBe("signedIn");
  expect(await storage.get("numo9.auth.deviceId")).toBe("8a6f2d4e-0000-4000-8000-000000000001");
});

test("missing fields are named before anything is sent", async () => {
  await setup();
  await fireEvent.press(screen.getByTestId("sign-in-submit"));
  expect(screen.getByText("Enter your email address.")).toBeTruthy();
  expect(screen.getByText("Enter your password.")).toBeTruthy();
  await fireEvent.changeText(screen.getByLabelText("Email"), "dana@");
  await fireEvent.press(screen.getByTestId("sign-in-submit"));
  expect(screen.getByText("Enter an email address like 'dana@mapleleaf.ca'.")).toBeTruthy();
});

test("wrong password", async () => {
  server.use(
    tokenEndpoint(() =>
      oauthError("auth.invalid_credentials", "The email address or password isn't right."),
    ),
  );
  await setup();
  await signIn();
  expect(
    await screen.findByText(
      "The email or password is incorrect. Try again, or reset your password if you've forgotten it.",
    ),
  ).toBeTruthy();
  expect(screen.queryByTestId("route-home")).toBeNull();
});

test("remaining attempts are shown when the backend sends them", async () => {
  server.use(
    tokenEndpoint(() =>
      HttpResponse.json(
        { error: "invalid_grant", code: "auth.invalid_credentials", remaining_attempts: 2 },
        { status: 400 },
      ),
    ),
  );
  await setup();
  await signIn();
  expect(await screen.findByText(/2 attempts left before the account is locked\./)).toBeTruthy();
});

test("locked account (429 + Retry-After) names the wait", async () => {
  server.use(tokenEndpoint(() => oauthError("auth.account_locked", "Locked.", 429, 900)));
  await setup();
  await signIn();
  expect(
    await screen.findByText(
      "Too many failed sign-ins. For your security, this account is locked for 15 minutes. You can reset your password now to unlock it.",
    ),
  ).toBeTruthy();
});

test("security check required (CAPTCHA, web only)", async () => {
  server.use(tokenEndpoint(() => oauthError("auth.captcha_required", "Complete the check.")));
  await setup();
  await signIn();
  expect(await screen.findByText(/sign in once on numo9\.ca/)).toBeTruthy();
});

test("offline", async () => {
  server.use(tokenEndpoint(() => HttpResponse.error()));
  await setup();
  await signIn();
  expect(
    await screen.findByText("Numo9 couldn't be reached. Make sure you're online, then try again."),
  ).toBeTruthy();
});

test("server error carries a support reference", async () => {
  server.use(tokenEndpoint(() => HttpResponse.json({ detail: "boom" }, { status: 502 })));
  await setup();
  await signIn();
  expect(
    await screen.findByText(/nothing was changed\. Try again in a moment\. Ref: [0-9A-F]{4}/),
  ).toBeTruthy();
});

test("unverified email → 'Verify your email' with resend, then continue once verified", async () => {
  let verified = false;
  let attempts = 0;
  server.use(
    tokenEndpoint(() => {
      attempts += 1;
      return verified
        ? HttpResponse.json(tokenResponse())
        : oauthError("auth.email_unverified", "Verify your email address first.");
    }),
    devicesEndpoint(),
  );
  await setup();
  await signIn();
  expect(await screen.findByText("Verify your email")).toBeTruthy();
  expect(screen.getByText(/We've sent a link to dana@maple\.ca/)).toBeTruthy();

  await fireEvent.press(screen.getByTestId("verify-email-resend"));
  expect(
    await screen.findByText(
      "We've sent another link to dana@maple.ca. It can take a few minutes — look in your spam or junk folder too.",
    ),
  ).toBeTruthy();
  expect(attempts).toBe(2); // the backend sends a new link on each unverified sign-in

  verified = true;
  await fireEvent.press(screen.getByTestId("verify-email-continue"));
  expect(await screen.findByTestId("enable-biometrics")).toBeTruthy();
});

test("unverified: 'Use a different account' goes back and forgets the password", async () => {
  server.use(tokenEndpoint(() => oauthError("auth.email_unverified", "Verify.")));
  const { session } = await setup();
  await signIn();
  await fireEvent.press(await screen.findByTestId("verify-email-back"));
  expect(screen.getByTestId("sign-in")).toBeTruthy();
  await expect(session.store.getState().resendVerification()).rejects.toMatchObject({
    kind: "session_ended",
  });
});

test("a session that ended elsewhere is explained on the sign-in screen", async () => {
  const ctx = createTestSession();
  await ctx.session.store.getState().restore();
  ctx.session.store.setState({ endedReason: "session_ended" });
  await renderWithProviders(<AuthFlow />, { wrappers: [sessionWrapper(ctx.session)] });
  expect(screen.getByTestId("sign-in-ended")).toBeTruthy();
});

test("fr-CA: French labels, Accept-Language fr-CA and the French error", async () => {
  let language: string | null = null;
  server.use(
    tokenEndpoint((_params, request) => {
      language = request.headers.get("Accept-Language");
      return oauthError(
        "auth.invalid_credentials",
        "Le courriel ou le mot de passe est incorrect.",
      );
    }),
  );
  await setup("fr-CA");
  await fireEvent.changeText(screen.getByLabelText("Courriel"), "dana@maple.ca");
  await fireEvent.changeText(screen.getByLabelText("Mot de passe"), "x");
  await fireEvent.press(screen.getByTestId("sign-in-submit"));
  expect(await screen.findByText(/Le courriel ou le mot de passe est incorrect\./)).toBeTruthy();
  await waitFor(() => expect(language).toBe("fr-CA"));
});
