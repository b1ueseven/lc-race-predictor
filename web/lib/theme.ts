// Shared by the <head> theme script (server) and the picker (client).

export type Mode = "system" | "light" | "dark";
/** accent null: the coach hasn't picked a color, so each visit gets a random one. */
export type Theme = { accent: string | null; mode: Mode };

export const KEY = "coach-theme";
export const DEFAULT_THEME: Theme = { accent: null, mode: "system" };
/** This visit's random color: sessionStorage, so it holds from page to page and goes when the tab closes. */
export const VISIT_KEY = "coach-theme-visit";
/** The last visit's color (localStorage), so two visits in a row never look the same. */
export const LAST_KEY = "coach-theme-last";
/** Athlete reports keep one color for anyone who hasn't picked their own (also in globals.css, .report). */
const REPORT_ACCENT = "#6366f1";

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

/** Random picks leave out Lime and Amber: links in them are hard to read on white. */
export const RANDOM_ACCENTS = PRESETS.filter((p) => p.name !== "Lime" && p.name !== "Amber").map((p) => p.hex);

// Kept as plain ES5 inside a string so it can be inlined in <head>.
export const THEME_SCRIPT = `(function(){try{
var t=JSON.parse(localStorage.getItem(${JSON.stringify(KEY)})||"{}");
var H=/^#[0-9a-f]{6}$/i,s=H.test(t.accent||""),a=t.accent;
if(!s&&location.pathname.indexOf("/r/")===0)a=${JSON.stringify(REPORT_ACCENT)};
else if(!s){a=sessionStorage.getItem(${JSON.stringify(VISIT_KEY)})||"";if(!H.test(a)){
var last=localStorage.getItem(${JSON.stringify(LAST_KEY)}),c=${JSON.stringify(RANDOM_ACCENTS)}.filter(function(x){return x!==last});
a=c[Math.floor(Math.random()*c.length)];
sessionStorage.setItem(${JSON.stringify(VISIT_KEY)},a);localStorage.setItem(${JSON.stringify(LAST_KEY)},a)}}
var m=t.mode||"system";
var d=m==="dark"||(m==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);
var r=document.documentElement;
r.dataset.theme=d?"dark":"light";
r.style.setProperty("--accent",a);
if(s)r.style.setProperty("--accent-picked",a);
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
