/**
 * The email typed on the home page, handed to the first step of the sign-up. It stays in memory
 * for the one navigation between the two: never in the address, never stored in the browser.
 */
let typed: string | null = null;

export function handOverEmail(email: string): void {
  typed = email.trim() || null;
}

/** The handed-over email, once. */
export function takeEmail(): string | null {
  const email = typed;
  typed = null;
  return email;
}
