"use client";

import { useEffect, useRef, useState } from "react";
import { DEFAULT_THEME, KEY, PRESETS, inkFor, type Mode, type Theme } from "@/lib/theme";

/*
 * Per-coach look: an accent color and light / dark / system mode, saved in
 * this browser (localStorage). THEME_SCRIPT runs in <head> before the page
 * paints so there's no flash of the default theme.
 */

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

  useEffect(() => setTheme(load()), []);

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
    try {
      localStorage.setItem(KEY, JSON.stringify(next));
    } catch {}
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
            <span>Saved on this device</span>
            <button type="button" className="link small" onClick={() => update(DEFAULT_THEME)}>Reset</button>
          </div>
        </div>
      )}
    </div>
  );
}
