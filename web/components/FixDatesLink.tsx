"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, EstimatedDates } from "@/lib/api";

/** How many races still have estimated dates, with the way to fix them. Nothing when there are none. */
export function FixDatesLink({ version = 0 }: { version?: number }) {
  const [total, setTotal] = useState(0);
  useEffect(() => {
    let current = true;
    api<EstimatedDates>("/imports/dates").then((d) => { if (current) setTotal(d.total); }).catch(() => {});
    return () => { current = false; };
  }, [version]);
  if (!total) return null;
  return (
    <p className="muted small" style={{ margin: "8px 0 0" }}>
      {total.toLocaleString("en-US")} {total === 1 ? "race has an estimated date" : "races have estimated dates"}. <Link href="/import/dates">Fix Dates</Link>
    </p>
  );
}
