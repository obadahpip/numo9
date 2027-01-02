import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom has no layout: give virtualised scrollers (DataGrid, A-10-T10) the height set in their
// style, as packages/ui/vitest.setup.ts does, so screens built on the grid render their rows.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
if (typeof HTMLElement !== "undefined") {
  globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver;
  for (const property of ["clientHeight", "offsetHeight"] as const) {
    const original = Object.getOwnPropertyDescriptor(HTMLElement.prototype, property);
    Object.defineProperty(HTMLElement.prototype, property, {
      configurable: true,
      get(this: HTMLElement) {
        if (this.hasAttribute("data-grid-scroller") || this.hasAttribute("data-sheet-scroller")) {
          // A grid that is still loading has only its greatest height.
          return parseInt(this.style.height || this.style.maxHeight, 10) || 0;
        }
        return original?.get?.call(this) ?? 0;
      },
    });
  }
  // …and the SheetGrid (L-01-T06) a width for its column virtualiser.
  for (const property of ["clientWidth", "offsetWidth"] as const) {
    const original = Object.getOwnPropertyDescriptor(HTMLElement.prototype, property);
    Object.defineProperty(HTMLElement.prototype, property, {
      configurable: true,
      get(this: HTMLElement) {
        if (this.hasAttribute("data-grid-scroller") || this.hasAttribute("data-sheet-scroller")) {
          return 1024;
        }
        return original?.get?.call(this) ?? 0;
      },
    });
  }
}

afterEach(async () => {
  cleanup();
  // Per-page caches of who is signed in and what they may do: never carried between tests.
  const [guard, access, me] = await Promise.all([
    import("@/console/shell/api"),
    import("@/org/access"),
    import("@/org/me"),
  ]);
  guard.resetConsoleGuard();
  access.resetMyAccess();
  me.resetMe();
});
