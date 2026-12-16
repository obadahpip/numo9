// Y-01-T23: the app's send queue and what flushes it.
//
//   await enqueue({ type: "expense-draft", orgId, payload, description: "Lunch, Dec 14" });
//
// startQueue() (QueueRuntime in app/_layout.tsx) loads the persisted jobs and flushes on start,
// on reconnect (NetInfo, backoff reset), when the app returns to the foreground, and from the
// background task (best effort: the OS decides when, at most every 15 min).
import * as BackgroundTask from "expo-background-task";
import * as TaskManager from "expo-task-manager";
import { AppState } from "react-native";

import { isOnline, onReconnect } from "@/net/connectivity";
import { openEncryptedStorage } from "@/storage";

import { SendQueue, type FlushOptions, type FlushResult, type SendQueueOptions } from "./SendQueue";
import type { EnqueueInput, JobType, QueueJob } from "./types";

export const SEND_QUEUE_STORAGE_ID = "numo9.send-queue";
export const QUEUE_BACKGROUND_TASK = "numo9.send-queue.flush";

let instance: SendQueue | null = null;

export function createSendQueue(options: Partial<SendQueueOptions> = {}): SendQueue {
  return new SendQueue({
    storage: () => openEncryptedStorage(SEND_QUEUE_STORAGE_ID),
    isOnline,
    ...options,
  });
}

/** The app-wide queue. */
export function getSendQueue(): SendQueue {
  instance ??= createSendQueue();
  return instance;
}

/** Test-only: replace the app-wide queue (null → a new default one on next use). */
export function setSendQueueForTests(queue: SendQueue | null): void {
  instance?.dispose();
  instance = queue;
}

export function enqueue<T extends JobType>(input: EnqueueInput<T>): Promise<QueueJob<T>> {
  return getSendQueue().enqueue(input);
}

export function flushQueue(options?: FlushOptions): Promise<FlushResult> {
  return getSendQueue().flush(options);
}

export function retryJob(id: string): Promise<boolean> {
  return getSendQueue().retry(id);
}

export function removeJob(id: string): Promise<boolean> {
  return getSendQueue().remove(id);
}

/** Sign out: forget every job. */
export function clearQueue(): Promise<void> {
  return getSendQueue().clear();
}

/** Organisation access removed: forget its jobs. */
export function removeOrgJobs(orgId: string): Promise<void> {
  return getSendQueue().removeOrg(orgId);
}

/**
 * Flush on start, on reconnect and on foreground. Returns the function that stops listening.
 * Job handlers must be registered before (feature modules register at import).
 */
export function startQueue(queue: SendQueue = getSendQueue()): () => void {
  const flush = (options?: FlushOptions) => {
    queue.flush(options).catch(() => undefined);
  };
  flush();
  const stopReconnect = onReconnect(() => flush({ resetBackoff: true }));
  const appState = AppState.addEventListener("change", (state) => {
    if (state === "active") flush();
  });
  return () => {
    stopReconnect();
    appState.remove();
  };
}

/**
 * The background flush. TaskManager.defineTask must run in the bundle's global scope: this
 * module does it when imported (the app root imports @/queue).
 */
export async function runBackgroundFlush(): Promise<BackgroundTask.BackgroundTaskResult> {
  try {
    await getSendQueue().flush({ resetBackoff: true });
    return BackgroundTask.BackgroundTaskResult.Success;
  } catch {
    return BackgroundTask.BackgroundTaskResult.Failed;
  }
}

if (!TaskManager.isTaskDefined(QUEUE_BACKGROUND_TASK)) {
  TaskManager.defineTask(QUEUE_BACKGROUND_TASK, runBackgroundFlush);
}

/** Ask the OS to run the background flush (best effort; false when unavailable). */
export async function registerQueueBackgroundTask(): Promise<boolean> {
  try {
    const status = await BackgroundTask.getStatusAsync();
    if (status !== BackgroundTask.BackgroundTaskStatus.Available) return false;
    await BackgroundTask.registerTaskAsync(QUEUE_BACKGROUND_TASK, { minimumInterval: 15 });
    return true;
  } catch {
    return false;
  }
}
