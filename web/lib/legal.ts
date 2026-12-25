/** Just enough Markdown for the Terms of Use and Privacy Policy: headings, paragraphs, lists, **bold** and links. */
export type LegalBlock = { kind: "h1" | "h2" | "h3" | "p"; text: string } | LegalList;
type LegalList = { kind: "ul" | "ol"; items: string[] };
export type Piece = { text: string; bold?: boolean; href?: string };

export function legalBlocks(source: string): LegalBlock[] {
  const out: LegalBlock[] = [];
  let open = false;  // whether the next plain line continues the last block
  for (const raw of source.split(/\r?\n/)) {
    const line = raw.trim();
    const last = out[out.length - 1];
    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    const item = line.match(/^(?:([-*])|\d+\.)\s+(.+)$/);
    if (!line) { open = false; continue; }
    if (heading) { out.push({ kind: `h${heading[1].length}` as "h1" | "h2" | "h3", text: heading[2] }); open = false; continue; }
    if (item) {
      const kind = item[1] ? "ul" : "ol";
      if (last?.kind === kind) last.items.push(item[2]);
      else out.push({ kind, items: [item[2]] });
    } else if (open && last && "items" in last) last.items[last.items.length - 1] += ` ${line}`;
    else if (open && last?.kind === "p") last.text += ` ${line}`;
    else out.push({ kind: "p", text: line });
    open = true;
  }
  return out;
}

export function inline(text: string): Piece[] {
  return text.split(/(\*\*[^*]+\*\*|\[[^\]]+\]\((?:https?:\/\/|mailto:|\/)[^)\s]+\))/).filter(Boolean).map((part) => {
    if (part.startsWith("**") && part.endsWith("**")) return { text: part.slice(2, -2), bold: true };
    const link = part.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
    return link ? { text: link[1], href: link[2] } : { text: part };
  });
}
