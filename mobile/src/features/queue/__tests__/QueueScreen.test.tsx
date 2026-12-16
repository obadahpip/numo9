// Y-01-T24: the upload queue screen — status per item, failed reason, retry on tap, delete a
// waiting item after confirming.
import { fireEvent, screen, waitFor } from "@testing-library/react-native";

import { QueueScreen } from "@/features/queue";
import { resetConnectivityForTests } from "@/net";
import {
  clearJobHandlers,
  createSendQueue,
  JobFailure,
  registerJobHandler,
  type SendQueue,
} from "@/queue";
import { resetMockMMKV } from "@/test/mmkv";
import { goOnline, setNetworkOnline } from "@/test/net";
import { renderWithProviders } from "@/test/render";

const ORG = "11111111-1111-4111-8111-111111111111";
const queues: SendQueue[] = [];

function newQueue() {
  const queue = createSendQueue({ baseDelayMs: 60_000 });
  queues.push(queue);
  return queue;
}

beforeEach(() => {
  resetMockMMKV();
  resetConnectivityForTests();
  clearJobHandlers();
  setNetworkOnline(true);
});

afterEach(() => {
  queues.splice(0).forEach((queue) => queue.dispose());
});

async function renderQueue(queue: SendQueue, locale: "en-CA" | "fr-CA" = "en-CA") {
  await queue.ready();
  return renderWithProviders(<QueueScreen queue={queue} timeZone="America/Toronto" />, { locale });
}

test("empty queue says nothing is waiting", async () => {
  await renderQueue(newQueue());
  expect(screen.getByText("Nothing waiting to send")).toBeTruthy();
  expect(screen.getByText("Everything is sent.")).toBeTruthy();
});

test("a failed item shows the server's reason and is retried on tap with the same key", async () => {
  let refuse = true;
  const keys: string[] = [];
  registerJobHandler("capture-upload", async ({ idempotencyKey }) => {
    keys.push(idempotencyKey);
    if (refuse) throw new JobFailure("The file is larger than 20 MB.", { retryable: false });
    return "doc-1";
  });
  const queue = newQueue();
  const job = await queue.enqueue({
    type: "capture-upload",
    orgId: ORG,
    payload: { uri: "file:///r.jpg" },
    description: "receipt.jpg",
  });
  await queue.flush();
  await renderQueue(queue);

  expect(screen.getByText("Receipt or bill")).toBeTruthy();
  expect(screen.getByText("Failed")).toBeTruthy();
  expect(screen.getByTestId(`queue-reason-${job.id}`)).toHaveTextContent(
    "The file is larger than 20 MB.",
  );
  expect(screen.getByText("1 item waiting to send")).toBeTruthy();

  refuse = false;
  await fireEvent.press(screen.getByTestId(`queue-row-${job.id}`));
  await waitFor(() => expect(screen.getByText("Sent")).toBeTruthy());
  expect(screen.queryByTestId(`queue-reason-${job.id}`)).toBeNull();
  expect(keys).toEqual([job.idempotencyKey, job.idempotencyKey]);
  expect(screen.getByText("Everything is sent.")).toBeTruthy();
});

test("the Retry button of a failed item sends it again", async () => {
  let fail = true;
  registerJobHandler("timesheet-entry", async () => {
    if (fail) throw new JobFailure("Week already submitted.", { retryable: false });
  });
  const queue = newQueue();
  const job = await queue.enqueue({ type: "timesheet-entry", orgId: ORG, payload: {} });
  await queue.flush();
  await renderQueue(queue);
  fail = false;
  await fireEvent.press(screen.getByTestId(`queue-retry-${job.id}`));
  await waitFor(() => expect(screen.getByText("Sent")).toBeTruthy());
});

test("deleting a waiting item asks for confirmation; Cancel keeps it, Delete removes it", async () => {
  setNetworkOnline(false);
  const queue = newQueue();
  const job = await queue.enqueue({
    type: "expense-draft",
    orgId: ORG,
    payload: {},
    description: "Lunch with client",
  });
  await renderQueue(queue);
  expect(screen.getByText("Waiting")).toBeTruthy();
  expect(screen.getByTestId("queue-send-now").props.accessibilityHint).toBe("Needs connection");

  await fireEvent.press(screen.getByTestId(`queue-delete-${job.id}`));
  expect(await screen.findByText("Delete this item?")).toBeTruthy();
  expect(screen.getAllByText("Lunch with client").length).toBeGreaterThan(0);
  await fireEvent.press(screen.getByText("Cancel"));
  await waitFor(() => expect(screen.queryByText("Delete this item?")).toBeNull());
  expect(queue.getJobs()).toHaveLength(1);

  await fireEvent.press(screen.getByTestId(`queue-delete-${job.id}`));
  await fireEvent.press(await screen.findByTestId("queue-delete-sheet-confirm"));
  await waitFor(() => expect(screen.getByText("Nothing waiting to send")).toBeTruthy());
  expect(queue.getJobs()).toHaveLength(0);
});

test("a pending item that failed a retryable attempt says it will retry; fr-CA strings", async () => {
  registerJobHandler("leave-draft", async () => {
    throw new JobFailure("busy", { retryable: true });
  });
  const queue = newQueue();
  await queue.enqueue({ type: "leave-draft", orgId: ORG, payload: {} });
  await queue.flush();
  await renderQueue(queue, "fr-CA");
  expect(screen.getByText("Brouillon de demande de congé")).toBeTruthy();
  expect(screen.getByText("En attente")).toBeTruthy();
  expect(screen.getByText("Pas encore envoyé. Nouvel essai automatique.")).toBeTruthy();
  expect(screen.getByText("1 élément en attente d’envoi")).toBeTruthy();
  await goOnline(false);
});
