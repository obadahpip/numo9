import type { Token } from "./tokens-lib.mjs";

export const TOKENS_FILE: string;
export const NOTE_TOKENS_FILE: string;
export const LIGHT_TOKENS_FILE: string;
export const TOKENS_CSS: string;
export const THEME_CSS: string;
export const WEB_TOKENS_FILE: string;
export const WEB_CSS: string;
export const DARK_TOKENS_FILE: string;
export const APPEARANCE_CSS: string;
export function loadTokens(file?: string): Token[];
export function build(options?: { check?: boolean }): { tokens: number; stale: string[] };
