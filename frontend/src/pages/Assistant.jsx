import { useEffect, useRef, useState } from "react";
import { Bot, Loader2, Send, User } from "lucide-react";
import { apiErrorMessage, assistantApi } from "../services/api";
import { PageHeader } from "../components/ui";
import { formatINR } from "../utils/format";

const SUGGESTIONS = [
  "What are my expenses this month?",
  "Compare my monthly revenue",
  "Which supplier received the highest payments?",
  "Why did my expenses increase?",
  "What are my outstanding invoices?",
  "What is my net profit?",
  "Show me unusual expenses",
  "Give me a financial overview",
];

function DataTable({ data }) {
  if (!data || typeof data !== "object") return null;

  const rows =
    data.by_category?.map((c) => [c.category, formatINR(c.amount)]) ||
    data.top?.map((t) => [t.counterparty_name, `${formatINR(t.total)} · ${t.count} payments`]) ||
    data.trend?.map((t) => [t.month, formatINR(t.revenue)]) ||
    data.category_changes?.map((c) => [c.category, `${formatINR(c.last_month)} → ${formatINR(c.this_month)}`]) ||
    data.anomalies?.map((a) => [a.description, formatINR(a.amount)]) ||
    data.invoices?.map((i) => [i.vendor_name || i.invoice_number || "Invoice", formatINR(i.total_amount)]);

  if (!rows || !rows.length) return null;

  return (
    <div className="mt-3 overflow-hidden rounded-xl border border-slate-200">
      <table className="w-full text-left text-xs">
        <tbody>
          {rows.slice(0, 8).map(([label, value], i) => (
            <tr key={i} className={i % 2 ? "bg-slate-50" : "bg-white"}>
              <td className="px-3 py-2 font-medium text-navy-900">{label}</td>
              <td className="px-3 py-2 text-right text-slate-600">{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Assistant() {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Hi! I'm your finance assistant. I answer using your actual ledger data — try asking about this month's expenses, your top suppliers, outstanding invoices, or why spending changed.",
      intent: "greeting",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const send = async (rawText) => {
    const text = (rawText ?? input).trim();
    if (!text || busy) return;
    setError("");
    setMessages((m) => [...m, { role: "user", text }]);
    setInput("");
    setBusy(true);
    try {
      const result = await assistantApi.chat(text);
      setMessages((m) => [...m, {
        role: "assistant", text: result.answer, intent: result.intent,
        tools: result.tools_used, data: result.data,
      }]);
    } catch (err) {
      setError(apiErrorMessage(err, "The assistant could not answer right now. Is the backend running?"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-[calc(100vh-180px)] min-h-[520px] flex-col">
      <PageHeader
        title="AI Finance Assistant"
        subtitle="Answers are computed from your real PostgreSQL records (intent → database tools → answer). Gemini, when configured, only rephrases — numbers always come from your ledger."
      />

      {error && <div className="mb-4 rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700 ring-1 ring-red-100">{error}</div>}

      <div className="mb-4 flex flex-wrap gap-2">
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            onClick={() => send(s)}
            disabled={busy}
            className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-navy-900 shadow-sm transition hover:border-brand-500 hover:text-brand-700 disabled:opacity-50"
          >
            {s}
          </button>
        ))}
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto rounded-3xl border border-slate-200 bg-white p-5 shadow-card">
        {messages.map((msg, i) => (
          <div key={i} className={`flex gap-3 ${msg.role === "user" ? "flex-row-reverse" : ""}`}>
            <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${msg.role === "user" ? "bg-navy-900 text-white" : "bg-brand-600 text-white"}`}>
              {msg.role === "user" ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
            </div>
            <div className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${msg.role === "user" ? "bg-navy-900 text-white" : "bg-slate-50 text-slate-700 ring-1 ring-slate-100"}`}>
              <p>{msg.text}</p>
              <DataTable data={msg.data} />
              {msg.intent && msg.role === "assistant" && (
                <p className="mt-2 text-[10px] uppercase tracking-wide text-slate-400">
                  {msg.tools?.length ? `Tool: ${msg.tools.join(", ")} · ` : ""}Computed from your records
                </p>
              )}
            </div>
          </div>
        ))}
        {busy && (
          <div className="flex items-center gap-2 text-sm text-slate-400">
            <Loader2 className="h-4 w-4 animate-spin" /> Crunching your numbers…
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form
        onSubmit={(e) => { e.preventDefault(); send(); }}
        className="mt-4 flex gap-2"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about your finances — e.g. “What are my expenses this month?”"
          className="flex-1 rounded-2xl border border-slate-200 bg-white px-4 py-3.5 text-sm shadow-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="inline-flex items-center gap-2 rounded-2xl bg-brand-600 px-5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-50"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />} Ask
        </button>
      </form>
    </div>
  );
}
