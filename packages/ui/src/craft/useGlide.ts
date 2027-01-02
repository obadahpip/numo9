"use client";

import { useCallback, useEffect, useLayoutEffect, useRef } from "react";

interface Place {
  x: number;
  y: number;
  width: number;
  height: number;
}

/*
 * Every app page mounts its own shell, so a page change remounts the sidebar. The last place of
 * each pill is kept for the session: the new page starts it there and it glides to the new item.
 */
const memory = new Map<string, Place>();

export interface GlideOptions {
  /** Which child is chosen (default `[data-glide="on"]`). */
  selector?: string;
  /** Remember the place across page changes under this name. */
  remember?: string;
  /** Anything that changes which child is chosen or where it sits. */
  watch?: unknown;
}

/**
 * One pill that glides to the chosen item of a list (sidebar, tabs, website menu). Put `list` on
 * the positioned container and `pill` on an empty `<span className="n9-glide …">` inside it. Until
 * the first measurement the container has no `data-glide-ready`, so the chosen item can paint its
 * own background (no flash, and it works without JavaScript).
 */
export function useGlide<L extends HTMLElement, P extends HTMLElement = HTMLSpanElement>({
  selector = '[data-glide="on"]',
  remember,
  watch,
}: GlideOptions = {}) {
  const list = useRef<L>(null);
  const pill = useRef<P>(null);
  const placed = useRef<Place | null>(null);
  const follow = useRef<{ observer: ResizeObserver; target: Element | null } | null>(null);

  const place = useCallback(
    (animate: boolean) => {
      const root = list.current;
      const mark = pill.current;
      if (!root || !mark) return;
      const target = root.querySelector<HTMLElement>(selector);
      const box = target?.getBoundingClientRect();
      if (!target || !box || (box.width === 0 && box.height === 0)) {
        mark.removeAttribute("data-ready");
        root.removeAttribute("data-glide-ready");
        placed.current = null;
        return;
      }
      const origin = root.getBoundingClientRect();
      const next: Place = {
        x: box.left - origin.left - root.clientLeft + root.scrollLeft,
        y: box.top - origin.top - root.clientTop + root.scrollTop,
        width: box.width,
        height: box.height,
      };
      const write = (to: Place) => {
        mark.style.left = "0";
        mark.style.right = "auto";
        mark.style.width = `${to.width}px`;
        mark.style.height = `${to.height}px`;
        mark.style.transform = `translate(${to.x}px, ${to.y}px)`;
      };
      const from = placed.current ?? (remember ? memory.get(remember) : undefined);
      if (animate && from) {
        if (!placed.current) {
          mark.removeAttribute("data-moving");
          write(from);
          mark.getBoundingClientRect(); // start from the last page's place
        }
        mark.setAttribute("data-moving", "");
      } else mark.removeAttribute("data-moving");
      write(next);
      const following = follow.current;
      if (following && following.target !== target) {
        if (following.target) following.observer.unobserve(following.target);
        following.target = target;
        following.observer.observe(target);
      }
      mark.setAttribute("data-ready", "");
      root.setAttribute("data-glide-ready", "");
      placed.current = next;
      if (remember) memory.set(remember, next);
    },
    [selector, remember],
  );

  useLayoutEffect(() => {
    place(true);
  }, [place, watch]);

  useEffect(() => {
    const root = list.current;
    if (!root || typeof ResizeObserver === "undefined") return;
    // Fonts, language, a count that arrives and sections that open move the items: follow them.
    const observer = new ResizeObserver(() => place(true));
    observer.observe(root);
    follow.current = { observer, target: null };
    return () => {
      follow.current = null;
      observer.disconnect();
    };
  }, [place]);

  return { list, pill, place };
}
