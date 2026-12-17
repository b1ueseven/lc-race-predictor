// Shared by the <head> theme script (server) and the picker (client).

export type Mode = "system" | "light" | "dark";
export type Theme = { accent: string; mode: Mode };

export const KEY = "coach-theme";
export const DEFAULT_THEME: Theme = { accent: "#6366f1", mode: "system" };

export const PRESETS: { name: string; hex: string }[] = [
  { name: "Indigo", hex: "#6366f1" },
  { name: "Violet", hex: "#8b5cf6" },
  { name: "Blue", hex: "#2563eb" },
  { name: "Sky", hex: "#0ea5e9" },
  { name: "Teal", hex: "#0d9488" },
  { name: "Green", hex: "#16a34a" },
  { name: "Lime", hex: "#84cc16" },
  { name: "Amber", hex: "#f59e0b" },
  { name: "Orange", hex: "#ea580c" },
  { name: "Red", hex: "#dc2626" },
  { name: "Pink", hex: "#db2777" },
];

// Kept as plain ES5 inside a string so it can be inlined in <head>.
export const THEME_SCRIPT = `(function(){try{
var t=JSON.parse(localStorage.getItem(${JSON.stringify(KEY)})||"{}");
var a=/^#[0-9a-f]{6}$/i.test(t.accent||"")?t.accent:${JSON.stringify(DEFAULT_THEME.accent)};
var m=t.mode||"system";
var d=m==="dark"||(m==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);
var r=document.documentElement;
r.dataset.theme=d?"dark":"light";
r.style.setProperty("--accent",a);
function L(h){var c=parseInt(h.slice(1),16),v=[c>>16&255,c>>8&255,c&255].map(function(x){x/=255;return x<=.03928?x/12.92:Math.pow((x+.055)/1.055,2.4)});return .2126*v[0]+.7152*v[1]+.0722*v[2]}
var l=L(a);r.style.setProperty("--accent-ink",(1.05/(l+.05))>=2.5?"#ffffff":"#0b0b0c");
}catch(e){}})();`;

function luminance(hex: string) {
  const c = parseInt(hex.slice(1), 16);
  const v = [(c >> 16) & 255, (c >> 8) & 255, c & 255].map((x) => {
    x /= 255;
    return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
}

/** Text color on a solid accent fill. */
export function inkFor(hex: string) {
  const l = luminance(hex);
  // White unless it is really hard to read (amber, lime, very light picks).
  return 1.05 / (l + 0.05) >= 2.5 ? "#ffffff" : "#0b0b0c";
}
