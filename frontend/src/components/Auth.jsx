/** Sign in and create account. */
import { useState } from "react";
import { ArrowLeft, Eye, EyeOff, AlertCircle, CheckCircle2, Check } from "lucide-react";
import Logo from "./Logo";
import { API } from "../config";

export default function Auth({ onLogin, onBack }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ name: "", email: "", password: "", confirm: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [show, setShow] = useState(false);
  const isLogin = mode === "login";

  const set = (e) => { setForm({ ...form, [e.target.name]: e.target.value }); setError(""); };

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setNotice("");
    if (!isLogin && form.password !== form.confirm) return setError("The two passwords do not match.");
    if (!isLogin && form.password.length < 6) return setError("Use at least 6 characters for the password.");
    setBusy(true);
    try {
      const body = isLogin ? { email: form.email, password: form.password } : { name: form.name, email: form.email, password: form.password };
      const res = await fetch(`${API}/auth/${isLogin ? "login" : "register"}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `Server returned ${res.status}`);
      if (isLogin) onLogin?.(data.user, data.token);
      else { setNotice("Account created. Sign in with your email and password."); setMode("login"); setForm({ ...form, password: "", confirm: "" }); }
    } catch (err) {
      setError(err.message === "Failed to fetch" ? "Cannot reach the server. Check that the backend is running." : err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth">
      <aside className="auth-side">
        <div className="pub-brand" style={{ color: "#fff" }}><Logo size={30} tile="#1f2f3d" />CropCast</div>
        <div className="stack">
          <h2>Weather risk for your rice field, a week ahead.</h2>
          <ul>
            <li><Check size={16} />Chance of heavy rain, heat and dry days for each of the next six days</li>
            <li><Check size={16} />Advice matched to your crop's growth stage</li>
            <li><Check size={16} />Leaf photo check, advisor and farm planner in one place</li>
          </ul>
        </div>
        <span className="muted" style={{ color: "#7f8f9d" }}>Accuracy is published in the app.</span>
      </aside>

      <main className="auth-main">
        <div className="auth-card">
          {onBack && <button className="btn btn-quiet" style={{ justifySelf: "start", paddingLeft: 0 }} onClick={onBack}><ArrowLeft size={16} />Back</button>}
          <div className="stack" style={{ gap: 6 }}>
            <h1 style={{ fontSize: "1.6rem" }}>{isLogin ? "Sign in" : "Create an account"}</h1>
            <p className="muted">{isLogin ? "Use the email you registered with." : "It takes less than a minute."}</p>
          </div>
          {error && <div className="msg msg-error" role="alert"><AlertCircle size={16} />{error}</div>}
          {notice && <div className="msg" role="status"><CheckCircle2 size={16} />{notice}</div>}
          <form onSubmit={submit}>
            {!isLogin && <label className="field">Name<input className="control" name="name" value={form.name} onChange={set} autoComplete="name" required /></label>}
            <label className="field">Email<input className="control" type="email" name="email" value={form.email} onChange={set} autoComplete="email" required /></label>
            <label className="field">Password
              <span className="input-wrap">
                <input className="control" type={show ? "text" : "password"} name="password" value={form.password} onChange={set} autoComplete={isLogin ? "current-password" : "new-password"} required style={{ paddingRight: 42 }} />
                <button type="button" className="btn btn-icon" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide password" : "Show password"}>{show ? <EyeOff size={16} /> : <Eye size={16} />}</button>
              </span>
            </label>
            {!isLogin && <label className="field">Confirm password<input className="control" type="password" name="confirm" value={form.confirm} onChange={set} autoComplete="new-password" required /></label>}
            <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Please wait…" : isLogin ? "Sign in" : "Create account"}</button>
          </form>
          <p className="muted">
            {isLogin ? "New here? " : "Already registered? "}
            <button className="linkish" onClick={() => { setMode(isLogin ? "register" : "login"); setError(""); setNotice(""); }}>{isLogin ? "Create an account" : "Sign in"}</button>
          </p>
        </div>
      </main>
    </div>
  );
}
