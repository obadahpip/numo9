"use client";

import { useEffect } from "react";

import { rememberFirstTouch } from "@/auth/attribution";

/**
 * Remembers where the visit came from (Q-02-T06): on the first website page of a tab, the UTM
 * parameters, referral / promo code, external referrer and landing path go to `sessionStorage`
 * (no cookie; gone with the tab). Sign-up funnels and lead forms send it. Renders nothing.
 */
export function FirstTouch() {
  useEffect(() => {
    rememberFirstTouch();
  }, []);
  return null;
}
