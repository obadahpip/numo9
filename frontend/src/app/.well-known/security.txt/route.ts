import { securityTxt } from "@/security/securityTxt";

/** `/.well-known/security.txt` (S-03-T12, RFC 9116): plain text, computed per request. */
export const dynamic = "force-dynamic";

export function GET(): Response {
  return new Response(securityTxt(), {
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "public, max-age=86400",
    },
  });
}
