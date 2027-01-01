"use client";

import { NoteStrip, type StripNote } from "@numo9/ui/craft";
import Link from "next/link";
import { useState } from "react";

/** The product notes of the home page in the browser: the first one starts open (Z-03). */
export function OpenStrip({ labelledBy, notes }: { labelledBy: string; notes: StripNote[] }) {
  const [open, setOpen] = useState<string | null>(notes[0]?.key ?? null);
  return (
    <NoteStrip
      size="web"
      labelledBy={labelledBy}
      notes={notes}
      open={open}
      onOpenChange={setOpen}
      linkComponent={Link}
    />
  );
}
