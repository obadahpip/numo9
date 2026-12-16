// Y-01-T23: the queue for components.
import { useEffect, useMemo, useSyncExternalStore } from "react";

import { getSendQueue, registerQueueBackgroundTask, startQueue } from "./runtime";
import { countJobs, type SendQueue } from "./SendQueue";
import type { QueueCounts, QueueJob } from "./types";

export interface QueueView {
  /** Oldest first. */
  items: readonly QueueJob[];
  counts: QueueCounts;
}

export function useQueue(queue: SendQueue = getSendQueue()): QueueView {
  useEffect(() => {
    queue.ready().catch(() => undefined);
  }, [queue]);
  const items = useSyncExternalStore(queue.subscribe, queue.getJobs, queue.getJobs);
  return useMemo(() => ({ items, counts: countJobs(items) }), [items]);
}

/** Items not yet sent (the offline screen's count). */
export function useQueueCounts(queue?: SendQueue): QueueCounts {
  return useQueue(queue).counts;
}

/** Mount once at the app root: loads the queue, flushes on start/reconnect/foreground. */
export function QueueRuntime({ queue }: { queue?: SendQueue }) {
  useEffect(() => {
    const stop = startQueue(queue);
    void registerQueueBackgroundTask();
    return stop;
  }, [queue]);
  return null;
}
