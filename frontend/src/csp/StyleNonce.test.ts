import { describe, expect, it } from "vitest";

import { withStyleNonce } from "./StyleNonce";

describe("withStyleNonce", () => {
  it("puts the nonce on the first style element only", () => {
    const html = "<html><head><style>p{}</style></head><body><style>x{}</style></body></html>";
    expect(withStyleNonce(html, "abc+/=")).toBe(
      '<html><head><style nonce="abc+/=">p{}</style></head><body><style>x{}</style></body></html>',
    );
  });

  it("leaves the document alone without a usable nonce", () => {
    expect(withStyleNonce("<style>p{}</style>", undefined)).toBe("<style>p{}</style>");
    expect(withStyleNonce("<style>p{}</style>", '"><script>')).toBe("<style>p{}</style>");
  });
});
