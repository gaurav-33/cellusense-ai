import { useState } from "react";
import { api, errText } from "../api";
import { useApp, type User } from "../context";
import { Button, Field, Notice, TextInput } from "./ui";

export default function AuthModal() {
  const { authOpen, setAuthOpen, login } = useApp();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!authOpen) return null;

  const submit = async () => {
    setBusy(true); setError(null);
    try {
      const r = await api<{ access_token: string; user: User }>(`/api/auth/${mode}`, { body: { email, password } });
      login(r.access_token, r.user);
      setPassword("");
    } catch (e) { setError(errText(e)); } finally { setBusy(false); }
  };

  return (
    <div className="fixed inset-0 z-[1000] flex animate-fade-in items-center justify-center bg-ink-950/60 p-4 backdrop-blur-sm" onClick={() => setAuthOpen(false)}>
      <form className="w-full max-w-sm animate-pop space-y-3 rounded-2xl border border-accent/20 bg-white p-6 shadow-2xl shadow-accent/20 dark:bg-ink-900" role="dialog" aria-modal="true" aria-label="Log in or create account" onClick={(e) => e.stopPropagation()}
        onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">{mode === "login" ? "Log in" : "Create account"}</h2>
        <p className="text-xs text-slate-500">Needed to upload datasets, generate data and train models. Predictions and maps work without an account.</p>
        {error && <Notice kind="error">{error}</Notice>}
        <Field label="Email"><TextInput value={email} onChange={setEmail} type="email" placeholder="you@example.com" /></Field>
        <Field label="Password" hint={mode === "register" ? "At least 8 characters" : undefined}><TextInput value={password} onChange={setPassword} type="password" /></Field>
        <div className="flex items-center justify-between pt-1">
          <button type="button" className="text-xs text-accent underline" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "Need an account? Register" : "Have an account? Log in"}
          </button>
          <Button type="submit" busy={busy}>{mode === "login" ? "Log in" : "Register"}</Button>
        </div>
      </form>
    </div>
  );
}
