import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle, BarChart3, CheckCircle2, Loader2, Pencil, Plus, Search, Sparkles, Trash2, Wallet,
} from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { dashboardApi, apiErrorMessage, categoriesApi, transactionsApi } from "../services/api";
import {
  GhostButton, Modal, PageHeader, PrimaryButton, SeverityBadge, StatCard, StatusBadge, inputCls, labelCls,
} from "../components/ui";
import { formatDate, formatINR, monthLabel } from "../utils/format";

const EMPTY = {
  transaction_date: new Date().toISOString().slice(0, 10), description: "", counterparty_name: "",
  kind: "expense", amount: "", tax_amount: "", category_id: "", payment_method: "", reference_number: "", notes: "",
};

const PIE_COLORS = ["#0E9F6E", "#0B1F3A", "#2563EB", "#F59E0B", "#7C3AED", "#DC2626", "#0891B2", "#EA580C", "#64748B"];

export default function Expenses() {
  const [txns, setTxns] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [categories, setCategories] = useState([]);
  const [dashboard, setDashboard] = useState(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [saving, setSaving] = useState(false);
  const [suggestion, setSuggestion] = useState(null);
  const [filters, setFilters] = useState({ kind: "", status: "", search: "", category_id: "" });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { page, limit: 25 };
      if (filters.kind) params.kind = filters.kind;
      if (filters.status) params.status = filters.status;
      if (filters.search) params.search = filters.search;
      if (filters.category_id) params.category_id = filters.category_id;
      const [listData, dashData] = await Promise.all([
        transactionsApi.list(params), dashboardApi.get(),
      ]);
      setTxns(listData.items);
      setTotal(listData.total);
      setDashboard(dashData);
    } catch (err) {
      setError(apiErrorMessage(err, "Could not load transactions."));
    } finally {
      setLoading(false);
    }
  }, [page, filters]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    categoriesApi.list().then(setCategories).catch(() => setError("Could not load categories."));
  }, []);

  const anomalyById = useMemo(() => {
    const map = {};
    (dashboard?.anomalies || []).forEach((a) => { map[a.transaction_id] = a; });
    return map;
  }, [dashboard]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY);
    setSuggestion(null);
    setError("");
    setModalOpen(true);
  };

  const openEdit = (txn) => {
    setEditing(txn);
    setForm({
      transaction_date: txn.transaction_date, description: txn.description,
      counterparty_name: txn.counterparty_name || "", kind: txn.kind, amount: txn.amount,
      tax_amount: txn.tax_amount ?? "", category_id: txn.category_id || "",
      payment_method: txn.payment_method || "", reference_number: txn.reference_number || "",
      notes: txn.notes || "",
    });
    setSuggestion(null);
    setModalOpen(true);
  };

  const kindCategories = categories.filter((c) => c.kind === form.kind);

  const suggestCategory = async () => {
    if (!form.description.trim()) return;
    try {
      const s = await transactionsApi.suggest({
        description: form.description, counterparty_name: form.counterparty_name || null,
      });
      setSuggestion(s);
      if (s.category_id) setForm((f) => ({ ...f, category_id: s.category_id, kind: s.kind || f.kind }));
    } catch {
      setSuggestion(null);
    }
  };

  const save = async (e) => {
    e.preventDefault();
    setSaving(true); setError("");
    const payload = {
      transaction_date: form.transaction_date, description: form.description.trim(),
      counterparty_name: form.counterparty_name || null, kind: form.kind,
      amount: Number(form.amount),
      tax_amount: form.tax_amount === "" ? null : Number(form.tax_amount),
      category_id: form.category_id === "" ? null : Number(form.category_id),
      payment_method: form.payment_method || null,
      reference_number: form.reference_number || null, notes: form.notes || null,
    };
    try {
      if (editing) {
        await transactionsApi.update(editing.id, payload);
        setNotice("Transaction updated. If you changed its category, that correction now trains the auto-categoriser.");
      } else {
        await transactionsApi.create(payload);
        setNotice("Transaction added.");
      }
      setModalOpen(false);
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Could not save the transaction."));
      setModalOpen(true);
    } finally {
      setSaving(false);
    }
  };

  const confirmTxn = async (txn) => {
    try {
      await transactionsApi.confirm(txn.id);
      setNotice("Transaction confirmed.");
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Could not confirm this transaction."));
    }
  };

  const removeTxn = async (txn) => {
    if (!window.confirm(`Delete "${txn.description}" (${formatINR(txn.amount)})?`)) return;
    try {
      await transactionsApi.remove(txn.id);
      setNotice("Transaction deleted.");
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Could not delete this transaction."));
    }
  };

  const cashflowData = (dashboard?.cashflow || []).map((c) => ({ ...c, label: monthLabel(c.month) }));
  const pieData = (dashboard?.expense_breakdown || []).map((c) => ({ name: c.category, value: c.amount }));
  const pages = Math.max(1, Math.ceil(total / 25));

  return (
    <div>
      <PageHeader
        title="Expense Management"
        subtitle="Add and manage income & expenses. Categories are suggested automatically (rules + a model trained on your confirmations) — you stay in control."
        actions={
          <PrimaryButton onClick={openCreate}><Plus className="h-4 w-4" /> Add transaction</PrimaryButton>
        }
      />

      {error && <div className="mb-4 rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700 ring-1 ring-red-100">{error}</div>}
      {notice && <div className="mb-4 rounded-xl bg-brand-50 px-4 py-3 text-sm font-medium text-brand-700 ring-1 ring-brand-100">{notice}</div>}

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard title="Expenses this month" icon={Wallet} accent="text-red-500 bg-red-50"
          value={formatINR(dashboard?.expenses_this_month || 0)} subtitle={`Last month ${formatINR(dashboard?.expenses_last_month || 0)}`} />
        <StatCard title="Revenue this month" icon={BarChart3} value={formatINR(dashboard?.revenue_this_month || 0)}
          subtitle={`Last month ${formatINR(dashboard?.revenue_last_month || 0)}`} />
        <StatCard title="Unusual expenses flagged" icon={AlertTriangle} accent="text-amber-600 bg-amber-50"
          value={String(dashboard?.anomalies?.length || 0)} subtitle="Statistical outliers vs each category's history" />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card xl:col-span-2">
          <h2 className="mb-4 font-bold text-navy-900">Monthly expense analysis</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={cashflowData} margin={{ top: 5, right: 5, left: 5, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 12, fill: "#64748b" }} axisLine={false} tickLine={false}
                  tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} width={52} />
                <Tooltip formatter={(value) => formatINR(value)} contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 13 }} />
                <Legend />
                <Bar dataKey="expenses" name="Expenses" fill="#DC2626" radius={[8, 8, 0, 0]} />
                <Bar dataKey="revenue" name="Revenue" fill="#0E9F6E" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="mb-4 font-bold text-navy-900">Spend by category (all time)</h2>
          {pieData.length ? (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={pieData} dataKey="value" nameKey="name" innerRadius="52%" outerRadius="80%" paddingAngle={2}>
                    {pieData.map((e, i) => <Cell key={e.name} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
                  </Pie>
                  <Tooltip formatter={(v) => formatINR(v)} contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 13 }} />
                  <Legend formatter={(v) => <span className="text-xs">{v}</span>} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : <p className="py-14 text-center text-sm text-slate-400">No expenses yet.</p>}
        </div>
      </div>

      <div className="mt-4 rounded-2xl border border-slate-200 bg-white shadow-card">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-5 py-4">
          <h2 className="font-bold text-navy-900">Ledger</h2>
          <span className="text-xs text-slate-400">{total} transactions</span>
          <div className="ml-auto flex flex-wrap gap-2">
            <select value={filters.kind} onChange={(e) => { setFilters({ ...filters, kind: e.target.value }); setPage(1); }} className="w-36 rounded-xl border border-slate-200 px-3 py-2 text-sm">
              <option value="">All types</option><option value="income">Income</option><option value="expense">Expense</option>
            </select>
            <select value={filters.status} onChange={(e) => { setFilters({ ...filters, status: e.target.value }); setPage(1); }} className="w-40 rounded-xl border border-slate-200 px-3 py-2 text-sm">
              <option value="">Any status</option><option value="needs_review">Needs review</option><option value="confirmed">Confirmed</option>
            </select>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input value={filters.search} onChange={(e) => { setFilters({ ...filters, search: e.target.value }); setPage(1); }}
                placeholder="Search description…" className="w-52 rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-sm outline-none focus:border-brand-500" />
            </div>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[860px] text-left text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                <th className="px-5 py-3 font-semibold">Date</th>
                <th className="px-4 py-3 font-semibold">Description</th>
                <th className="px-4 py-3 font-semibold">Category</th>
                <th className="px-4 py-3 font-semibold">Source</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 text-right font-semibold">Amount</th>
                <th className="px-4 py-3 text-right font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading && <tr><td colSpan={7} className="px-5 py-12 text-center text-slate-400"><Loader2 className="mr-2 inline h-4 w-4 animate-spin" />Loading…</td></tr>}
              {!loading && txns.length === 0 && <tr><td colSpan={7} className="px-5 py-12 text-center text-slate-400">No transactions match.</td></tr>}
              {txns.map((txn) => (
                <tr key={txn.id} className="border-b border-slate-50 hover:bg-slate-50/70">
                  <td className="whitespace-nowrap px-5 py-3 text-slate-600">{formatDate(txn.transaction_date)}</td>
                  <td className="px-4 py-3">
                    <p className="font-medium text-navy-900">{txn.description}</p>
                    <p className="text-xs text-slate-400">{txn.counterparty_name || ""}{txn.reference_number ? ` · ${txn.reference_number}` : ""}</p>
                    {anomalyById[txn.id] && (
                      <p className="mt-1 flex items-center gap-1.5 text-xs font-semibold text-amber-700">
                        <AlertTriangle className="h-3.5 w-3.5" /> Unusual — {anomalyById[txn.id].reason}
                        <SeverityBadge severity={anomalyById[txn.id].severity} />
                      </p>
                    )}
                  </td>
                  <td className="px-4 py-3 text-slate-600">{txn.category_name || <span className="text-amber-600">Uncategorized</span>}</td>
                  <td className="px-4 py-3 capitalize text-slate-500">{txn.source.replace("_", " ")}</td>
                  <td className="px-4 py-3"><StatusBadge status={txn.status} /></td>
                  <td className={`whitespace-nowrap px-4 py-3 text-right font-bold ${txn.kind === "income" ? "text-brand-600" : "text-navy-900"}`}>
                    {txn.kind === "income" ? "+" : "−"}{formatINR(txn.amount)}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    <div className="flex items-center justify-end gap-1">
                      {txn.status === "needs_review" && (
                        <button onClick={() => confirmTxn(txn)} className="rounded-lg p-2 text-slate-500 hover:bg-brand-50 hover:text-brand-700" title="Confirm (accepts AI category as training data)">
                          <CheckCircle2 className="h-4.5 w-4.5" />
                        </button>
                      )}
                      <button onClick={() => openEdit(txn)} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-navy-900" title="Edit">
                        <Pencil className="h-4.5 w-4.5" />
                      </button>
                      <button onClick={() => removeTxn(txn)} className="rounded-lg p-2 text-slate-500 hover:bg-red-50 hover:text-red-600" title="Delete">
                        <Trash2 className="h-4.5 w-4.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {pages > 1 && (
          <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
            <span>Page {page} of {pages}</span>
            <div className="flex gap-2">
              <GhostButton disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</GhostButton>
              <GhostButton disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</GhostButton>
            </div>
          </div>
        )}
      </div>

      <Modal open={modalOpen} title={editing ? "Edit transaction" : "Add transaction"} onClose={() => setModalOpen(false)}>
        <form onSubmit={save} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Type</label>
              <select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value, category_id: "" })} className={inputCls}>
                <option value="expense">Expense</option>
                <option value="income">Income</option>
              </select>
            </div>
            <div>
              <label className={labelCls}>Date</label>
              <input type="date" required value={form.transaction_date} onChange={(e) => setForm({ ...form, transaction_date: e.target.value })} className={inputCls} />
            </div>
          </div>
          <div>
            <label className={labelCls}>Description</label>
            <div className="flex gap-2">
              <input required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className={inputCls} placeholder="e.g. AWS cloud hosting" />
              <GhostButton type="button" onClick={suggestCategory} title="Auto-categorise from description">
                <Sparkles className="h-4 w-4 text-brand-600" /> Auto-categorise
              </GhostButton>
            </div>
            {suggestion && (
              <p className="mt-1.5 text-xs text-slate-500">
                Suggestion: <strong className="text-navy-900">{suggestion.category_name || "None"}</strong>
                {suggestion.category_name ? ` · ${Math.round(suggestion.confidence * 100)}% confident · method: ${suggestion.method}` : " · no confident match — pick a category below."}
              </p>
            )}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Counterparty (vendor / customer)</label>
              <input value={form.counterparty_name} onChange={(e) => setForm({ ...form, counterparty_name: e.target.value })} className={inputCls} placeholder="Optional" />
            </div>
            <div>
              <label className={labelCls}>Category</label>
              <select value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })} className={inputCls}>
                <option value="">Auto (leave empty)</option>
                {kindCategories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Amount (₹)</label>
              <input type="number" step="0.01" min="0.01" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} className={inputCls} />
            </div>
            <div>
              <label className={labelCls}>Tax amount (₹)</label>
              <input type="number" step="0.01" min="0" value={form.tax_amount} onChange={(e) => setForm({ ...form, tax_amount: e.target.value })} className={inputCls} placeholder="Optional" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Payment method</label>
              <input value={form.payment_method} onChange={(e) => setForm({ ...form, payment_method: e.target.value })} className={inputCls} placeholder="UPI, Card, Bank Transfer…" />
            </div>
            <div>
              <label className={labelCls}>Reference</label>
              <input value={form.reference_number} onChange={(e) => setForm({ ...form, reference_number: e.target.value })} className={inputCls} placeholder="UTR / invoice no." />
            </div>
          </div>
          <div>
            <label className={labelCls}>Notes</label>
            <textarea rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className={inputCls} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <GhostButton type="button" onClick={() => setModalOpen(false)}>Cancel</GhostButton>
            <PrimaryButton type="submit" disabled={saving}>
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null} {editing ? "Save changes" : "Add transaction"}
            </PrimaryButton>
          </div>
        </form>
      </Modal>
    </div>
  );
}
