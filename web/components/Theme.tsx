"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { DEFAULT_ACCENT, DEFAULT_THEME, KEY, LAST_KEY, PRESETS, RANDOM_ACCENTS, VISIT_KEY, inkFor, shownAccent, type Mode, type Theme } from "@/lib/theme";

/*
 * Per-coach look: an accent color and light / dark / system mode. Saved to the
 * coach's account (PUT /auth/theme) so it follows them to any computer, and
 * cached in this browser (localStorage) so THEME_SCRIPT can apply it in <head>
 * before the page paints, with no flash of another color. Until a coach picks a
 * color, each visit to the site gets a random preset (see THEME_SCRIPT).
 */

const CHANGED = "coach-theme-changed";

const HEX = /^#[0-9a-f]{6}$/i;

function valid(t: Partial<Theme> | null | undefined): t is Theme {
  return !!t && (t.accent === null || HEX.test(t.accent || "")) && ["system", "light", "dark"].includes(t.mode as string);
}

function store(t: Theme) {
  try {
    localStorage.setItem(KEY, JSON.stringify(t));
  } catch {}
}

/**
 * After login: use the theme saved on the account. If the account has none yet,
 * save this browser's choice to it so the next computer gets it.
 */
export function syncAccountTheme(saved: Theme | null | undefined) {
  if (valid(saved)) {
    const local = load();
    if (local.accent?.toLowerCase() !== saved.accent?.toLowerCase() || local.mode !== saved.mode) {
      store(saved);
      apply(saved);
      window.dispatchEvent(new Event(CHANGED));
    }
    return;
  }
  let hasLocal = false;
  try { hasLocal = !!localStorage.getItem(KEY); } catch {}
  if (hasLocal) api("/auth/theme", { method: "PUT", json: load() }).catch(() => {});
}

function load(): Theme {
  try {
    const t = JSON.parse(localStorage.getItem(KEY) || "{}");
    return {
      accent: HEX.test(t.accent || "") ? t.accent : null,
      mode: ["system", "light", "dark"].includes(t.mode) ? t.mode : "system",
    };
  } catch {
    return DEFAULT_THEME;
  }
}

/** This visit's random color. THEME_SCRIPT normally picked it already; fresh picks a new one (Reset). */
function visitColor(fresh = false): string {
  try {
    const now = sessionStorage.getItem(VISIT_KEY) || "";
    if (!fresh && HEX.test(now)) return now;
    const last = localStorage.getItem(LAST_KEY);
    const from = RANDOM_ACCENTS.filter((c) => c !== last);
    const next = from[Math.floor(Math.random() * from.length)];
    sessionStorage.setItem(VISIT_KEY, next);
    localStorage.setItem(LAST_KEY, next);
    return next;
  } catch {
    return RANDOM_ACCENTS[0];
  }
}

function apply(t: Theme) {
  const r = document.documentElement;
  const dark = t.mode === "dark" || (t.mode === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  r.dataset.theme = dark ? "dark" : "light";
  const accent = shownAccent(t.accent ?? visitColor(), dark);
  r.style.setProperty("--accent", accent);
  r.style.setProperty("--accent-ink", inkFor(accent));
  if (t.accent) r.style.setProperty("--accent-picked", t.accent);
  else r.style.removeProperty("--accent-picked");
}

export function ThemePicker({ compact = false, account = false }: { compact?: boolean; account?: boolean }) {
  const [open, setOpen] = useState(false);
  const [theme, setTheme] = useState<Theme>(DEFAULT_THEME);
  const wrap = useRef<HTMLDivElement>(null);
  const saveTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => {
    setTheme(load());
    const on = () => setTheme(load());
    window.addEventListener(CHANGED, on);
    return () => window.removeEventListener(CHANGED, on);
  }, []);

  // Follow the device when set to "system".
  useEffect(() => {
    if (theme.mode !== "system") return;
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const on = () => apply(theme);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, [theme]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !wrap.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  function update(patch: Partial<Theme>) {
    const next = { ...theme, ...patch };
    setTheme(next);
    apply(next);
    store(next);
    // Save to the account (quietly: the theme still works on this device if it fails).
    clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => api("/auth/theme", { method: "PUT", json: next }).catch(() => {}), 400);
  }

  const picked = theme.accent?.toLowerCase();
  const isCustom = !!picked && !PRESETS.some((p) => p.hex.toLowerCase() === picked);

  return (
    <div className="theme-wrap" ref={wrap}>
      <button type="button" className="ghost theme-btn" onClick={() => setOpen(!open)}
        aria-expanded={open} aria-label="Theme" title="Theme">
        <span className="theme-dot" />
        {!compact && <span className="hide-mobile">Theme</span>}
      </button>
      {open && (
        <div className="theme-pop" role="dialog" aria-label="Theme">
          <div>
            <div className="title">Accent Color</div>
            <div className="swatches">
              {PRESETS.map((p) => (
                <button key={p.hex} type="button" title={p.name} aria-label={p.name}
                  className={`swatch${p.hex.toLowerCase() === picked ? " on" : ""}`}
                  style={{ background: p.hex }} onClick={() => update({ accent: p.hex })} />
              ))}
              <label className={`swatch custom${isCustom ? " on" : ""}`} title="Pick any color">
                <input type="color" value={theme.accent ?? DEFAULT_ACCENT} aria-label="Custom color"
                  onChange={(e) => update({ accent: e.target.value })} />
              </label>
            </div>
            {!picked && <div className="small muted" style={{ marginTop: 10 }}>You get a new color each visit until you pick one.</div>}
          </div>
          <div>
            <div className="title">Appearance</div>
            <div className="segmented">
              {(["light", "dark", "system"] as Mode[]).map((m) => (
                <button key={m} type="button" className={theme.mode === m ? "on" : ""} onClick={() => update({ mode: m })}>
                  {m === "system" ? "Auto" : m[0].toUpperCase() + m.slice(1)}
                </button>
              ))}
            </div>
          </div>
          <div className="row between small muted">
            <span>{account ? "Saved to your account" : "Saved on this device"}</span>
            <button type="button" className="link small" onClick={() => { visitColor(true); update(DEFAULT_THEME); }}>Reset</button>
          </div>
        </div>
      )}
    </div>
  );
}
