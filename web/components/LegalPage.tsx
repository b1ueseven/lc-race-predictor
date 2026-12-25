import Link from "next/link";
import { notFound } from "next/navigation";
import { Wordmark } from "@/components/Brand";
import { inline, legalBlocks } from "@/lib/legal";

/** The Terms of Use or Privacy Policy as saved on the server. Not found until they're switched on (server/coach_api/terms.py). */
export async function LegalPage({ doc }: { doc: "terms" | "privacy" }) {
  const res = await fetch(`${process.env.API_URL ?? "http://127.0.0.1:8000"}/legal/${doc}`, { cache: "no-store" });
  if (res.status === 404) notFound();
  if (!res.ok) throw new Error("Couldn't load the page.");
  const { text } = (await res.json()) as { text: string };
  return (
    <main className="page legal">
      <Link href="/welcome" className="auth-brand"><Wordmark /></Link>
      {legalBlocks(text).map((b, i) => {
        const Tag = b.kind;
        return <Tag key={i}>{"items" in b ? b.items.map((t, k) => <li key={k}><Inline text={t} /></li>) : <Inline text={b.text} />}</Tag>;
      })}
    </main>
  );
}

function Inline({ text }: { text: string }) {
  return <>{inline(text).map((p, i) => p.href ? <a key={i} href={p.href}>{p.text}</a> : p.bold ? <b key={i}>{p.text}</b> : p.text)}</>;
}
