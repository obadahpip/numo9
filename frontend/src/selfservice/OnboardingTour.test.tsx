import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { destination } from "@/auth/InviteAccept";
import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import { me, meFr, ORG } from "./fixtures";
import { SelfServiceAccess } from "./SelfServiceAccess";
import { SelfServiceHome } from "./SelfServiceHome";

/**
 * M-06-T11 — first-login tour + invite acceptance: the tour opens on the first visit, steps
 * forward and back with the step announced, is dismissible (Skip, Esc, Done) and remembered (POST
 * …/me/tour; not shown when the server says it's done); an accepted employee invitation opens
 * self-service; HR's access panel invites, resends, removes, and shows nothing to act on without
 * hr.worker.edit; axe; French.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(body: unknown) {
  const posts: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (init?.method === "POST") {
          posts.push(url);
          return { body: { tour_completed: true } };
        }
        return { body };
      }),
    ),
  );
  return posts;
}

describe("OnboardingTour", () => {
  it("walks through four steps and remembers Done", async () => {
    const posts = serve(me({ tour_completed: false }));
    const user = userEvent.setup();
    const { baseElement } = renderWithIntl(<SelfServiceHome org={ORG} />);
    const dialog = await screen.findByRole("dialog", {
      name: "Welcome to Maple & Pine Supply Co.",
    });
    expect(within(dialog).getByRole("status")).toHaveTextContent("Step 1 of 4");
    await expectNoAxeViolations(baseElement);
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    expect(within(dialog).getByRole("status")).toHaveTextContent("Step 2 of 4");
    expect(screen.getByRole("dialog", { name: "Your pay" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByRole("dialog", { name: /Welcome/ })).toBeInTheDocument();
    for (let i = 0; i < 3; i++) await user.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByRole("status")).toHaveTextContent("Step 4 of 4");
    await user.click(screen.getByRole("button", { name: "Done" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts).toEqual([`/api/v1/o/${ORG}/me/tour`]);
    expect(screen.getByRole("heading", { name: "Hi Maya" })).toBeInTheDocument();
  });

  it("is dismissible with Skip or Esc, and isn't shown once done", async () => {
    let posts = serve(me({ tour_completed: false }));
    const user = userEvent.setup();
    const first = renderWithIntl(<SelfServiceHome org={ORG} />);
    await user.click(await screen.findByRole("button", { name: "Skip tour" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts).toHaveLength(1);
    first.unmount();

    posts = serve(me({ tour_completed: false }));
    const second = renderWithIntl(<SelfServiceHome org={ORG} />);
    await screen.findByRole("dialog");
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts).toHaveLength(1);
    second.unmount();

    serve(me({ tour_completed: true }));
    renderWithIntl(<SelfServiceHome org={ORG} />);
    await screen.findByRole("heading", { name: "Hi Maya" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("reads in French", async () => {
    serve(meFr({ tour_completed: false }));
    renderWithIntl(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <SelfServiceHome org={ORG} />
      </IntlWrapper>,
    );
    expect(
      await screen.findByRole("dialog", { name: "Bienvenue chez Maple & Pine Supply Co." }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Passer la visite" })).toBeInTheDocument();
  });
});

describe("invite acceptance", () => {
  it("opens self-service for an employee invitation, Home otherwise", () => {
    const org = "00000000-0000-4000-8000-000000000001";
    expect(destination({ kind: "organisation_user", role: "employee", target_id: org })).toBe(
      `/o/${org}/me`,
    );
    expect(destination({ kind: "organisation_user", role: "sales", target_id: org })).toBe(
      `/o/${org}/home`,
    );
    expect(destination({ kind: "practice_staff", role: "staff", target_id: org })).toBe("/");
  });
});

describe("SelfServiceAccess (HR, employee profile)", () => {
  const WORKER = { id: "00000000-0000-4000-8000-0000000006a1", display_name: "Maya Chen" };

  function serveAccess(permissions: string[], initial: unknown) {
    const calls: { url: string; method: string }[] = [];
    let state = initial;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          const method = init?.method ?? "GET";
          calls.push({ url, method });
          if (url.endsWith("/my-permissions")) return { body: { permissions } };
          if (method === "POST") {
            state = {
              state: "invited",
              email: "maya.chen@mapleandpine.ca",
              invitation: { status: "pending", sent_at: "", expires_at: "" },
            };
            return { status: 201, body: state };
          }
          if (method === "DELETE") {
            state = { state: "none", email: "maya.chen@mapleandpine.ca" };
            return { status: 204, body: null };
          }
          return { body: state };
        }),
      ),
    );
    return calls;
  }

  it("invites, then shows the pending invitation", async () => {
    const calls = serveAccess(["hr.worker.view", "hr.worker.edit"], {
      state: "none",
      email: "maya.chen@mapleandpine.ca",
    });
    const user = userEvent.setup();
    const { container } = renderWithIntl(<SelfServiceAccess org={ORG} worker={WORKER} />);
    expect(await screen.findByText(/Maya Chen doesn't use self-service yet/)).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Invite to self-service" }));
    expect(
      await screen.findByText("Invitation sent to maya.chen@mapleandpine.ca."),
    ).toBeInTheDocument();
    expect(screen.getByText(/waiting for them to accept/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send a new invitation" })).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/self-service"))).toBe(true);
    await expectNoAxeViolations(container);
  });

  it("removes a link; nothing to act on without hr.worker.edit", async () => {
    serveAccess(["hr.worker.view", "hr.worker.edit"], {
      state: "linked",
      user: { name: "Maya Chen", email: "maya@home.example" },
      linked_at: null,
      tour_completed: true,
    });
    const user = userEvent.setup();
    const first = renderWithIntl(<SelfServiceAccess org={ORG} worker={WORKER} />);
    expect(await screen.findByText(/Signs in as maya@home.example./)).toBeInTheDocument();
    expect(screen.getByText("First-login tour done.")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Remove access" }));
    expect(await screen.findByText("Self-service access removed.")).toBeInTheDocument();
    first.unmount();

    serveAccess(["hr.worker.view"], { state: "none", email: "" });
    renderWithIntl(<SelfServiceAccess org={ORG} worker={WORKER} />);
    await screen.findByText(/doesn't use self-service yet/);
    expect(screen.queryByRole("button")).toBeNull();
  });
});
