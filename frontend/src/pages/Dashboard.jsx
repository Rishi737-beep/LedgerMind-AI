import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle, ArrowDownRight, ArrowUpRight, CalendarClock, CircleDollarSign,
  FileText, Loader2, TrendingDown, TrendingUp, Wallet,
} from "lucide-react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { dashboardApi, apiErrorMessage } from "../services/api";
import { PageHeader, SeverityBadge, StatCard, StatusBadge } from "../components/ui";
import { formatDate, formatINR, monthLabel, pctChange } from "../utils/format";

const PIE_COLORS = ["#0E9F6E", "#0B1F3A", "#2563EB", "#F59E0B", "#7C3AED", "#DC2626", "#0891B2", "#EA580C", "#64748B", "#65A30D"];

function ChangePill({ current, previous }) {
  const pct = pctChange(current, previous);
  if (pct === null) return null;
  const up = pct >= 0;
  return (
    <span className={`ml-1 inline-flex items-center gap-0.5 text-xs font-semibold ${up ? "text-brand-600" : "text-red-500"}`}>
      {up ? <ArrowUpRight className="h-3.5 w-3.5" /> : <ArrowDownRight className="h-3.5 w-3.5" />}
      {Math.abs(pct).toFixed(1)}% vs last month
    </span>
  );
}

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(await dashboardApi.get());
    } catch (err) {
      setError(apiErrorMessage(err, "Could not load the dashboard. Is the backend running on port 8000?"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center text-slate-400">
        <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Loading your finances…
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-2xl border border-red-100 bg-red-50 p-6 text-sm font-medium text-red-700">
        {error}
        <button onClick={load} className="ml-3 font-bold underline">Retry</button>
      </div>
    );
  }

  const cashflowData = (data.cashflow || []).map((c) => ({ ...c, label: monthLabel(c.month) }));
  const revenueData = (data.revenue_trend || []).map((c) => ({ ...c, label: monthLabel(c.month) }));
  const pieData = (data.expense_breakdown || []).map((c) => ({ name: c.category, value: c.amount }));

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle="Revenue, expenses, cash flow and outstanding payments — computed live from your PostgreSQL ledger."
        actions={
          <div className="flex gap-2">
            <Link to="/app/invoices" className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-700">
              <FileText className="h-4 w-4" /> Upload invoice
            </Link>
          </div>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Total revenue" icon={CircleDollarSign} value={formatINR(data.total_revenue)}
          subtitle={<><ChangePill current={data.revenue_this_month} previous={data.revenue_last_month} /> · this month {formatINR(data.revenue_this_month)}</>} />
        <StatCard title="Total expenses" icon={TrendingDown} accent="text-red-500 bg-red-50" value={formatINR(data.total_expenses)}
          subtitle={<><ChangePill current={data.expenses_this_month} previous={data.expenses_last_month} /> · this month {formatINR(data.expenses_this_month)}</>} />
        <StatCard title="Net profit estimate" icon={TrendingUp} value={formatINR(data.net_profit)}
          subtitle={`Revenue − expenses · ${data.transaction_count} transactions`} />
        <StatCard title="Outstanding payments" icon={CalendarClock} accent="text-amber-600 bg-amber-50" value={formatINR(data.outstanding_payable)}
          subtitle={`${data.overdue_count} overdue · receivables ${formatINR(data.outstanding_receivable)}`} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card xl:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-bold text-navy-900">Cash flow</h2>
            <span className="text-xs text-slate-400">Last 6 months</span>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={cashflowData} margin={{ top: 5, right: 5, left: 5, bottom: 0 }}>
                <defs>
                  <linearGradient id="revFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#0E9F6E" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#0E9F6E" stopOpacity={0.02} />
                  </linearGradient>
                  <linearGradient id="expFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#DC2626" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#DC2626" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 12, fill: "#64748b" }} axisLine={false} tickLine={false}
                  tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} width={52} />
                <Tooltip formatter={(value, name) => [formatINR(value), name === "revenue" ? "Revenue" : name === "expenses" ? "Expenses" : "Net"]}
                  contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 13 }} />
                <Legend formatter={(value) => (value === "revenue" ? "Revenue" : value === "expenses" ? "Expenses" : "Net")} />
                <Area type="monotone" dataKey="revenue" stroke="#0E9F6E" strokeWidth={2.5} fill="url(#revFill)" />
                <Area type="monotone" dataKey="expenses" stroke="#DC2626" strokeWidth={2.5} fill="url(#expFill)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="mb-4 font-bold text-navy-900">Expense breakdown</h2>
          {pieData.length ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={pieData} dataKey="value" nameKey="name" innerRadius="55%" outerRadius="82%" paddingAngle={2}>
                    {pieData.map((entry, i) => (
                      <Cell key={entry.name} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(value) => formatINR(value)} contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 13 }} />
                  <Legend formatter={(value) => <span className="text-xs">{value}</span>} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="py-16 text-center text-sm text-slate-400">No expenses recorded yet.</p>
          )}
        </div>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="mb-4 font-bold text-navy-900">Revenue trend</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={revenueData} margin={{ top: 5, right: 5, left: 5, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 12, fill: "#64748b" }} axisLine={false} tickLine={false}
                  tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} width={52} />
                <Tooltip formatter={(value) => formatINR(value)} contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 13 }} />
                <Bar dataKey="revenue" name="Revenue" fill="#0E9F6E" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="flex items-center gap-2 font-bold text-navy-900">
              <AlertTriangle className="h-4 w-4 text-amber-500" /> Unusual expenses
            </h2>
            <Link to="/app/expenses" className="text-xs font-semibold text-brand-600 hover:underline">View all</Link>
          </div>
          {data.anomalies?.length ? (
            <ul className="space-y-3">
              {data.anomalies.map((a) => (
                <li key={a.transaction_id} className="rounded-xl bg-amber-50/70 px-3.5 py-2.5 ring-1 ring-amber-100">
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate text-sm font-semibold text-navy-900">{a.description}</p>
                    <SeverityBadge severity={a.severity} />
                  </div>
                  <p className="mt-0.5 text-xs text-slate-600">{formatINR(a.amount)} · {formatDate(a.date)}{a.category_name ? ` · ${a.category_name}` : ""}</p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-500">{a.reason}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="py-10 text-center text-sm text-slate-400">No unusual expenses detected. Statistical checks need a little history per category (4+ expenses).</p>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="flex items-center gap-2 font-bold text-navy-900"><Wallet className="h-4 w-4 text-brand-600" /> Recent transactions</h2>
            <Link to="/app/expenses" className="text-xs font-semibold text-brand-600 hover:underline">Open ledger</Link>
          </div>
          {data.recent_transactions?.length ? (
            <ul className="divide-y divide-slate-100">
              {data.recent_transactions.slice(0, 6).map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-navy-900">{t.description}</p>
                    <p className="text-xs text-slate-400">{formatDate(t.transaction_date)}{t.category_name ? ` · ${t.category_name}` : ""}</p>
                  </div>
                  <div className="shrink-0 text-right">
                    <p className={`text-sm font-bold ${t.kind === "income" ? "text-brand-600" : "text-navy-900"}`}>
                      {t.kind === "income" ? "+" : "−"}{formatINR(t.amount)}
                    </p>
                    <StatusBadge status={t.status} />
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="py-10 text-center text-sm text-slate-400">No transactions yet. Upload an invoice or add an expense to get started.</p>
          )}
        </div>
      </div>
    </div>
  );
}
