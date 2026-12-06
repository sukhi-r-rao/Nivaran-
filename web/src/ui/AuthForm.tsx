import { useEffect, useId, useState } from "react";
import { api, ApiError, session, type User } from "../api";

type Mode = "login" | "signup";

/**
 * Log in or sign up. On success the session token is stored and onDone runs
 * (the landing page then opens the app; the app just carries on).
 */
export function AuthForm({ onDone, initial = "login" }: { onDone: (user: User) => void; initial?: Mode }) {
  const id = useId();
  const [mode, setMode] = useState<Mode>(initial);
  const [needsCode, setNeedsCode] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.auth().then(
      (a) => setNeedsCode(a.signup_code),
      () => setNeedsCode(false),
    );
  }, []);

  const switchTo = (m: Mode) => {
    setMode(m);
    setErr("");
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      const r =
        mode === "signup"
          ? await api.signup({ name, email, password: pw, ...(needsCode ? { code } : {}) })
          : await api.login({ email, password: pw });
      session.set(r.token);
      onDone(r.user);
    } catch (x) {
      setErr(x instanceof ApiError ? x.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const signup = mode === "signup";
  return (
    <form className="auth" onSubmit={submit} noValidate={false}>
      <div className="auth-tabs" role="tablist" aria-label="Log in or sign up">
        <button type="button" role="tab" aria-selected={!signup} className={!signup ? "on" : ""} onClick={() => switchTo("login")}>
          Log in
        </button>
        <button type="button" role="tab" aria-selected={signup} className={signup ? "on" : ""} onClick={() => switchTo("signup")}>
          Sign up
        </button>
      </div>

      {signup && (
        <label className="auth-field" htmlFor={`${id}-name`}>
          <span>Name</span>
          <input id={`${id}-name`} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" required maxLength={80} />
        </label>
      )}
      <label className="auth-field" htmlFor={`${id}-email`}>
        <span>Email</span>
        <input id={`${id}-email`} type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
      </label>
      <label className="auth-field" htmlFor={`${id}-pw`}>
        <span>Password</span>
        <input
          id={`${id}-pw`}
          type="password"
          value={pw}
          onChange={(e) => setPw(e.target.value)}
          autoComplete={signup ? "new-password" : "current-password"}
          minLength={signup ? 8 : undefined}
          required
        />
        {signup && <small>At least 8 characters.</small>}
      </label>
      {signup && needsCode && (
        <label className="auth-field" htmlFor={`${id}-code`}>
          <span>Access code</span>
          <input id={`${id}-code`} type="password" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" required />
          <small>This server is shared; ask its owner for the code.</small>
        </label>
      )}

      {err && (
        <p className="auth-error" role="alert">
          {err}
        </p>
      )}
      <button type="submit" className="btn btn-primary auth-submit" disabled={busy}>
        {busy ? "One moment…" : signup ? "Create account" : "Log in"}
      </button>
      <p className="auth-switch">
        {signup ? "Already have an account? " : "New to Nivaran? "}
        <button type="button" onClick={() => switchTo(signup ? "login" : "signup")}>
          {signup ? "Log in" : "Create an account"}
        </button>
      </p>
    </form>
  );
}
