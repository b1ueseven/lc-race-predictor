"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { DEFAULT_THEME, KEY, PRESETS, inkFor, type Mode, type Theme } from "@/lib/theme";

/*
 * Per-coach look: an accent color and light / dark / system mode. Saved to the
 * coach's account (PUT /auth/theme) so it follows them to any computer, and
 * cached in this browser (localStorage) so THEME_SCRIPT can apply it in <head>
 * before the page paints, with no flash of the default theme.
 */

const CHANGED = "coach-theme-changed";

function valid(t: Partial<Theme> | null | undefined): t is Theme {
  return !!t && /^#[0-9a-f]{6}$/i.test(t.accent || "") && ["system", "light", "dark"].includes(t.mode as string);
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
    if (local.accent.toLowerCase() !== saved.accent.toLowerCase() || local.mode !== saved.mode) {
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
      accent: /^#[0-9a-f]{6}$/i.test(t.accent || "") ? t.accent : DEFAULT_THEME.accent,
      mode: ["system", "light", "dark"].includes(t.mode) ? t.mode : "system",
    };
  } catch {
    return DEFAULT_THEME;
  }
}

function apply(t: Theme) {
  const r = document.documentElement;
  const dark = t.mode === "dark" || (t.mode === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  r.dataset.theme = dark ? "dark" : "light";
  r.style.setProperty("--accent", t.accent);
  r.style.setProperty("--accent-ink", inkFor(t.accent));
}

export function ThemePicker({ compact = false }: { compact?: boolean }) {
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

  const isPreset = PRESETS.some((p) => p.hex.toLowerCase() === theme.accent.toLowerCase());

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
            <div className="title">Accent color</div>
            <div className="swatches">
              {PRESETS.map((p) => (
                <button key={p.hex} type="button" title={p.name} aria-label={p.name}
                  className={`swatch${p.hex.toLowerCase() === theme.accent.toLowerCase() ? " on" : ""}`}
                  style={{ background: p.hex }} onClick={() => update({ accent: p.hex })} />
              ))}
              <label className={`swatch custom${isPreset ? "" : " on"}`} title="Pick any color">
                <input type="color" value={theme.accent} aria-label="Custom color"
                  onChange={(e) => update({ accent: e.target.value })} />
              </label>
            </div>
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
            <span>Saved to your account</span>
            <button type="button" className="link small" onClick={() => update(DEFAULT_THEME)}>Reset</button>
          </div>
        </div>
      )}
    </div>
  );
}
