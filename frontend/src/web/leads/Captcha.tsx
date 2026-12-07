"use client";

import { useEffect, useRef } from "react";

import type { CaptchaProvider } from "@/security/csp";

import type { CaptchaConfig } from "./captchaConfig";

/**
 * The lead forms' CAPTCHA widget (Q-02-T07): Cloudflare Turnstile or hCaptcha, loaded only when a
 * provider and a public site key are configured (`NUMO9_CAPTCHA_PROVIDER`,
 * `NUMO9_CAPTCHA_SITE_KEY`, passed in by the page) — otherwise nothing renders and the server does
 * not ask for a token (development). The token goes to `onToken`; an expired token clears it.
 * Both providers render explicitly into the container and pick the visitor's language.
 */
interface Widget {
  render: (element: HTMLElement, options: Record<string, unknown>) => string | number;
  reset?: (id?: string | number) => void;
}

const SCRIPTS: Record<CaptchaProvider, { src: string; global: "turnstile" | "hcaptcha" }> = {
  turnstile: {
    src: "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit",
    global: "turnstile",
  },
  hcaptcha: { src: "https://js.hcaptcha.com/1/api.js?render=explicit", global: "hcaptcha" },
};

const loading = new Map<string, Promise<void>>();

function load(src: string): Promise<void> {
  const known = loading.get(src);
  if (known) return known;
  const promise = new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = src;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("captcha script"));
    document.head.appendChild(script);
  });
  loading.set(src, promise);
  return promise;
}

export function Captcha({
  config,
  language,
  onToken,
  resetKey = 0,
}: {
  config: CaptchaConfig | null;
  language: string;
  onToken: (token: string) => void;
  /** Change it to ask for a fresh token (after a refused submission). */
  resetKey?: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const widget = useRef<string | number | null>(null);
  const tokenRef = useRef(onToken);
  tokenRef.current = onToken;

  useEffect(() => {
    if (!config || !box.current) return;
    let cancelled = false;
    const { src, global } = SCRIPTS[config.provider];
    void load(src)
      .then(() => {
        const api = (window as unknown as Record<string, Widget | undefined>)[global];
        if (cancelled || !api || !box.current || widget.current !== null) return;
        widget.current = api.render(box.current, {
          sitekey: config.siteKey,
          callback: (token: string) => tokenRef.current(token),
          "expired-callback": () => tokenRef.current(""),
          ...(config.provider === "turnstile" ? { language } : { hl: language }),
        });
      })
      .catch(() => undefined); // blocked script: the server's answer explains what to do
    return () => {
      cancelled = true;
    };
  }, [config, language]);

  useEffect(() => {
    if (!config || resetKey === 0 || widget.current === null) return;
    const api = (window as unknown as Record<string, Widget | undefined>)[
      SCRIPTS[config.provider].global
    ];
    api?.reset?.(widget.current);
    tokenRef.current("");
  }, [config, resetKey]);

  if (!config) return null;
  return <div ref={box} data-testid="lead-captcha" className="min-h-[65px]" />;
}
