import { useCallback, useEffect, useState } from "react";
import { CalendarRange, FileDown, FileSpreadsheet, FileText, Loader2 } from "lucide-react";
import { apiErrorMessage, downloadFile, reportsApi } from "../services/api";
import { GhostButton, PageHeader, PrimaryButton, StatCard } from "../components/ui";
import { currentMonth, formatDate, formatINR, monthLabel } from "../utils/format";
import { CircleDollarSign, TrendingDown, TrendingUp } from "lucide-react";

export default function Reports() {
  const [month, setMonth] = useState(currentMonth());
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setReport(await reportsApi.monthly(month));
    } catch (err) {
      setError(apiErrorMessage(err, "Could not load the monthly report."));
    } finally {
      setLoading(false);
    }
  }, [month]);

  useEffect(() => { load(); }, [load]);

  const doDownload = async (kind) => {
    setDownloading(kind);
    setError("");
    try {
      if (kind === "csv") await downloadFile("/reports/export/transactions.csv", "ledgermind-transactions.csv");
      else if (kind === "xlsx") await downloadFile("/reports/export/transactions.xlsx", "ledgermind-transactions.xlsx");
      else await downloadFile(`/reports/export/monthly.pdf?month=${month}`, `ledgermind-report-${month}.pdf`);
    } catch (err) {
      setError(apiErrorMessage(err, "Download failed."));
    } finally {
      setDownloading("");
    }
  };

  return (
    <div>
      <PageHeader
        title="Financial Reports"
        subtitle="Monthly revenue, expense and cash-flow summaries computed from your ledger — export for your CA or records."
        actions={
          <div className="flex items-center gap-2">
            <CalendarRange className="h-4 w-4 text-slate-400" />
            <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          </div>
        }
      />

      {error && <div className="mb-4 rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700 ring-1 ring-red-100">{error}</div>}

      <div className="mb-5 flex flex-wrap gap-3">
        <PrimaryButton onClick={() => doDownload("pdf")} disabled={!!downloading}>
          {downloading === "pdf" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
          Monthly PDF
        </PrimaryButton>
        <GhostButton onClick={() => doDownload("xlsx")} disabled={!!downloading}>
          {downloading === "xlsx" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileSpreadsheet className="h-4 w-4" />}
          Transactions Excel
        </GhostButton>
        <GhostButton onClick={() => doDownload("csv")} disabled={!!downloading}>
          {downloading === "csv" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileDown className="h-4 w-4" />}
          Transactions CSV
        </GhostButton>
      </div>

      {loading ? (
        <div className="flex h-48 items-center justify-center text-slate-400"><Loader2 className="mr-2 h-5 w-5 animate-spin" /> Building report…</div>
      ) : report && (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard title={`Revenue — ${monthLabel(month)}`} icon={TrendingUp} value={formatINR(report.revenue)} />
            <StatCard title="Expenses" icon={TrendingDown} accent="text-red-500 bg-red-50" value={formatINR(report.expenses)} />
            <StatCard title="Net for the month" icon={CircleDollarSign} value={formatINR(report.net)} subtitle="Revenue − expenses" />
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
              <h2 className="mb-4 font-bold text-navy-900">Expense report by category</h2>
              {report.expense_by_category?.length ? (
                <table className="w-full text-sm">
                  <tbody>
                    {report.expense_by_category.map((c) => (
                      <tr key={c.category} className="border-b border-slate-50">
                        <td className="py-2.5 font-medium text-navy-900">{c.category}</td>
                        <td className="py-2.5 text-right font-semibold">{formatINR(c.amount)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : <p className="py-8 text-center text-sm text-slate-400">No expenses this month.</p>}
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
              <h2 className="mb-4 font-bold text-navy-900">Revenue by category & top counterparties</h2>
              {report.revenue_by_category?.length ? (
                <table className="w-full text-sm">
                  <tbody>
                    {report.revenue_by_category.map((c) => (
                      <tr key={c.category} className="border-b border-slate-50">
                        <td className="py-2.5 font-medium text-navy-900">{c.category}</td>
                        <td className="py-2.5 text-right font-semibold text-brand-600">{formatINR(c.amount)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : <p className="py-4 text-center text-sm text-slate-400">No revenue this month.</p>}
              {report.top_counterparties?.length > 0 && (
                <>
                  <h3 className="mb-2 mt-6 text-xs font-bold uppercase tracking-wide text-slate-400">Top paid counterparties</h3>
                  <table className="w-full text-sm">
                    <tbody>
                      {report.top_counterparties.map((t) => (
                        <tr key={t.counterparty_name} className="border-b border-slate-50">
                          <td className="py-2 font-medium text-navy-900">{t.counterparty_name}</td>
                          <td className="py-2 text-right text-slate-500">{t.count} payments</td>
                          <td className="py-2 text-right font-semibold">{formatINR(t.total)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              )}
            </div>
          </div>

          <div className="mt-4 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
            <h2 className="border-b border-slate-100 px-5 py-4 font-bold text-navy-900">All transactions — {monthLabel(month)}</h2>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-100 bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                    <th className="px-5 py-3 font-semibold">Date</th>
                    <th className="px-4 py-3 font-semibold">Description</th>
                    <th className="px-4 py-3 font-semibold">Counterparty</th>
                    <th className="px-4 py-3 font-semibold">Category</th>
                    <th className="px-4 py-3 text-right font-semibold">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {(report.transactions || []).length ? report.transactions.map((t) => (
                    <tr key={t.id} className="border-b border-slate-50">
                      <td className="whitespace-nowrap px-5 py-3 text-slate-600">{formatDate(t.transaction_date)}</td>
                      <td className="px-4 py-3 font-medium text-navy-900">{t.description}</td>
                      <td className="px-4 py-3 text-slate-600">{t.counterparty_name || "—"}</td>
                      <td className="px-4 py-3 text-slate-600">{t.category_name || "Uncategorized"}</td>
                      <td className={`whitespace-nowrap px-4 py-3 text-right font-bold ${t.kind === "income" ? "text-brand-600" : "text-navy-900"}`}>
                        {t.kind === "income" ? "+" : "−"}{formatINR(t.amount)}
                      </td>
                    </tr>
                  )) : (
                    <tr><td colSpan={5} className="px-5 py-10 text-center text-slate-400">No transactions in {monthLabel(month)}.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
