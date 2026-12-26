"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { LetterMark, Wordmark } from "@/components/Brand";
import { DemoBar } from "@/components/Demo";
import { api, ApiError, Me } from "@/lib/api";
import { syncAccountTheme, ThemePicker } from "@/components/Theme";
import { setDemoDay } from "@/lib/format";
import { imageUrl } from "@/lib/images";
import { PasswordForm } from "@/components/PasswordForm";
import { AgreeForm } from "@/components/Terms";

const MeContext = createContext<Me | null>(null);
export const useMe = () => useContext(MeContext);

/** wide: in the bar where there's room, and in the Coaches menu on phones and small tablets. */
type NavLink = { href: string; label: string; match?: string[]; exact?: boolean; wide?: boolean };

const LINKS: NavLink[] = [
  { href: "/", label: "Home", exact: true },
  { href: "/roster", label: "Roster", match: ["/roster", "/athletes"] },
  { href: "/meets", label: "Meets" },
  { href: "/workouts", label: "Workouts" },
  { href: "/track-record", label: "Track Record", wide: true },
];

/** Pages a coach opens now and then, kept in the Coaches menu so the bar holds only the everyday ones. */
const COACH_LINKS: NavLink[] = [
  { href: "/import", label: "Import" },
  { href: "/track-record", label: "Track Record", wide: true },
  { href: "/formulas", label: "Formulas" },
  { href: "/team", label: "Team Settings" },
];

const isOn = (l: NavLink, path: string) =>
  l.exact ? path === l.href : (l.match ?? [l.href]).some((m) => path === m || path.startsWith(m + "/"));

const OWNER_LINK: NavLink = { href: "/founding", label: "Founding Teams" };

function CoachesMenu({ path, links }: { path: string; links: NavLink[] }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => setOpen(false), [path]);
  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => { if (!wrap.current?.contains(e.target as Node)) setOpen(false); };
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    document.addEventListener("mousedown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <div className="nav-menu" ref={wrap}>
      <button type="button" ref={button} className={links.some((l) => !l.wide && isOn(l, path)) ? "active" : links.some((l) => isOn(l, path)) ? "tucked-active" : undefined}
        aria-expanded={open} aria-controls="coaches-menu" onClick={() => setOpen(!open)}>
        Coaches<span className="nav-caret" aria-hidden />
      </button>
      {open && (
        <div className="nav-pop" id="coaches-menu">
          {links.map((l) => {
            const on = isOn(l, path);
            return (
              <Link key={l.href} href={l.href} className={`${on ? "active" : ""}${l.wide ? " nav-tucked" : ""}`} aria-current={on ? "page" : undefined}
                onClick={() => setOpen(false)}>{l.label}</Link>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function initials(name: string) {
  const words = name.trim().split(/\s+/).filter((w) => /[A-Za-z0-9]/.test(w[0]));
  return (words.length > 1 ? words[0][0] + words[1][0] : (words[0] ?? "?").slice(0, 2)).toUpperCase();
}

export default function Shell({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");
  const path = usePathname() ?? "";

  useEffect(() => {
    api<Me>("/auth/me")
      .then((m) => { setDemoDay(m.demo_today ?? null); setMe(m); if (!m.demo_today) syncAccountTheme(m.theme); })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) window.location.href = "/login";
        else setError((e as Error).message); // still logged in, so say so instead of asking for the password
      });
    // The home page's editor announces a new logo or team name.
    const reload = () => api<Me>("/auth/me").then(setMe).catch(() => {});
    window.addEventListener("team-logo", reload);
    return () => window.removeEventListener("team-logo", reload);
  }, []);

  async function logout() {
    const demo = !!me?.demo_today;
    await api(demo ? "/demo/exit" : "/auth/logout", { method: "POST" });
    window.location.href = demo ? "/" : "/login";
  }

  if (!me && error) return <div className="page"><LoadError error={error} /></div>;
  if (!me) return <div className="page muted">Loading…</div>;
  if (me.temporary_password) {
    return (
      <div className="auth">
        <div className="center-card panel">
          <h1>Choose Your Password</h1>
          <p className="muted small">Your head coach gave you a temporary password. Choose your own to start using Gressen.</p>
          <PasswordForm email={me.email} currentLabel="Temporary Password" button="Save and Continue" onDone={setMe} />
          <p className="small" style={{ marginTop: 16 }}><button className="link" onClick={logout}>Logout</button></p>
        </div>
      </div>
    );
  }
  if (me.must_agree) return <AgreeForm me={me} onDone={setMe} logout={logout} />;
  return (
    <MeContext.Provider value={me}>
      {me.demo_today && <DemoBar today={me.demo_today} />}
      <nav className="nav">
        <div className="nav-top">
          <Link href="/" className="brand">
            <span className="app-name"><Wordmark /><LetterMark /></span>
            {me.team_logo
              // eslint-disable-next-line @next/next/no-img-element
              ? <img className="brand-mark brand-logo" src={imageUrl("logo", me.team_logo)} alt="" />
              : <span className="brand-mark" aria-hidden>{initials(me.team_name)}</span>}
            <span className="brand-name">{me.team_name}</span>
          </Link>
          <span className="spacer" />
          {!me.demo_today && <Link href="/account" className="muted small hide-mobile coach-name" title="Your account">{me.name}</Link>}
          <ThemePicker account={!me.demo_today} />
          <button className="secondary nowrap" style={{ padding: "6px 12px" }} onClick={logout}>{me.demo_today ? "Exit Demo" : "Logout"}</button>
        </div>
        <div className="nav-links">
          {LINKS.map((l) => {
            const on = isOn(l, path);
            return (
              <Link key={l.href} href={l.href} className={`${on ? "active" : ""}${l.wide ? " nav-roomy" : ""}`} aria-current={on ? "page" : undefined}>
                {l.label}
              </Link>
            );
          })}
          <CoachesMenu path={path} links={me.owner ? [...COACH_LINKS, OWNER_LINK] : COACH_LINKS} />
        </div>
      </nav>
      <main className="page">{children}</main>
    </MeContext.Provider>
  );
}
