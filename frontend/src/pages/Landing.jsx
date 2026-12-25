
import { Link } from "react-router-dom";
import {
  ArrowRight, BarChart3, Bot, FileText, Landmark, Receipt, ShieldCheck, Sparkles, UploadCloud,
} from "lucide-react";

const FEATURES = [
  {
    icon: FileText,
    title: "Invoice Intelligence",
    text: "Upload PDF or image invoices. PaddleOCR reads them, AI extracts vendor, GSTIN, dates, tax and totals — duplicates are flagged automatically.",
  },
  {
    icon: Receipt,
    title: "Smart Expense Management",
    text: "Auto-categorisation from rules and a machine-learning model that learns from your corrections, plus unusual-expense detection.",
  },
  {
    icon: Landmark,
    title: "Bank Reconciliation",
    text: "Import CSV/Excel statements, duplicates are skipped, and statement lines are matched against invoices and ledger entries.",
  },
  {
    icon: Bot,
    title: "AI Finance Assistant",
    text: "Ask “What are my expenses this month?” or “Which supplier got the highest payments?” — answers computed from your real records.",
  },
  {
    icon: BarChart3,
    title: "Reports & Exports",
    text: "Monthly, expense, revenue and cash-flow reports with CSV, Excel and PDF exports.",
  },
  {
    icon: ShieldCheck,
    title: "Private & Local",
    text: "Runs entirely on your machine with PostgreSQL. No Docker, no cloud lock-in. Your books stay yours.",
  },
];

const STEPS = [
  { icon: UploadCloud, title: "Upload", text: "Drop an invoice PDF/image or a bank statement CSV." },
  { icon: Sparkles, title: "AI extracts & checks", text: "OCR + AI pull out the numbers and flag duplicates or mismatches." },
  { icon: BarChart3, title: "Review & approve", text: "Correct anything in one click — it flows into your dashboard and reports." },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-white text-navy-900">
      <header className="sticky top-0 z-40 border-b border-slate-100 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 text-white">
              <BarChart3 className="h-5 w-5" />
            </div>
            <span className="text-lg font-bold">
              LedgerMind <span className="text-brand-600">AI</span>
            </span>
          </div>
          <div className="flex items-center gap-2">
            <Link to="/login" className="rounded-xl px-4 py-2.5 text-sm font-semibold text-navy-900 hover:bg-slate-100">
              Log in
            </Link>
            <Link to="/register" className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-700">
              Get started <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </header>

      <section className="relative overflow-hidden">
        <div className="pointer-events-none absolute -right-40 -top-40 h-[480px] w-[480px] rounded-full bg-brand-50" />
        <div className="pointer-events-none absolute -left-52 top-72 h-[420px] w-[420px] rounded-full bg-slate-100" />
        <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-5 pb-20 pt-16 lg:grid-cols-2 lg:pt-24">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full bg-brand-50 px-3.5 py-1.5 text-xs font-semibold text-brand-700 ring-1 ring-brand-100">
              <Sparkles className="h-3.5 w-3.5" /> AI-powered financial intelligence
            </span>
            <h1 className="mt-6 text-4xl font-bold leading-[1.12] tracking-tight sm:text-5xl">
              Your books, understood by <span className="text-brand-600">AI</span>.
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-slate-600">
              Upload invoices and bank statements — LedgerMind extracts every number with OCR and AI,
              reconciles your accounts, and answers questions about your money in plain English.
              All locally, on your own machine.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/register" className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-6 py-3.5 text-sm font-semibold text-white shadow-lg shadow-brand-600/20 transition hover:bg-brand-700">
                Create free account <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/login" className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-6 py-3.5 text-sm font-semibold text-navy-900 shadow-sm transition hover:bg-slate-50">
                Log in
              </Link>
            </div>
          </div>

          <div className="relative">
            <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-2xl shadow-navy-900/10">
              <div className="flex items-center justify-between">
                <p className="text-sm font-bold">Cash flow — last 6 months</p>
                <span className="rounded-full bg-brand-50 px-2.5 py-1 text-[11px] font-semibold text-brand-700">Live from your data</span>
              </div>
              <div className="mt-5 flex h-40 items-end gap-3">
                {[45, 62, 52, 78, 70, 92].map((h, i) => (
                  <div key={i} className="flex flex-1 flex-col items-center gap-2">
                    <div className="w-full rounded-t-lg bg-gradient-to-t from-brand-600 to-brand-500" style={{ height: `${h * 1.5}px` }} />
                    <span className="text-[10px] font-medium text-slate-400">
                      {["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][i]}
                    </span>
                  </div>
                ))}
              </div>
              <div className="mt-6 grid grid-cols-3 gap-3 border-t border-slate-100 pt-5 text-center">
                <div><p className="text-[11px] font-semibold uppercase text-slate-400">Revenue</p><p className="mt-1 font-bold text-navy-900">₹9.4L</p></div>
                <div><p className="text-[11px] font-semibold uppercase text-slate-400">Expenses</p><p className="mt-1 font-bold text-navy-900">₹6.1L</p></div>
                <div><p className="text-[11px] font-semibold uppercase text-brand-600">Net</p><p className="mt-1 font-bold text-brand-600">₹3.3L</p></div>
              </div>
            </div>
            <div className="absolute -bottom-5 -left-4 hidden items-center gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-xl sm:flex">
              <div className="rounded-xl bg-brand-50 p-2 text-brand-600"><FileText className="h-5 w-5" /></div>
              <div>
                <p className="text-xs font-bold text-navy-900">Invoice #INV-2026-008 extracted</p>
                <p className="text-[11px] text-slate-500">GSTIN · tax · total verified — ready to approve</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="border-y border-slate-100 bg-slate-50">
        <div className="mx-auto grid max-w-7xl gap-8 px-5 py-16 md:grid-cols-3">
          {STEPS.map(({ icon: Icon, title, text }) => (
            <div key={title} className="flex gap-4">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-white text-brand-600 shadow-card">
                <Icon className="h-6 w-6" />
              </div>
              <div>
                <h3 className="font-bold">{title}</h3>
                <p className="mt-1 text-sm leading-relaxed text-slate-600">{text}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-5 py-20">
        <h2 className="text-center text-3xl font-bold tracking-tight">Everything your finance workflow needs</h2>
        <p className="mx-auto mt-3 max-w-2xl text-center text-slate-600">
          One local application for invoices, expenses, bank reconciliation, reports and an AI assistant that knows your numbers.
        </p>
        <div className="mt-12 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <div key={title} className="rounded-3xl border border-slate-200 bg-white p-7 shadow-card transition hover:-translate-y-1 hover:shadow-xl">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
                <Icon className="h-6 w-6" />
              </div>
              <h3 className="mt-5 text-lg font-bold">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{text}</p>
            </div>
          ))}
        </div>
        <div className="mt-16 overflow-hidden rounded-3xl bg-navy-900 px-8 py-12 text-center">
          <h2 className="text-2xl font-bold text-white sm:text-3xl">Run LedgerMind AI on your own machine</h2>
          <p className="mx-auto mt-3 max-w-xl text-sm text-slate-300">
            FastAPI + PostgreSQL + React. No Docker, no cloud accounts — just Python, Node and Postgres locally.
          </p>
          <Link to="/register" className="mt-7 inline-flex items-center gap-2 rounded-xl bg-brand-600 px-6 py-3.5 text-sm font-semibold text-white shadow-lg transition hover:bg-brand-700">
            Start using LedgerMind <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </section>

      <footer className="border-t border-slate-100 py-8 text-center text-xs text-slate-400">
        LedgerMind AI — local financial intelligence. Built with FastAPI, PostgreSQL, PaddleOCR, Gemini, LangGraph, Scikit-learn and React.
      </footer>
    </div>
  );
}
