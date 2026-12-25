import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle, CheckCircle2, Eye, FileText, Loader2, RefreshCw, Trash2, UploadCloud, X,
} from "lucide-react";
import { apiErrorMessage, documentsApi } from "../services/api";
import {
  GhostButton, Modal, PageHeader, PrimaryButton, StatusBadge, inputCls, labelCls,
} from "../components/ui";
import { formatDate, formatINR } from "../utils/format";

const EMPTY_FORM = {
  kind: "payable", vendor_name: "", gstin: "", invoice_number: "",
  invoice_date: "", due_date: "", subtotal: "", tax_amount: "", total_amount: "", currency: "INR",
};

function toForm(doc) {
  return {
    kind: doc.kind || "payable",
    vendor_name: doc.vendor_name || "",
    gstin: doc.gstin || "",
    invoice_number: doc.invoice_number || "",
    invoice_date: doc.invoice_date || "",
    due_date: doc.due_date || "",
    subtotal: doc.subtotal ?? "",
    tax_amount: doc.tax_amount ?? "",
    total_amount: doc.total_amount ?? "",
    currency: doc.currency || "INR",
  };
}

export default function Invoices() {
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [dragOver, setDragOver] = useState(false);
  const [kindFilter, setKindFilter] = useState("");
  const [selected, setSelected] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [previewUrl, setPreviewUrl] = useState("");
  const [previewLoading, setPreviewLoading] = useState(false);
  const fileInputRef = useRef(null);

  const load = useCallback(async () => {
    try {
      const data = await documentsApi.list(kindFilter ? { kind: kindFilter } : {});
      setDocs(data);
      setSelected((prev) => {
        if (!prev) return prev;
        const fresh = data.find((d) => d.id === prev.id);
        return fresh ? { ...prev, ...fresh } : prev;
      });
    } catch (err) {
      setError(apiErrorMessage(err, "Could not load invoices."));
    } finally {
      setLoading(false);
    }
  }, [kindFilter]);

  useEffect(() => { load(); }, [load]);

  // Poll while any document is still processing
  const anyProcessing = docs.some((d) => ["uploaded", "processing"].includes(d.status));
  useEffect(() => {
    if (!anyProcessing) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [anyProcessing, load]);

  const openDetail = async (doc) => {
    setError(""); setNotice("");
    try {
      const full = await documentsApi.get(doc.id);
      setSelected(full);
      setForm(toForm(full));
      setPreviewUrl("");
    } catch (err) {
      setError(apiErrorMessage(err, "Could not open this invoice."));
    }
  };

  const showPreview = async () => {
    if (!selected) return;
    setPreviewLoading(true);
    try {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      const url = await documentsApi.previewUrl(selected.id);
      setPreviewUrl(url);
    } catch (err) {
      setError(apiErrorMessage(err, "Could not load the file preview."));
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleFiles = async (files) => {
    const fileList = Array.from(files || []);
    if (!fileList.length) return;
    setError(""); setNotice("");
    for (const file of fileList) {
      const ext = file.name.split(".").pop().toLowerCase();
      if (!["pdf", "png", "jpg", "jpeg"].includes(ext)) {
        setError(`"${file.name}" is not supported — upload PDF, PNG, JPG or JPEG invoices.`);
        continue;
      }
      setUploading(true);
      setProgress(0);
      try {
        const formData = new FormData();
        formData.append("file", file);
        formData.append("kind", kindFilter || "payable");
        const created = await documentsApi.upload(formData, (e) => {
          if (e.total) setProgress(Math.round((e.loaded / e.total) * 100));
        });
        if (created.is_duplicate) {
          setNotice(`"${file.name}" flagged as a possible duplicate: ${created.duplicate_reason || "identical invoice already exists."} Open it to review before approving.`);
        } else {
          setNotice(`"${file.name}" uploaded — OCR & extraction running. It will appear below in a few seconds.`);
        }
      } catch (err) {
        setError(apiErrorMessage(err, `Upload of ${file.name} failed.`));
      } finally {
        setUploading(false);
      }
    }
    load();
  };

  const saveCorrection = async () => {
    if (!selected) return;
    setSaving(true); setError(""); setNotice("");
    try {
      const payload = {
        kind: form.kind, vendor_name: form.vendor_name || null, gstin: form.gstin || null,
        invoice_number: form.invoice_number || null,
        invoice_date: form.invoice_date || null, due_date: form.due_date || null,
        subtotal: form.subtotal === "" ? null : Number(form.subtotal),
        tax_amount: form.tax_amount === "" ? null : Number(form.tax_amount),
        total_amount: form.total_amount === "" ? null : Number(form.total_amount),
        currency: form.currency || null,
      };
      const updated = await documentsApi.update(selected.id, payload);
      setSelected(updated);
      setNotice("Corrections saved.");
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Could not save corrections."));
    } finally {
      setSaving(false);
    }
  };

  const approve = async () => {
    if (!selected) return;
    setSaving(true); setError(""); setNotice("");
    try {
      // Persist any pending edits first so approval posts exactly what the user sees.
      await saveCorrectionSilent();
      const result = await documentsApi.approve(selected.id);
      setNotice("Invoice approved — a matching transaction was created in the ledger (Expenses page).");
      setSelected(result.document);
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Approval failed."));
    } finally {
      setSaving(false);
    }
  };

  const saveCorrectionSilent = async () => {
    const payload = {
      kind: form.kind, vendor_name: form.vendor_name || null, gstin: form.gstin || null,
      invoice_number: form.invoice_number || null,
      invoice_date: form.invoice_date || null, due_date: form.due_date || null,
      subtotal: form.subtotal === "" ? null : Number(form.subtotal),
      tax_amount: form.tax_amount === "" ? null : Number(form.tax_amount),
      total_amount: form.total_amount === "" ? null : Number(form.total_amount),
      currency: form.currency || null,
    };
    await documentsApi.update(selected.id, payload);
  };

  const reprocess = async () => {
    if (!selected) return;
    setSaving(true); setError(""); setNotice("");
    try {
      const updated = await documentsApi.reprocess(selected.id);
      setSelected(updated);
      setNotice("Reprocessing started — OCR and extraction will re-run.");
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Could not reprocess this invoice."));
    } finally {
      setSaving(false);
    }
  };

  const removeDoc = async (doc) => {
    if (!window.confirm(`Delete ${doc.original_filename}? This removes the stored file.`)) return;
    try {
      await documentsApi.remove(doc.id);
      setNotice("Invoice deleted.");
      if (selected?.id === doc.id) setSelected(null);
      load();
    } catch (err) {
      setError(apiErrorMessage(err, "Could not delete this invoice."));
    }
  };

  const onFormChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  return (
    <div>
      <PageHeader
        title="Invoice Intelligence"
        subtitle="Upload PDF or image invoices. OCR + AI extract vendor, GSTIN, dates, tax and total — you review and approve before anything hits the ledger."
        actions={
          <select value={kindFilter} onChange={(e) => setKindFilter(e.target.value)} className={`${inputCls} w-44`}>
            <option value="">All types</option>
            <option value="payable">Payable (bills you pay)</option>
            <option value="receivable">Receivable (you bill)</option>
          </select>
        }
      />

      {error && <div className="mb-4 rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700 ring-1 ring-red-100">{error}</div>}
      {notice && <div className="mb-4 rounded-xl bg-brand-50 px-4 py-3 text-sm font-medium text-brand-700 ring-1 ring-brand-100">{notice}</div>}

      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => { e.preventDefault(); setDragOver(false); handleFiles(e.dataTransfer.files); }}
        className={`mb-5 rounded-3xl border-2 border-dashed px-6 py-10 text-center transition ${dragOver ? "border-brand-500 bg-brand-50" : "border-slate-300 bg-white"}`}
      >
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
          {uploading ? <Loader2 className="h-7 w-7 animate-spin" /> : <UploadCloud className="h-7 w-7" />}
        </div>
        <h3 className="mt-4 font-bold text-navy-900">Drag & drop invoices here</h3>
        <p className="mt-1 text-sm text-slate-500">PDF, PNG, JPG up to 25 MB. {kindFilter === "receivable" ? "These will be saved as receivables (sales invoices)." : "These will be saved as payables (vendor bills) by default."}</p>
        <button
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
          className="mt-5 inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {uploading ? `Uploading… ${progress}%` : "Browse files"}
        </button>
        <input ref={fileInputRef} type="file" accept=".pdf,.png,.jpg,.jpeg" multiple className="hidden"
          onChange={(e) => { handleFiles(e.target.files); e.target.value = ""; }} />
        {uploading && (
          <div className="mx-auto mt-4 h-2 w-64 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full bg-brand-600 transition-all" style={{ width: `${progress}%` }} />
          </div>
        )}
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-left text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                <th className="px-5 py-3.5 font-semibold">Invoice</th>
                <th className="px-4 py-3.5 font-semibold">Vendor / Customer</th>
                <th className="px-4 py-3.5 font-semibold">Date</th>
                <th className="px-4 py-3.5 font-semibold">Total</th>
                <th className="px-4 py-3.5 font-semibold">Extraction</th>
                <th className="px-4 py-3.5 font-semibold">Status</th>
                <th className="px-4 py-3.5 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr><td colSpan={7} className="px-5 py-12 text-center text-slate-400"><Loader2 className="mr-2 inline h-4 w-4 animate-spin" />Loading invoices…</td></tr>
              )}
              {!loading && docs.length === 0 && (
                <tr><td colSpan={7} className="px-5 py-12 text-center text-slate-400">No invoices yet. Upload your first invoice above.</td></tr>
              )}
              {docs.map((doc) => (
                <tr key={doc.id} className="border-b border-slate-50 hover:bg-slate-50/70">
                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-2.5">
                      <FileText className="h-4 w-4 shrink-0 text-slate-400" />
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-navy-900">{doc.invoice_number || doc.original_filename}</p>
                        <p className="truncate text-xs text-slate-400">{doc.original_filename}</p>
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3.5">
                    <p className="font-medium text-navy-900">{doc.vendor_name || "—"}</p>
                    {doc.gstin && <p className="text-xs text-slate-400">GSTIN {doc.gstin}</p>}
                    {doc.is_duplicate && (
                      <p className="mt-0.5 flex items-center gap-1 text-xs font-semibold text-red-600">
                        <AlertTriangle className="h-3.5 w-3.5" /> Possible duplicate
                      </p>
                    )}
                  </td>
                  <td className="px-4 py-3.5 text-slate-600">{formatDate(doc.invoice_date)}</td>
                  <td className="px-4 py-3.5 font-semibold text-navy-900">{doc.total_amount != null ? formatINR(doc.total_amount) : "—"}</td>
                  <td className="px-4 py-3.5 text-xs text-slate-500">
                    {doc.ocr_source && <span>OCR: {doc.ocr_source}<br /></span>}
                    {doc.extraction_source && <span>Extracted by: {doc.extraction_source}{doc.extraction_confidence != null ? ` (${Math.round(doc.extraction_confidence * 100)}%)` : ""}</span>}
                    {!doc.ocr_source && !doc.extraction_source && "—"}
                  </td>
                  <td className="px-4 py-3.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusBadge status={doc.status} />
                      {doc.status === "approved" && <StatusBadge status={doc.paid_status} />}
                      {["uploaded", "processing"].includes(doc.status) && <Loader2 className="h-4 w-4 animate-spin text-violet-500" />}
                    </div>
                  </td>
                  <td className="px-4 py-3.5">
                    <div className="flex items-center justify-end gap-1">
                      <button onClick={() => openDetail(doc)} className="rounded-lg p-2 text-slate-500 hover:bg-brand-50 hover:text-brand-700" title="Review invoice">
                        <Eye className="h-4.5 w-4.5" />
                      </button>
                      <button onClick={() => removeDoc(doc)} className="rounded-lg p-2 text-slate-500 hover:bg-red-50 hover:text-red-600" title="Delete">
                        <Trash2 className="h-4.5 w-4.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <Modal open={!!selected} title="Invoice review" onClose={() => setSelected(null)} wide>
        {selected && (
          <div>
            <div className="mb-5 flex flex-wrap items-center gap-2">
              <StatusBadge status={selected.status} />
              <StatusBadge status={selected.paid_status} />
              <span className="text-xs text-slate-500">
                {selected.original_filename} · OCR: {selected.ocr_source || "—"} · Extraction: {selected.extraction_source || "—"}
                {selected.extraction_confidence != null ? ` (${Math.round(selected.extraction_confidence * 100)}% fields found)` : ""}
              </span>
              <button onClick={showPreview} disabled={previewLoading} className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-navy-900 hover:bg-slate-50 disabled:opacity-60">
                {previewLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Eye className="h-3.5 w-3.5" />} {previewUrl ? "Reload preview" : "Preview file"}
              </button>
            </div>

            {selected.error_message && (
              <div className="mb-4 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-100">
                <strong>Note:</strong> {selected.error_message}
              </div>
            )}
            {selected.is_duplicate && (
              <div className="mb-4 flex gap-2 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-100">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span><strong>Possible duplicate:</strong> {selected.duplicate_reason} Approval is blocked until this is resolved (delete one copy).</span>
              </div>
            )}

            {previewUrl && (
              <div className="mb-5 overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
                {selected.mime_type?.includes("image") ? (
                  <img src={previewUrl} alt="Invoice preview" className="max-h-96 w-full object-contain" />
                ) : (
                  <iframe src={previewUrl} title="Invoice PDF preview" className="h-96 w-full" />
                )}
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <label className={labelCls}>Type</label>
                <select name="kind" value={form.kind} onChange={onFormChange} className={inputCls}>
                  <option value="payable">Payable (vendor bill)</option>
                  <option value="receivable">Receivable (sales invoice)</option>
                </select>
              </div>
              <div className="sm:col-span-2">
                <label className={labelCls}>Vendor / Customer name</label>
                <input name="vendor_name" value={form.vendor_name} onChange={onFormChange} className={inputCls} placeholder="e.g. Sharma Traders" />
              </div>
              <div>
                <label className={labelCls}>GSTIN</label>
                <input name="gstin" value={form.gstin} onChange={onFormChange} className={inputCls} placeholder="27AAKCS1234F1Z5" maxLength={15} />
              </div>
              <div>
                <label className={labelCls}>Invoice number</label>
                <input name="invoice_number" value={form.invoice_number} onChange={onFormChange} className={inputCls} placeholder="INV-2026-001" />
              </div>
              <div>
                <label className={labelCls}>Currency</label>
                <input name="currency" value={form.currency} onChange={onFormChange} className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>Invoice date</label>
                <input name="invoice_date" type="date" value={form.invoice_date} onChange={onFormChange} className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>Due date</label>
                <input name="due_date" type="date" value={form.due_date} onChange={onFormChange} className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>Subtotal (before tax)</label>
                <input name="subtotal" type="number" step="0.01" value={form.subtotal} onChange={onFormChange} className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>Tax amount</label>
                <input name="tax_amount" type="number" step="0.01" value={form.tax_amount} onChange={onFormChange} className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>Total amount</label>
                <input name="total_amount" type="number" step="0.01" value={form.total_amount} onChange={onFormChange} className={inputCls} />
              </div>
            </div>

            {form.subtotal !== "" && form.tax_amount !== "" && form.total_amount !== "" && (
              <p className="mt-3 text-xs text-slate-500">
                Check: subtotal + tax = {formatINR(Number(form.subtotal) + Number(form.tax_amount))} vs total {formatINR(Number(form.total_amount))}
                {Math.abs(Number(form.subtotal) + Number(form.tax_amount) - Number(form.total_amount)) > 1
                  ? " — mismatch, please verify." : " ✓"}
              </p>
            )}

            {selected.ocr_text && (
              <details className="mt-5 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
                <summary className="cursor-pointer text-xs font-bold uppercase tracking-wide text-slate-500">OCR / extracted text</summary>
                <pre className="mt-3 max-h-56 overflow-auto whitespace-pre-wrap text-xs leading-relaxed text-slate-700">{selected.ocr_text}</pre>
              </details>
            )}

            <div className="mt-6 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-5">
              {selected.status === "approved" ? (
                <span className="inline-flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-700 ring-1 ring-emerald-100">
                  <CheckCircle2 className="h-4 w-4" /> Approved — posted to the ledger
                </span>
              ) : (
                <PrimaryButton onClick={approve} disabled={saving}>
                  {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
                  Approve & create transaction
                </PrimaryButton>
              )}
              <GhostButton onClick={saveCorrection} disabled={saving}>Save corrections</GhostButton>
              <GhostButton onClick={reprocess} disabled={saving}>
                <RefreshCw className="h-4 w-4" /> Re-run OCR & extraction
              </GhostButton>
              <button onClick={() => setSelected(null)} className="ml-auto inline-flex items-center gap-1 rounded-xl px-3 py-2.5 text-sm font-semibold text-slate-500 hover:bg-slate-100">
                <X className="h-4 w-4" /> Close
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
