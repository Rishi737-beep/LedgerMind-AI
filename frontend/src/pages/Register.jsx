import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { BarChart3, Loader2, Lock, Mail, User } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiErrorMessage } from "../services/api";
import { PrimaryButton, inputCls, labelCls } from "../components/ui";

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const onChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await register(form.name.trim(), form.email.trim(), form.password);
      navigate("/app");
    } catch (err) {
      setError(apiErrorMessage(err, "Registration failed. Please try again."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <div className="w-full max-w-md">
        <Link to="/" className="mb-6 flex items-center justify-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-600 text-white"><BarChart3 className="h-5 w-5" /></div>
          <span className="text-xl font-bold text-navy-900">LedgerMind <span className="text-brand-600">AI</span></span>
        </Link>
        <div className="rounded-3xl border border-slate-200 bg-white p-8 shadow-card">
          <h1 className="text-2xl font-bold text-navy-900">Create your workspace</h1>
          <p className="mt-1 text-sm text-slate-500">Your data stays on this machine — accounts are local.</p>
          {error && (
            <div className="mt-5 rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700 ring-1 ring-red-100">{error}</div>
          )}
          <form onSubmit={submit} className="mt-6 space-y-4">
            <div>
              <label className={labelCls} htmlFor="name">Full name</label>
              <div className="relative">
                <User className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                <input id="name" name="name" required value={form.name} onChange={onChange} className={`${inputCls} pl-10`} placeholder="Your name" autoComplete="name" />
              </div>
            </div>
            <div>
              <label className={labelCls} htmlFor="email">Email</label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                <input id="email" name="email" type="email" required value={form.email} onChange={onChange} className={`${inputCls} pl-10`} placeholder="you@company.com" autoComplete="email" />
              </div>
            </div>
            <div>
              <label className={labelCls} htmlFor="password">Password</label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                <input id="password" name="password" type="password" required minLength={6} value={form.password} onChange={onChange} className={`${inputCls} pl-10`} placeholder="At least 6 characters" autoComplete="new-password" />
              </div>
            </div>
            <PrimaryButton type="submit" className="w-full" disabled={busy}>
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null} Create account
            </PrimaryButton>
          </form>
          <p className="mt-6 text-center text-sm text-slate-500">
            Already have an account? <Link to="/login" className="font-semibold text-brand-600 hover:underline">Log in</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
