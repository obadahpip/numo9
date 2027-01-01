/** The public contact address, when configured (a plain address; anything else is ignored). */
export function contactEmail(raw = process.env.NUMO9_CONTACT_EMAIL): string | null {
  const value = raw?.trim() ?? "";
  return /^[^\s@<>"]+@[^\s@<>"]+\.[a-z]{2,}$/i.test(value) ? value : null;
}
