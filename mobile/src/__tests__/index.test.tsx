// "/" is the shell's gate (Y-01-T20): it renders nothing while the session is read from the
// keychain (the splash screen is still up). Full routing: src/features/shell/__tests__.
import { render } from "@testing-library/react-native";

import { SessionProvider } from "@/auth";
import { ShellProvider } from "@/features/shell";
import { createTestSession } from "@/test/auth";
import { AppTestProviders } from "@/test/render";

import Index from "../../app/index";

test("the index route waits for the session restore", async () => {
  const { session } = createTestSession();
  const view = await render(
    <AppTestProviders>
      <SessionProvider session={session} restore={false}>
        <ShellProvider>
          <Index />
        </ShellProvider>
      </SessionProvider>
    </AppTestProviders>,
  );
  expect(session.store.getState().status).toBe("restoring");
  expect(view.toJSON()).toBeNull();
});
