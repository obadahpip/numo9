"use client";

import {
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
  type Ref,
  type WheelEvent,
} from "react";

import { cn } from "../primitives/cn";

/** How much of a pull past the edge is let through: less with every pixel, never all of it. */
export const give = (distance: number, width: number): number =>
  (1 - 1 / ((distance * 0.55) / width + 1)) * width;

/** The pull that `give` turns into `moved` (picks a strip up again where it is). */
export const take = (moved: number, width: number): number =>
  (moved * width) / (0.55 * (width - moved));

export interface RubberRailHandle {
  /** Move on by about two items; at the end the strip gives and comes back. */
  nudge: (direction: 1 | -1) => void;
  /** Bring a child fully into view, with room for the `width` it is about to grow to. */
  reveal: (child: HTMLElement, width?: number) => void;
  /** Back inside the edges. */
  settle: () => void;
}

export interface RubberRailProps {
  children: ReactNode;
  /** The strip stays still (one of its items has grown). */
  locked?: boolean;
  handle?: Ref<RubberRailHandle>;
  /** The strip is a list: the children are `<li>`s. */
  list?: boolean;
  className?: string;
  trackClassName?: string;
}

/**
 * A strip that can be pulled with the finger or the mouse (Z-03). Past its edge every pixel moves
 * it a little less, like rubber, and it springs back; let go while moving and it runs on. Focus
 * moving into an item brings it into view, so the keyboard needs nothing else.
 */
export function RubberRail({
  children,
  locked = false,
  handle,
  list = false,
  className,
  trackClassName,
}: RubberRailProps) {
  const rail = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLElement>(null);
  const Track = list ? "ul" : "div";
  const x = useRef(0);
  const speed = useRef(0);
  const frame = useRef(0);
  const swallowClick = useRef(false);
  const drag = useRef<{
    id: number;
    start: number;
    from: number;
    moving: boolean;
    last: number;
    at: number;
    speed: number;
  } | null>(null);

  const room = useCallback(() => {
    if (!rail.current) return 0;
    const style = getComputedStyle(rail.current);
    return (
      rail.current.clientWidth -
      (parseFloat(style.paddingInlineStart) || 0) -
      (parseFloat(style.paddingInlineEnd) || 0)
    );
  }, []);
  const end = useCallback(() => Math.min(0, room() - (track.current?.offsetWidth ?? 0)), [room]);
  const hold = useCallback((to: number) => Math.max(end(), Math.min(0, to)), [end]);
  const put = useCallback(() => {
    if (track.current) track.current.style.transform = `translate3d(${x.current.toFixed(2)}px,0,0)`;
  }, []);

  const spring = useCallback(
    (to: number, from: number) => {
      cancelAnimationFrame(frame.current);
      const still =
        typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (still) {
        x.current = to;
        put();
        return;
      }
      let last = performance.now();
      speed.current = from;
      const tick = (now: number) => {
        let left = Math.min(0.032, (now - last) / 1000);
        last = now;
        for (; left > 0; left -= 0.004) {
          const step = Math.min(0.004, left);
          speed.current += (-190 * (x.current - to) - 24 * speed.current) * step;
          x.current += speed.current * step;
        }
        if (Math.abs(x.current - to) < 0.3 && Math.abs(speed.current) < 6) {
          x.current = to;
          put();
          return;
        }
        put();
        frame.current = requestAnimationFrame(tick);
      };
      frame.current = requestAnimationFrame(tick);
    },
    [put],
  );

  const settle = useCallback(() => spring(hold(x.current), 0), [hold, spring]);
  const reveal = useCallback(
    (child: HTMLElement, width?: number) => {
      const size = Math.min(width ?? child.offsetWidth, room());
      const low = -child.offsetLeft;
      const high = room() - child.offsetLeft - size;
      const to = Math.min(Math.max(x.current, low), Math.max(low, high));
      spring(width === undefined ? hold(to) : to, 0);
    },
    [hold, room, spring],
  );

  useImperativeHandle(
    handle,
    () => ({
      nudge: (direction) => {
        const to = hold(x.current - direction * Math.max(240, room() * 0.45));
        const stuck = Math.abs(to - x.current) < 2;
        spring(to, stuck ? -direction * 1150 : 0);
      },
      reveal,
      settle,
    }),
    [hold, reveal, room, settle, spring],
  );

  useEffect(() => {
    const onResize = () => {
      x.current = hold(x.current);
      put();
    };
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      cancelAnimationFrame(frame.current);
    };
  }, [hold, put]);

  const flat = (at: number) => {
    const width = room();
    const low = end();
    if (at > 0) return take(at, width);
    return at < low ? low - take(low - at, width) : at;
  };
  const bend = (raw: number) => {
    const width = room();
    const low = end();
    if (raw > 0) return give(raw, width);
    return raw < low ? low - give(low - raw, width) : raw;
  };

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.button || locked) return;
    cancelAnimationFrame(frame.current);
    swallowClick.current = false;
    drag.current = {
      id: event.pointerId,
      start: event.clientX,
      from: flat(x.current),
      moving: false,
      last: event.clientX,
      at: performance.now(),
      speed: 0,
    };
  };
  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const held = drag.current;
    if (!held || held.id !== event.pointerId) return;
    const moved = event.clientX - held.start;
    if (!held.moving) {
      if (Math.abs(moved) < 5) return;
      held.moving = true;
      swallowClick.current = true;
      event.currentTarget.setPointerCapture(held.id);
      event.currentTarget.dataset.dragging = "true";
    }
    const now = performance.now();
    held.speed = ((event.clientX - held.last) / Math.max(8, now - held.at)) * 1000;
    held.last = event.clientX;
    held.at = now;
    x.current = bend(held.from + moved);
    put();
  };
  const onPointerEnd = (event: ReactPointerEvent<HTMLDivElement>) => {
    const held = drag.current;
    drag.current = null;
    delete event.currentTarget.dataset.dragging;
    if (!held) return;
    if (!held.moving) {
      if (x.current !== hold(x.current)) settle();
      return;
    }
    const stopped = event.type === "pointercancel" || performance.now() - held.at > 60;
    const pace = stopped ? 0 : held.speed;
    spring(hold(x.current + pace * 0.24), pace);
    window.setTimeout(() => {
      swallowClick.current = false;
    }, 0);
  };
  const onWheel = (event: WheelEvent<HTMLDivElement>) => {
    if (locked || Math.abs(event.deltaX) <= Math.abs(event.deltaY)) return;
    cancelAnimationFrame(frame.current);
    x.current = hold(x.current - event.deltaX);
    put();
  };

  return (
    <div
      ref={rail}
      data-rubber-rail=""
      data-locked={locked ? "true" : undefined}
      className={cn("n9-rail", className)}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerEnd}
      onPointerCancel={onPointerEnd}
      onWheel={onWheel}
      onClickCapture={(event) => {
        if (!swallowClick.current) return;
        swallowClick.current = false;
        event.preventDefault();
        event.stopPropagation();
      }}
      onDragStart={(event) => event.preventDefault()}
      onFocusCapture={(event) => {
        if (locked || drag.current) return;
        const item = Array.from(track.current?.children ?? []).find((child) =>
          child.contains(event.target as Node),
        );
        if (item instanceof HTMLElement) reveal(item);
      }}
    >
      <Track
        ref={(element: HTMLElement | null) => {
          track.current = element;
        }}
        className={cn("n9-rail-track", trackClassName)}
      >
        {children}
      </Track>
    </div>
  );
}
