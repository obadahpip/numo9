// Y-01-T28: a record link that arrived while it could not be opened yet (signed out, locked,
// app starting): kept in memory, opened by "/" once the shell is ready, then forgotten.
import { create } from "zustand";

interface PendingLinkState {
  path: string | null;
}

export const usePendingLink = create<PendingLinkState>()(() => ({ path: null }));

export function rememberLink(path: string): void {
  usePendingLink.setState({ path });
}

export function clearPendingLink(): void {
  usePendingLink.setState({ path: null });
}
