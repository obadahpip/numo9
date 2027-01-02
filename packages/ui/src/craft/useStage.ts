"use client";

import { useEffect, useRef, type RefObject } from "react";

/**
 * Left alone by the stage: what belongs to the thing in focus but sits beside it
 * (`data-stage-mate`: the details row under a table row) and overlays drawn outside it.
 */
const KEEP =
  "[data-stage-mate],[role=dialog],[role=listbox],[role=tooltip],[data-radix-popper-content-wrapper]";

/**
 * Stage the focus (Z-03): while `active`, everything around `ref` steps back — its siblings at
 * every level up to the shell get `data-dimmed` (styles/craft.css) and are `inert`, so neither Tab
 * nor a screen reader wanders into what can't be read — and a click on what stepped back calls
 * `onLeave` instead of pressing something the person can't see. Give it a way out by keyboard (Esc).
 */
export function useStage(
  ref: RefObject<HTMLElement | null>,
  active: boolean,
  onLeave?: () => void,
): void {
  const leave = useRef(onLeave);
  useEffect(() => {
    leave.current = onLeave;
  });

  useEffect(() => {
    const focus = ref.current;
    if (!active || !focus) return;
    const top = focus.closest('[data-shell="root"]') ?? document.body;
    const marked: HTMLElement[] = [];
    const inert: HTMLElement[] = [];
    for (
      let node: HTMLElement | null = focus;
      node && node !== top && node.parentElement;
      node = node.parentElement
    ) {
      for (const sibling of Array.from(node.parentElement.children)) {
        if (sibling === node || !(sibling instanceof HTMLElement) || sibling.matches(KEEP))
          continue;
        sibling.setAttribute("data-stage-ready", "");
        marked.push(sibling);
      }
    }
    // After the transition is in place, so stepping back is a movement and not a cut.
    const frame = requestAnimationFrame(() =>
      marked.forEach((element) => {
        element.setAttribute("data-dimmed", "");
        if (element.hasAttribute("inert")) return;
        element.setAttribute("inert", "");
        inert.push(element);
      }),
    );

    const swallow = (event: Event) => {
      event.preventDefault();
      event.stopPropagation();
    };
    const onPointer = (event: PointerEvent) => {
      const target = event.target as Element | null;
      if (!target || focus.contains(target) || target.closest(KEEP)) return;
      swallow(event);
      window.addEventListener("click", swallow, { capture: true, once: true });
      window.setTimeout(() => window.removeEventListener("click", swallow, { capture: true }), 400);
      leave.current?.();
    };
    if (leave.current) document.addEventListener("pointerdown", onPointer, true);

    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("pointerdown", onPointer, true);
      inert.forEach((element) => element.removeAttribute("inert"));
      marked.forEach((element) => element.removeAttribute("data-dimmed"));
      window.setTimeout(
        () =>
          marked.forEach((element) => {
            if (!element.hasAttribute("data-dimmed")) element.removeAttribute("data-stage-ready");
          }),
        320,
      );
    };
  }, [ref, active]);
}
