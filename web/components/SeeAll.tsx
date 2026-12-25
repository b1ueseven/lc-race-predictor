"use client";

import { useState } from "react";

/** Short on purpose: Home has a dozen of these lists. */
export const LIST_SHOWN = 3;

/** The first few rows, with the rest one tap away. label: the button's words, when "See All 12" isn't enough. */
export function SeeAll({ items, noun = "", first = LIST_SHOWN, label }: {
  items: React.ReactNode[]; noun?: string; first?: number; label?: string;
}) {
  const [all, setAll] = useState(false);
  return (
    <>
      {(all || first > 0) && <ul className="home-list">{all ? items : items.slice(0, first)}</ul>}
      {items.length > first && (
        <button type="button" className="link small see-all" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Show Fewer" : label ?? `See All ${items.length}${noun}`}
        </button>
      )}
    </>
  );
}
