// Y-02-T33: upload progress per send-queue job (bytes sent of the file), for the Capture hub.
// In memory only: after an app kill the job restarts and reports again from what the server
// already holds (parts done).
import { create } from "zustand";

export interface UploadProgress {
  sent: number;
  total: number;
}

interface ProgressState {
  byJob: Record<string, UploadProgress>;
  set(jobId: string, progress: UploadProgress): void;
  clear(jobId: string): void;
}

export const useUploadProgressStore = create<ProgressState>()((set) => ({
  byJob: {},
  set: (jobId, progress) => set((state) => ({ byJob: { ...state.byJob, [jobId]: progress } })),
  clear: (jobId) =>
    set((state) => {
      if (!(jobId in state.byJob)) return state;
      const next = { ...state.byJob };
      delete next[jobId];
      return { byJob: next };
    }),
}));

/** 0–1, or null when the job hasn't reported yet. */
export function useUploadProgress(jobId: string): number | null {
  return useUploadProgressStore((state) => {
    const progress = state.byJob[jobId];
    if (!progress || progress.total <= 0) return null;
    return Math.max(0, Math.min(1, progress.sent / progress.total));
  });
}

export function reportUploadProgress(jobId: string, sent: number, total: number): void {
  useUploadProgressStore.getState().set(jobId, { sent, total });
}

export function clearUploadProgress(jobId: string): void {
  useUploadProgressStore.getState().clear(jobId);
}
