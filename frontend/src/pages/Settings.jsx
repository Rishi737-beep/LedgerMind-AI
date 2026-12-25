import { useCallback, useEffect, useState } from "react";
import {
  BrainCircuit, CheckCircle2, Database, KeyRound, Loader2, Plus, RefreshCw, ScanText, Sparkles, Trash2, TriangleAlert,
} from "lucide-react";
import { apiErrorMessage, authApi, categoriesApi, systemApi } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { GhostButton, PageHeader, PrimaryButton, inputCls, labelCls } from "../components/ui";

function StatusRow({ ok, label, detail }) {
  return (
    <div className="flex items-start gap-3 rounded-xl bg-slate-50 px-4 py-3 ring-1 ring-slate-100">
      {ok
        ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
        : <TriangleAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-500" />}
      <div>
        <p className="text-sm font-semibold text-navy-900">{label}</p>
        {detail && <p className="mt-0.5 text-xs leading-relaxed text-slate-500">{detail}</p>}
      </div>
    </div>
  );
}

export default function Settings() {
  const { user, setUser } = useAuth();
  const [info, setInfo] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [name, setName] = useState("");
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [categories, setCategories] = useState([]);
  const [newCat, setNewCat] = useState({ name: "", kind: "expense" });
  const [busy, setBusy] = useState(false);
  const [retraining, setRetraining] = useState(false);
  const [retrainResult, setRetrainResult] = useState("");

  const load = useCallback(async () => {
    try {
      const [sys, cats] = await Promise.all([systemApi.info(), categoriesApi.list()]);
      setInfo(sys);
      setCategories(cats);
    } catch (err) {
      setError(apiErrorMessage(err, "Could not load settings/system info."));
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (user) setName(user.name); }, [user]);

  const saveProfile = async (e) => {
    e.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const updated = await authApi.updateProfile({ name: name.trim() });
      setUser(updated);
      setNotice("Profile updated.");
    } catch (err) {
      setError(apiErrorMessage(err, "Could not update profile."));
    } finally { setBusy(false); }
  };

  const savePassword = async (e) => {
    e.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      await authApi.changePassword(pw);
      setPw({ current_password: "", new_password: "" });
      setNotice("Password changed. Use it next time you log in.");
    } catch (err) {
      setError(apiErrorMessage(err, "Could not change password."));
    } finally { setBusy(false); }
  };

  const addCategory = async (e) => {
    e.preventDefault();
    setError(""); setNotice("");
    try {
      await categoriesApi.create({ name: newCat.name.trim(), kind: newCat.kind });
      setNewCat({ name: "", kind: "expense" });
      setNotice("Category added.");
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Could not add category."));
    }
  };

  const removeCategory = async (cat) => {
    if (!window.confirm(`Delete category "${cat.name}"?`)) return;
    try {
      await categoriesApi.remove(cat.id);
      setNotice("Category deleted.");
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Could not delete category."));
    }
  };

  const retrain = async () => {
    setRetraining(true); setRetrainResult(""); setError("");
    try {
      const result = await systemApi.retrain();
      setRetrainResult(
        result.trained
          ? `Model trained on ${result.samples} labelled transactions. Hold-out accuracy: ${result.holdout_accuracy != null ? Math.round(result.holdout_accuracy * 100) + "%" : "n/a (classes too small for a split)"}.`
          : `Not trained yet — ${result.reason || "not enough labelled data."} Confirm categories on transactions to build training data.`
      );
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Retraining failed."));
    } finally { setRetraining(false); }
  };

  const model = info?.sklearn_model || {};

  return (
    <div>
      <PageHeader title="Settings" subtitle="Profile, security, categories and live system diagnostics for this local installation." />
      {error && <div className="mb-4 rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700 ring-1 ring-red-100">{error}</div>}
      {notice && <div className="mb-4 rounded-xl bg-brand-50 px-4 py-3 text-sm font-medium text-brand-700 ring-1 ring-brand-100">{notice}</div>}

      <div className="grid gap-4 xl:grid-cols-2">
        <div className="space-y-4">
          <form onSubmit={saveProfile} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
            <h2 className="mb-4 font-bold text-navy-900">Profile</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls}>Name</label>
                <input value={name} onChange={(e) => setName(e.target.value)} className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>Email</label>
                <input value={user?.email || ""} className={inputCls} disabled />
              </div>
            </div>
            <PrimaryButton type="submit" className="mt-4" disabled={busy}>
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null} Save profile
            </PrimaryButton>
          </form>

          <form onSubmit={savePassword} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
            <h2 className="mb-4 flex items-center gap-2 font-bold text-navy-900"><KeyRound className="h-4 w-4 text-brand-600" /> Change password</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls}>Current password</label>
                <input type="password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>New password</label>
                <input type="password" required minLength={6} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} className={inputCls} />
              </div>
            </div>
            <PrimaryButton type="submit" className="mt-4" disabled={busy}>
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null} Update password
            </PrimaryButton>
          </form>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
            <h2 className="mb-4 font-bold text-navy-900">Categories</h2>
            <form onSubmit={addCategory} className="mb-4 flex flex-wrap gap-2">
              <input value={newCat.name} onChange={(e) => setNewCat({ ...newCat, name: e.target.value })} placeholder="New category name" required className={`${inputCls} max-w-[220px]`} />
              <select value={newCat.kind} onChange={(e) => setNewCat({ ...newCat, kind: e.target.value })} className="w-32 rounded-xl border border-slate-200 px-3 py-2.5 text-sm">
                <option value="expense">Expense</option>
                <option value="income">Income</option>
              </select>
              <GhostButton type="submit"><Plus className="h-4 w-4" /> Add</GhostButton>
            </form>
            <ul className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
              {categories.map((c) => (
                <li key={c.id} className="flex items-center gap-2 rounded-lg bg-slate-50 px-3 py-2 text-sm ring-1 ring-slate-100">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: c.color || "#0E9F6E" }} />
                  <span className="font-medium text-navy-900">{c.name}</span>
                  <span className="capitalize text-xs text-slate-400">{c.kind}</span>
                  {c.is_system && <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-bold uppercase text-slate-500">System</span>}
                  <span className="ml-auto text-xs text-slate-400">{c.transaction_count} txns</span>
                  {!c.is_system && (
                    <button onClick={() => removeCategory(c)} className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600" title="Delete category">
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
            <h2 className="mb-4 font-bold text-navy-900">System status (this machine)</h2>
            {!info ? (
              <p className="flex items-center gap-2 text-sm text-slate-400"><Loader2 className="h-4 w-4 animate-spin" /> Checking…</p>
            ) : (
              <div className="space-y-2.5">
                <StatusRow ok={info.database_connected} label={`Database: ${info.database}`}
                  detail={info.database_connected ? "Connected — all data is read from/written to the database." : "Database connection failed. Check DATABASE_URL in backend/.env."} />
                <StatusRow ok={info.paddleocr_installed} label="PaddleOCR" detail={info.paddleocr_message || "Installed — scanned PDFs and images can be OCR'd. Digital PDF text works either way."} />
                <StatusRow ok={info.gemini_configured} label={info.gemini_configured ? `Gemini API (${info.gemini_model})` : "Gemini API"}
                  detail={info.gemini_message || "Configured — Gemini assists extraction and assistant phrasing; numbers still come from your database."} />
                <StatusRow ok={info.langgraph_installed} label="LangGraph agent runtime"
                  detail={info.langgraph_message || "Installed — the assistant orchestrates intent → tools → answer as a graph."} />
                <StatusRow ok={!info.jwt_using_default_secret} label="JWT secret"
                  detail={info.jwt_using_default_secret ? "Using the development default secret. Set a long random JWT_SECRET in backend/.env before real use." : "Custom secret configured in backend/.env."} />
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
            <h2 className="mb-1 flex items-center gap-2 font-bold text-navy-900"><BrainCircuit className="h-5 w-5 text-brand-600" /> Auto-categorisation model</h2>
            <p className="mb-4 text-xs leading-relaxed text-slate-500">
              A Scikit-learn TF-IDF + Logistic Regression model trained <em>only</em> on transactions you have categorised/confirmed.
              Until enough labels exist, transparent keyword rules are used instead.
            </p>
            <div className="mb-4 space-y-2">
              <StatusRow ok={!!model.trained} label={model.trained ? "ML model trained" : "ML model not trained yet"}
                detail={model.trained
                  ? `Trained on ${model.samples} labelled transactions · hold-out accuracy ${model.holdout_accuracy != null ? Math.round(model.holdout_accuracy * 100) + "%" : "n/a"} · classes: ${(model.classes || []).join(", ")}`
                  : (model.reason || "Confirm categories on at least 10 transactions, then retrain.")} />
            </div>
            <GhostButton onClick={retrain} disabled={retraining}>
              {retraining ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />} Retrain model now
            </GhostButton>
            {retrainResult && <p className="mt-3 text-sm text-slate-600">{retrainResult}</p>}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
            <h2 className="mb-4 flex items-center gap-2 font-bold text-navy-900"><ScanText className="h-5 w-5 text-brand-600" /> How extraction works here</h2>
            <ul className="space-y-2.5 text-sm leading-relaxed text-slate-600">
              <li className="flex gap-2"><Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" /> Digital PDFs: embedded text is read directly with PyMuPDF.</li>
              <li className="flex gap-2"><ScanText className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" /> Scanned pages/photos: PaddleOCR (install requirements on Python 3.11).</li>
              <li className="flex gap-2"><Database className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" /> If GEMINI_API_KEY is set, Gemini structures the fields; otherwise the built-in rule extractor runs. The source is always shown on each invoice.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
