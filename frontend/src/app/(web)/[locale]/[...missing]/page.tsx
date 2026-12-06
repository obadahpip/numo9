import { notFound } from "next/navigation";

/** Any unknown path under /en or /fr → the website 404 (Q-01-T20), inside the website layout. */
export default function MissingWebPage(): never {
  notFound();
}
