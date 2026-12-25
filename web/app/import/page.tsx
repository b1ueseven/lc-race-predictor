"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { FixDatesLink } from "@/components/FixDatesLink";
import ImportMeet from "@/components/ImportMeet";
import ImportSeason from "@/components/ImportSeason";
import ImportSpreadsheet from "@/components/ImportSpreadsheet";
import { PageTop } from "@/components/PageTop";
import Shell from "@/components/Shell";

type From = "athletic" | "meet" | "spreadsheet";
const CHOICES: { key: From; title: string; text: string }[] = [
  { key: "athletic", title: "A Season from Athletic.net", text: "Every athlete's races in one paste. Paste it again each week to add what's new. Needs their paid plan." },
  { key: "meet", title: "One Meet's Results", text: "Paste a results page from Athletic.net or a timing site. Free, and every race gets its real date." },
  { key: "spreadsheet", title: "A Spreadsheet", text: "Race results, roster, workouts or mileage, from Excel, Google Sheets or a CSV file." },
];

function ImportPage() {
  const [from, setFrom] = useState<From | null>(null);
  const [handed, setHanded] = useState("");
  // Links from other pages, and the old /import/athletic address, can open one directly.
  useEffect(() => {
    const asked = new URLSearchParams(window.location.search).get("from");
    if (asked === "athletic" || asked === "meet" || asked === "spreadsheet") setFrom(asked);
  }, []);

  return (
    <div className="stack">
      <PageTop title="Import" sub="Bring in what you already have." />
      <section>
        <h2>What Are You Bringing In?</h2>
        <div className="import-kinds">
          {CHOICES.map((c) => (
            <button type="button" key={c.key} className="import-kind" aria-pressed={from === c.key} onClick={() => { setHanded(""); setFrom(c.key); }}>
              <b>{c.title}</b>
              <span className="muted small">{c.text}</span>
            </button>
          ))}
        </div>
        <p className="muted small" style={{ margin: "12px 0 0" }}>
          Your meet schedule comes in on <Link href="/meets/import">Import Meets</Link>. One athlete&apos;s races can also be imported on their own page.
        </p>
        <FixDatesLink />
      </section>
      {from === "athletic" && <ImportSeason key={handed} handed={handed} />}
      {from === "meet" && <ImportMeet />}
      {from === "spreadsheet" && <ImportSpreadsheet onSeason={(text) => { setHanded(text); setFrom("athletic"); }} />}
    </div>
  );
}

export default function Page() {
  return <Shell><ImportPage /></Shell>;
}
