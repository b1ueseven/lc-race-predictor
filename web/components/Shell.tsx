"use client";

import Link from "next/link";
import { createContext, useContext, useEffect, useState } from "react";
import { api, Me } from "@/lib/api";

const MeContext = createContext<Me | null>(null);
export const useMe = () => useContext(MeContext);

export default function Shell({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    api<Me>("/auth/me")
      .then(setMe)
      .catch(() => (window.location.href = "/login"));
  }, []);

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }

  if (!me) return <div className="page muted">Loading…</div>;
  return (
    <MeContext.Provider value={me}>
      <nav className="nav">
        <div className="nav-top">
          <Link href="/roster" className="brand">{me.team_name}</Link>
          <span className="spacer" />
          <span className="muted small hide-mobile">{me.name}</span>
          <button className="link nowrap" onClick={logout}>Log out</button>
        </div>
        <div className="nav-links">
          <Link href="/roster">Roster</Link>
          <Link href="/formulas">Formulas</Link>
          <Link href="/import">Import</Link>
          <Link href="/team">Coaches</Link>
        </div>
      </nav>
      <main className="page">{children}</main>
    </MeContext.Provider>
  );
}
