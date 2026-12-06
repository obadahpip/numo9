import type { ReactNode } from "react";

/** Centred card on the mist surface for the sign-up funnels (Q-01-T15/T16, wireframe 605). */
export function FunnelShell({ children }: { children: ReactNode }) {
  return (
    <main id="main" tabIndex={-1} className="flex-1 bg-web-mist outline-none">
      <div className="mx-auto w-full max-w-[34rem] px-5 py-10 md:py-16">
        <div className="rounded-web-card border border-web-rule bg-web-paper p-6 md:p-10">
          {children}
        </div>
      </div>
    </main>
  );
}
