import type { ReactNode } from "react";

import { cn } from "../primitives/cn";

/** Two icons in one place: `to` crosses in through a blur while `on`, `from` crosses out. */
export function IconSwap({
  on,
  from,
  to,
  className,
}: {
  on: boolean;
  from: ReactNode;
  to: ReactNode;
  className?: string;
}) {
  return (
    <span aria-hidden="true" data-on={on ? "true" : "false"} className={cn("n9-swap", className)}>
      <span className="inline-flex">{from}</span>
      <span className="inline-flex">{to}</span>
    </span>
  );
}
