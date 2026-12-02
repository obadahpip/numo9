"use client";

/**
 * The item's builds on the Bill of materials tab (H-08-T09, wireframe H-08.3): number, date,
 * quantity, location, the bill version used, total cost and status (Posted / Unbuilt with the
 * reason), a link to the build's stock movements and Unbuild… on a posted build.
 */
import { Badge, Button } from "@numo9/ui";
import Link from "next/link";

import { useFormatMessage } from "@/i18n";

import type { Build } from "./assemblyApi";
import { trimDecimal } from "./assemblyMath";
import { am } from "./assemblyMessages";

export function BuildsCard({
  org,
  builds,
  onUnbuild,
}: Readonly<{ org: string; builds: Build[]; onUnbuild: (build: Build) => void }>) {
  const fm = useFormatMessage();
  const cell = "px-2 py-2 align-middle";
  const head = `${cell} text-start font-semibold`;
  const end = `${cell} text-end tabular-nums`;
  return (
    <section
      aria-labelledby="bom-builds"
      className="flex flex-col gap-3 rounded-lg border border-border p-4"
      data-builds=""
    >
      <h2 id="bom-builds" className="text-lg font-semibold text-fg">
        {fm(am.buildsTitle)}
      </h2>
      {builds.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(am.noBuilds)}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-fg">
            <thead className="bg-surface-muted">
              <tr>
                <th className={head}>{fm(am.colNumber)}</th>
                <th className={head}>{fm(am.colDate)}</th>
                <th className={`${cell} text-end font-semibold`}>{fm(am.colQuantity)}</th>
                <th className={head}>{fm(am.colLocation)}</th>
                <th className={head}>{fm(am.colVersion)}</th>
                <th className={`${cell} text-end font-semibold`}>{fm(am.colTotal)}</th>
                <th className={head}>{fm(am.colStatus)}</th>
                <th className={head}>{fm(am.colActions)}</th>
              </tr>
            </thead>
            <tbody>
              {builds.map((build) => (
                <tr
                  key={build.id}
                  className="border-t border-border"
                  data-build={build.number || build.id}
                >
                  <td className={`${cell} font-mono`}>{build.number || fm(am.draftNumber)}</td>
                  <td className={cell}>{build.date}</td>
                  <td className={end}>{trimDecimal(build.quantity)}</td>
                  <td className={cell}>{build.location.name}</td>
                  <td className={cell}>{fm(am.versionShort, { version: build.bom.version })}</td>
                  <td className={end}>{build.total_cost}</td>
                  <td className={cell}>
                    <Badge
                      tone={
                        build.status === "posted"
                          ? "success"
                          : build.status === "reversed"
                            ? "neutral"
                            : "info"
                      }
                      data-build-status={build.status}
                    >
                      {fm(
                        build.status === "posted"
                          ? am.buildPosted
                          : build.status === "reversed"
                            ? am.buildReversed
                            : am.buildDraft,
                      )}
                    </Badge>
                    {build.status === "reversed" && build.reversal_reason ? (
                      <span className="ms-2 text-xs text-fg-muted">
                        {fm(am.reversedBecause, {
                          date: build.reversal_date ?? "",
                          reason: build.reversal_reason,
                        })}
                      </span>
                    ) : null}
                  </td>
                  <td className={cell}>
                    <div className="flex flex-wrap items-center gap-2">
                      {build.status !== "draft" ? (
                        <Link
                          href={`/o/${org}/inventory/${build.movements_url}`}
                          className="text-fg-link underline"
                        >
                          {fm(am.movementsLink, { number: build.number })}
                        </Link>
                      ) : null}
                      {build.status === "posted" ? (
                        <Button size="sm" onClick={() => onUnbuild(build)}>
                          {fm(am.unbuild)}
                        </Button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
