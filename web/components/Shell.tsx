"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { api, Me } from "@/lib/api";
import { syncAccountTheme, ThemePicker } from "@/components/Theme";

const MeContext = createContext<Me | null>(null);
export const useMe = () => useContext(MeContext);

const LINKS = [
  { href: "/roster", label: "Roster", match: ["/roster", "/athletes"] },
  { href: "/meets", label: "Meets" },
  { href: "/formulas", label: "Formulas" },
  { href: "/import", label: "Import" },
  { href: "/team", label: "Coaches" },
];

export function initials(name: string) {
  const words = name.trim().split(/\s+/).filter((w) => /[A-Za-z0-9]/.test(w[0]));
  return (words.length > 1 ? words[0][0] + words[1][0] : (words[0] ?? "?").slice(0, 2)).toUpperCase();
}

export default function Shell({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const path = usePathname() ?? "";

  useEffect(() => {
    api<Me>("/auth/me")
      .then((m) => { setMe(m); syncAccountTheme(m.theme); })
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
          <Link href="/roster" className="brand">
            <span className="brand-mark" aria-hidden>{initials(me.team_name)}</span>
            <span className="brand-name">{me.team_name}</span>
          </Link>
          <span className="spacer" />
          <span className="muted small hide-mobile">{me.name}</span>
          <ThemePicker />
          <button className="secondary nowrap" style={{ padding: "6px 12px" }} onClick={logout}>Log Out</button>
        </div>
        <div className="nav-links">
          {LINKS.map((l) => {
            const on = (l.match ?? [l.href]).some((m) => path === m || path.startsWith(m + "/"));
            return (
              <Link key={l.href} href={l.href} className={on ? "active" : undefined} aria-current={on ? "page" : undefined}>
                {l.label}
              </Link>
            );
          })}
        </div>
      </nav>
      <main className="page">{children}</main>
    </MeContext.Provider>
  );
}
