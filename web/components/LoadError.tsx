"use client";

import { canRetry } from "@/lib/api";

/**
 * In place of something that didn't load. Try Again reloads the page unless onRetry is given: opening the page
 * again is also how a browser gets past Vercel's check, which a request from inside the page can't do.
 */
export function LoadError({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <div className="load-error" role="alert">
      <p className="err">{error}</p>
      {canRetry(error) && <button type="button" className="secondary" onClick={onRetry ?? (() => window.location.reload())}>Try Again</button>}
    </div>
  );
}
