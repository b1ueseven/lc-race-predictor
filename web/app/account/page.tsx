"use client";

import { useState } from "react";
import { PageTop } from "@/components/PageTop";
import Shell, { useMe } from "@/components/Shell";
import { PasswordForm } from "@/components/PasswordForm";
import { TermsLinks } from "@/components/Terms";

function AccountPage() {
  const me = useMe();
  const [done, setDone] = useState(false);
  if (!me) return null;
  return (
    <div className="stack">
      <PageTop title="Your Account" />
      <div className="panel">
        <h2>{me.name}</h2>
        <p className="muted small wrap" style={{ margin: 0 }}>{me.email} · {me.role === "head" ? "Head Coach" : "Assistant Coach"}</p>
      </div>
      <div className="panel">
        <h2>Change Password</h2>
        <p className="muted small" style={{ margin: 0 }}>Changing it logs you out on your other devices.</p>
        <PasswordForm email={me.email} onDone={() => setDone(true)} />
        {done && <p className="ok" role="status">Your password is changed.</p>}
      </div>
      {me.terms_version && <p className="small" style={{ margin: 0 }}><TermsLinks /></p>}
    </div>
  );
}

export default function Page() {
  return <Shell><AccountPage /></Shell>;
}
