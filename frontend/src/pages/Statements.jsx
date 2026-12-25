import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2, FileSpreadsheet, Link2, Loader2, UploadCloud,
} from "lucide-react";
import { apiErrorMessage, statementsApi } from "../services/api";
import { GhostButton, PageHeader, PrimaryButton } from "../components/ui";
import { formatDate, formatINR } from "../utils/format";

export default function Statements() {
  const [rec, setRec] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyId, setBusyId] = useState(null);
  const [lastImport, setLastImport] = useState(null);
  const [dragOver, setDragOver] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setRec(await statementsApi.reconciliation());
    } catch (err) {
      setError(apiErrorMessage(err, "Could not load reconciliation data."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleFile = async (file) => {
    if (!file) return;
    setError(""); setNotice("");
    const formData = new FormData();
    formData.append("file", file);
    try {
      const result = await statementsApi.importFile(formData);
      setLastImport(result);
      setNotice(`Imported ${result.rows_imported} transaction(s); skipped ${result.rows_skipped_duplicates} duplicate(s). Review the unmatched list below — they are saved in the ledger as “needs review”.`);
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Import failed. Expected a CSV/Excel with Date, Description and Amount (or Debit/Credit) columns."));
    }
  };

  const doMatch = async (statementTxn, ledgerTxn) => {
    setBusyId(statementTxn.id);
    setError("");
    try {
      await statementsApi.match({
        statement_transaction_id: statementTxn.id,
        transaction_id: ledgerTxn.id,
      });
      setNotice(`Matched “${statementTxn.description}” with “${ledgerTxn.description}”. Linked invoice (if any) marked paid.`);
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Matching failed."));
    } finally {
      setBusyId(null);
    }
  };

  const s = rec?.summary || { statement_transactions: 0, matched_count: 0, unmatched_count: 0, suggestion_count: 0, outstanding_invoice_count: 0 };

  return (
    <div>
      <PageHeader
        title="Bank Statement Analysis"
        subtitle="Import CSV or Excel statements. Duplicates are detected by hash, then lines are matched against invoices and ledger entries for reconciliation."
      />

      {error && <div className="mb-4 rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700 ring-1 ring-red-100">{error}</div>}
      {notice && <div className="mb-4 rounded-xl bg-brand-50 px-4 py-3 text-sm font-medium text-brand-700 ring-1 ring-brand-100">{notice}</div>}

      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => { e.preventDefault(); setDragOver(false); handleFile(e.dataTransfer.files?.[0]); }}
        className={`mb-5 rounded-3xl border-2 border-dashed px-6 py-9 text-center transition ${dragOver ? "border-brand-500 bg-brand-50" : "border-slate-300 bg-white"}`}
      >
        <div className="mx-auto flex h-13 w-13 items-center justify-center rounded-2xl bg-brand-50 p-3 text-brand-600">
          <UploadCloud className="h-7 w-7" />
        </div>
        <h3 className="mt-4 font-bold text-navy-900">Upload bank statement</h3>
        <p className="mx-auto mt-1 max-w-lg text-sm text-slate-500">
          CSV or Excel with columns like <span className="font-mono text-xs">Date, Narration/Description, Debit, Credit, Reference</span> (single Amount column also works).
          Try <span className="font-mono text-xs">sample_data/sample_bank_statement.csv</span> from the project folder.
        </p>
        <label className="mt-5 inline-flex cursor-pointer items-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-700">
          <FileSpreadsheet className="h-4 w-4" /> Choose file
          <input type="file" accept=".csv,.xlsx,.xls" className="hidden" onChange={(e) => { handleFile(e.target.files?.[0]); e.target.value = ""; }} />
        </label>
        {lastImport && (
          <p className="mt-3 text-xs text-slate-500">
            Last import <strong>{lastImport.filename}</strong>: {lastImport.rows_imported} imported · {lastImport.rows_skipped_duplicates} duplicates skipped
          </p>
        )}
      </div>

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ["Statement transactions", s.statement_transactions],
          ["Matched", s.matched_count],
          ["Unmatched", s.unmatched_count],
          ["Outstanding invoices", s.outstanding_invoice_count],
        ].map(([label, value]) => (
          <div key={label} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</p>
            <p className="mt-1.5 text-2xl font-bold text-navy-900">{loading ? "…" : value}</p>
          </div>
        ))}
      </div>

      {s.suggestion_count > 0 && (
        <div className="mb-5 rounded-2xl border border-amber-200 bg-amber-50 px-5 py-4 text-sm font-medium text-amber-800">
          {s.suggestion_count} suggested match(es) found (same amount within 7 days). Confirm them below to reconcile and mark linked invoices paid.
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="mb-4 font-bold text-navy-900">Unmatched statement transactions</h2>
          {loading ? (
            <p className="py-8 text-center text-sm text-slate-400"><Loader2 className="mr-2 inline h-4 w-4 animate-spin" />Loading…</p>
          ) : (rec?.unmatched_statement_transactions || []).length ? (
            <ul className="space-y-3">
              {rec.unmatched_statement_transactions.map((t) => (
                <li key={t.id} className="rounded-xl border border-slate-100 bg-slate-50/60 px-4 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-navy-900">{t.description}</p>
                    <span className={`text-sm font-bold ${t.kind === "income" ? "text-brand-600" : "text-navy-900"}`}>
                      {t.kind === "income" ? "+" : "−"}{formatINR(t.amount)}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-400">{formatDate(t.transaction_date)}{t.reference_number ? ` · Ref ${t.reference_number}` : ""}</p>
                  {rec.suggested_matches?.[String(t.id)] && (
                    <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg bg-white px-3 py-2 ring-1 ring-slate-200">
                      <Link2 className="h-4 w-4 text-brand-600" />
                      <span className="text-xs text-slate-600">
                        Suggested: <strong className="text-navy-900">{rec.suggested_matches[String(t.id)].description}</strong>
                        {" "}({formatDate(rec.suggested_matches[String(t.id)].transaction_date)})
                      </span>
                      <PrimaryButton
                        className="ml-auto !px-3 !py-1.5 text-xs"
                        disabled={busyId === t.id}
                        onClick={() => doMatch(t, rec.suggested_matches[String(t.id)])}
                      >
                        {busyId === t.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                        Confirm match
                      </PrimaryButton>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="py-8 text-center text-sm text-slate-400">No unmatched statement lines. Import a statement to begin reconciliation.</p>
          )}
        </div>

        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
            <h2 className="mb-4 font-bold text-navy-900">Reconciled pairs</h2>
            {(rec?.matched || []).length ? (
              <ul className="space-y-3">
                {rec.matched.map((pair, i) => (
                  <li key={i} className="rounded-xl bg-brand-50/60 px-4 py-3 ring-1 ring-brand-100">
                    <p className="text-sm font-semibold text-navy-900">{pair.statement_transaction.description}</p>
                    <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500">
                      <CheckCircle2 className="h-3.5 w-3.5 text-brand-600" />
                      ↔ {pair.ledger_transaction.description} · {formatINR(pair.ledger_transaction.amount)}
                    </p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="py-6 text-center text-sm text-slate-400">Nothing reconciled yet.</p>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
            <h2 className="mb-4 font-bold text-navy-900">Outstanding invoices</h2>
            {(rec?.outstanding_invoices || []).length ? (
              <ul className="space-y-2.5">
                {rec.outstanding_invoices.map((inv) => (
                  <li key={inv.id} className="flex items-center justify-between gap-3 rounded-xl bg-slate-50/70 px-4 py-2.5">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-navy-900">{inv.vendor_name || inv.invoice_number || "Invoice"}</p>
                      <p className="text-xs text-slate-400">
                        {inv.invoice_number || ""} · {inv.kind === "payable" ? "You pay" : "You receive"}
                        {inv.due_date ? ` · due ${formatDate(inv.due_date)}` : ""}
                      </p>
                    </div>
                    <span className="shrink-0 text-sm font-bold text-navy-900">{formatINR(inv.total_amount)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="py-6 text-center text-sm text-slate-400">No outstanding invoices.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
