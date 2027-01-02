"use client";

/**
 * The signed-in person (`GET /api/v1/me`): name and email for the account menu, whether they are
 * platform staff (the console link, landing in the console) and whether they must still set up
 * two-factor authentication. Cached for the page session; a failed call is not cached.
 */
import { useEffect, useState } from "react";

import { apiRequest } from "@/auth/client";

export const ME_URL = "/api/v1/me";

export interface Me {
  email: string;
  name: string;
  platform?: boolean;
  two_factor_setup_required?: boolean;
}

let cache: Promise<Me | null> | undefined;

export function loadMe(): Promise<Me | null> {
  cache ??= apiRequest<Me>(ME_URL)
    .then((result) => {
      if (result.status !== 200 || typeof result.body?.email !== "string") {
        cache = undefined;
        return null;
      }
      return result.body;
    })
    .catch(() => {
      cache = undefined;
      return null;
    });
  return cache;
}

export function resetMe(): void {
  cache = undefined;
}

export function useMe(): Me | null {
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => {
    let live = true;
    void loadMe().then((value) => {
      if (live) setMe(value);
    });
    return () => {
      live = false;
    };
  }, []);
  return me;
}

/**
 * "Dana Lee" → "DL"; what is in brackets doesn't count ("Dana Lee (test)"); falls back to the
 * first letter of the email.
 */
export function initialsOf(me: Pick<Me, "name" | "email">): string {
  const words = me.name
    .replace(/\([^)]*\)/g, " ")
    .split(/\s+/)
    .map((word) => word.replace(/^[^\p{L}\p{N}]+/u, ""))
    .filter(Boolean);
  const letters =
    words.length > 1
      ? `${words[0]?.[0] ?? ""}${words[words.length - 1]?.[0] ?? ""}`
      : (words[0]?.slice(0, 2) ?? me.email.slice(0, 1));
  return letters.toLocaleUpperCase();
}
