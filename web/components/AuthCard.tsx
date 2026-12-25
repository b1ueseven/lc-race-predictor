import Link from "next/link";
import { Wordmark } from "@/components/Brand";
import { ThemePicker } from "@/components/Theme";

/** The frame around a page for someone who isn't logged in: the lettering over one short form. */
export function AuthCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="auth">
      <div className="theme-auth"><ThemePicker /></div>
      <Link href="/welcome" className="auth-brand"><Wordmark /></Link>
      <div className="center-card panel">
        <h1>{title}</h1>
        {children}
      </div>
    </div>
  );
}
