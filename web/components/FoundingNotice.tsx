"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useMe } from "@/components/Shell";
import { api } from "@/lib/api";
import { FoundingView } from "@/lib/founding";

/** On the owner's Home: coaches waiting for an answer, while there are spots to give. */
export default function FoundingNotice() {
  const owner = !!useMe()?.owner;
  const [view, setView] = useState<FoundingView | null>(null);
  useEffect(() => { if (owner) api<FoundingView>("/founding").then(setView).catch(() => {}); }, [owner]);
  const n = view?.waiting.length ?? 0;
  if (!view || !n || view.taken >= view.spots) return null;
  return (
    <div className="panel next-meet">
      <div style={{ minWidth: 0 }}>
        <h2 style={{ margin: 0 }}>{n} Founding Team {n === 1 ? "Request" : "Requests"}</h2>
        <div className="small">{view.waiting.slice(0, 3).map((r) => r.team_name).join(", ")}{n > 3 && ` and ${n - 3} more`}</div>
      </div>
      <Link href="/founding"><button type="button">Review</button></Link>
    </div>
  );
}
