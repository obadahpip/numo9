import { redirect } from "next/navigation";

/** `/console/operations` opens its first page, Monitoring (S-04-T12). */
export default function ConsoleOperationsPage() {
  redirect("/console/operations/monitoring");
}
