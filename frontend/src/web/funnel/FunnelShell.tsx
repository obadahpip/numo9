import { Rosette } from "@numo9/ui/server-safe";
import type { ReactNode } from "react";

/**
 * The sign-up funnels (Q-01-T15/T16, Z-03): the form on its paper, over the band of the brand. On
 * a wide screen `aside` stands beside it: what the person is about to get, as a note.
 */
export function FunnelShell({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <main
      id="main"
      tabIndex={-1}
      data-tone="sun"
      className="relative flex-1 overflow-clip bg-tone-wash outline-none"
    >
      {/* From the top, so it stays put while the page is still arriving and growing. */}
      <Rosette className="-start-72 top-64 size-[64rem] opacity-60" />
      <div className="n9-site-in grid items-start justify-center gap-x-20 py-8 md:py-14 lg:grid-cols-[minmax(0,34rem)_minmax(0,36rem)] lg:justify-between">
        <div className="hidden lg:sticky lg:top-[calc(var(--n9-site-header)+3.5rem)] lg:block">
          {aside}
        </div>
        <div className="rounded-[1.75rem] bg-web-paper p-6 shadow-[0_26px_50px_-28px_rgb(17_17_17/30%)] md:p-11">
          {children}
        </div>
      </div>
    </main>
  );
}
