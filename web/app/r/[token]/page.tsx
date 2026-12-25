"use client";

// A shared athlete report, opened from a link. No login: the link itself is the key, and the
// server answers 404 once a coach turns it off or it expires.

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { AthleteReport } from "@/components/AthleteReport";
import { api, canRetry, Report } from "@/lib/api";

export default function SharedReport() {
  const { token } = useParams<{ token: string }>();
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Report>(`/share/${encodeURIComponent(token)}`).then((r) => {
      setReport(r);
      document.title = `${r.athlete.name} · Athlete Report`;
    }).catch((e) => setError(e.message));
  }, [token]);

  if (error) {
    return (
      <div className="auth">
        <div className="panel center-card" style={{ textAlign: "center" }}>
          <h1>{canRetry(error) ? "Report Didn't Load" : "Report Not Available"}</h1>
          {canRetry(error) ? <LoadError error={error} /> : <p className="muted" style={{ marginBottom: 0 }}>{error}</p>}
        </div>
      </div>
    );
  }
  if (!report) return <div className="page muted">Loading…</div>;
  return (
    <div className="public-page">
      <div className="public-bar no-print">
        <span className="muted small">Shared athlete report</span>
        <button className="secondary" onClick={() => window.print()}>Print / Save PDF</button>
      </div>
      <AthleteReport r={report} />
    </div>
  );
}
