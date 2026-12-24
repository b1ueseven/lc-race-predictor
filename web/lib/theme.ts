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
/** The app's own color, for athlete reports when the viewer hasn't picked one (also in globals.css). */
export const DEFAULT_ACCENT = "#1d3b6f";

export const PRESETS: { name: string; hex: string }[] = [
  { name: "Navy", hex: DEFAULT_ACCENT },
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

/**
 * Random picks leave out Lime and Amber (links in them are hard to read on white),
 * and Indigo and Violet (the purple most AI sites use). Coaches can still pick them.
 */
const NOT_RANDOM = ["Lime", "Amber", "Indigo", "Violet"];
export const RANDOM_ACCENTS = PRESETS.filter((p) => !NOT_RANDOM.includes(p.name)).map((p) => p.hex);

/** About 3:1 against the dark panel, so navy blocks, tabs and lines still show in dark mode. */
const MIN_DARK_LUMINANCE = 0.12;
/** One step (8%) toward white, for the head script. Same as lighter() below. */
const LIGHTER = `(function(h){var c=parseInt(h.slice(1),16);return "#"+[c>>16&255,c>>8&255,c&255].map(function(x){return ("0"+Math.round(x+(255-x)*.08).toString(16)).slice(-2)}).join("")})`;

// Kept as plain ES5 inside a string so it can be inlined in <head>.
export const THEME_SCRIPT = `(function(){try{
var t=JSON.parse(localStorage.getItem(${JSON.stringify(KEY)})||"{}");
var H=/^#[0-9a-f]{6}$/i,s=H.test(t.accent||""),a=t.accent;
if(!s&&location.pathname.indexOf("/r/")===0)a=${JSON.stringify(DEFAULT_ACCENT)};
else if(!s){a=sessionStorage.getItem(${JSON.stringify(VISIT_KEY)})||"";if(!H.test(a)){
var last=localStorage.getItem(${JSON.stringify(LAST_KEY)}),c=${JSON.stringify(RANDOM_ACCENTS)}.filter(function(x){return x!==last});
a=c[Math.floor(Math.random()*c.length)];
sessionStorage.setItem(${JSON.stringify(VISIT_KEY)},a);localStorage.setItem(${JSON.stringify(LAST_KEY)},a)}}
var m=t.mode||"system";
var d=m==="dark"||(m==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);
var r=document.documentElement;
r.dataset.theme=d?"dark":"light";
if(s)r.style.setProperty("--accent-picked",a);
function L(h){var c=parseInt(h.slice(1),16),v=[c>>16&255,c>>8&255,c&255].map(function(x){x/=255;return x<=.03928?x/12.92:Math.pow((x+.055)/1.055,2.4)});return .2126*v[0]+.7152*v[1]+.0722*v[2]}
while(d&&L(a)<${MIN_DARK_LUMINANCE})a=${LIGHTER}(a);
r.style.setProperty("--accent",a);
var l=L(a);r.style.setProperty("--accent-ink",(1.05/(l+.05))>=4.5?"#ffffff":"#000000");
}catch(e){}})();`;

function luminance(hex: string) {
  const c = parseInt(hex.slice(1), 16);
  const v = [(c >> 16) & 255, (c >> 8) & 255, c & 255].map((x) => {
    x /= 255;
    return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
}

function lighter(hex: string) {
  const c = parseInt(hex.slice(1), 16);
  return "#" + [(c >> 16) & 255, (c >> 8) & 255, c & 255]
    .map((x) => Math.round(x + (255 - x) * 0.08).toString(16).padStart(2, "0")).join("");
}

/** The accent as painted: very dark colors are lightened in dark mode so they stay visible. */
export function shownAccent(hex: string, dark: boolean) {
  while (dark && luminance(hex) < MIN_DARK_LUMINANCE) hex = lighter(hex);
  return hex;
}

/** Text color on a solid accent fill. */
export function inkFor(hex: string) {
  const l = luminance(hex);
  // White where it reads clearly at any size, since page names and buttons sit on the color. Black on the brighter picks.
  return 1.05 / (l + 0.05) >= 4.5 ? "#ffffff" : "#000000";
}
