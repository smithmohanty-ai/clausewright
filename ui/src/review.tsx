import { ArrowRight, Check, Flag, Pencil, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { DocView, Field, JobTree, Scalar } from "./types";

export const usd = (n: number, d = 5) => `$${n.toFixed(d)}`;

export function show(v: Scalar): string {
  if (v === null) return "none";
  if (typeof v === "number" && v >= 1000) return v.toLocaleString("en-US");
  return String(v);
}

/** Reads what a reviewer typed: true/false, a number, empty for none, else text. */
export function parseValue(raw: string): Scalar {
  const t = raw.trim();
  if (t === "" || t.toLowerCase() === "none" || t.toLowerCase() === "null")
    return null;
  if (/^(true|false)$/i.test(t)) return t.toLowerCase() === "true";
  const num = t.replace(/[$,\s]/g, "");
  if (/^-?\d+(\.\d+)?$/.test(num)) return Number(num);
  return t;
}

const STATUS: Record<string, { label: string; chip: string }> = {
  accepted: { label: "accepted", chip: "bg-emerald-100 text-emerald-800" },
  resolved_by_reread: { label: "re-read", chip: "bg-amber-100 text-amber-800" },
  needs_review: { label: "needs review", chip: "bg-red-100 text-red-700" },
  corrected: { label: "corrected", chip: "bg-blue-100 text-blue-800" },
  confirmed: { label: "confirmed", chip: "bg-emerald-600 text-white" },
};

function fieldStatus(f: Field) {
  const d = f.effective.decided_by;
  if (d) return d.action === "correct" ? STATUS.corrected : STATUS.confirmed;
  return STATUS[f.status];
}

export function DocumentList({
  tree,
  selected,
  onSelect,
}: {
  tree: JobTree;
  selected: string | null;
  onSelect: (d: string) => void;
}) {
  return (
    <aside
      className="w-56 shrink-0 overflow-y-auto border-r bg-white"
      data-testid="doc-list"
    >
      <div className="border-b px-4 py-2 text-xs text-zinc-500">
        Job #{tree.job.job_id} · {tree.job.mode} · {tree.documents.length}{" "}
        documents
      </div>
      <ul>
        {tree.documents.map((d) => {
          const chip =
            d.status === "rejected"
              ? { t: "rejected", c: "bg-zinc-200 text-zinc-700" }
              : d.needs_review.length
                ? {
                    t: `${d.needs_review.length} to review`,
                    c: "bg-red-100 text-red-700",
                  }
                : d.reread
                  ? {
                      t: `${d.reread} re-read`,
                      c: "bg-amber-100 text-amber-800",
                    }
                  : { t: "clean", c: "bg-emerald-100 text-emerald-800" };
          return (
            <li key={d.doc_id}>
              <button
                type="button"
                data-testid={`doc-${d.doc_id}`}
                onClick={() => onSelect(d.doc_id)}
                className={`flex w-full items-center gap-2 border-b px-4 py-2 text-left text-[13px] hover:bg-zinc-50 ${selected === d.doc_id ? "bg-blue-50" : ""}`}
              >
                <span className="font-medium">{d.doc_id}</span>
                <span
                  className={`ml-auto rounded px-1.5 py-0.5 text-[10px] font-semibold ${chip.c}`}
                >
                  {chip.t}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </aside>
  );
}

export function ReviewPane({
  view,
  onChanged,
}: {
  view: DocView;
  onChanged: () => Promise<void>;
}) {
  const [picked, setPicked] = useState<string | null>(
    view.fields.find(
      (f) => f.status === "needs_review" && !f.effective.decided_by,
    )?.field ??
      view.fields.find((f) => f.flag_reason)?.field ??
      null,
  );
  const [labels, setLabels] = useState(false);
  const field = view.fields.find((f) => f.field === picked) ?? null;
  const textRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!field?.clause_id) return;
    textRef.current
      ?.querySelector(`[data-clause="${CSS.escape(field.clause_id)}"]`)
      ?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [field]);

  const flagged = view.fields.filter((f) => f.flag_reason);

  return (
    <div className="flex min-w-0 flex-1">
      <section
        className="min-w-0 flex-1 overflow-y-auto bg-white"
        ref={textRef}
        data-testid="contract"
      >
        <div className="sticky top-0 z-10 flex items-center gap-2 border-b bg-white/95 px-6 py-2 text-xs text-zinc-500">
          <b className="text-zinc-800">{view.document.doc_id}</b> · {view.title}{" "}
          · {view.document.tokens_in + view.document.tokens_out} tokens · est.{" "}
          {usd(view.document.cost_usd)}
          {field?.clause_id && (
            <span className="ml-auto rounded bg-yellow-100 px-2 py-0.5 text-yellow-900">
              {field.field} ← clause {field.clause_id}
            </span>
          )}
        </div>
        <div className="px-6 py-4 font-serif text-[14px] leading-relaxed">
          {view.lines.map((ln) => {
            const lit = field?.clause_id && ln.clause_id === field.clause_id;
            const owners = view.fields.filter(
              (f) => f.clause_id && f.clause_id === ln.clause_id,
            );
            const heading = !ln.clause_id && ln.text.trim() !== "";
            return (
              <div
                key={ln.n}
                data-clause={ln.clause_id ?? undefined}
                data-testid={
                  ln.clause_id ? `clause-${ln.clause_id}` : undefined
                }
                data-lit={lit ? "true" : undefined}
                className={`group flex gap-3 rounded px-2 ${lit ? "bg-yellow-100 ring-2 ring-yellow-300" : owners.length ? "hover:bg-zinc-50" : ""} ${heading ? "mt-3 font-sans text-[12px] font-semibold tracking-wide text-zinc-500" : ""}`}
              >
                <span className="w-8 shrink-0 pt-0.5 text-right font-sans text-[10px] text-zinc-400">
                  {ln.clause_id && !ln.text.startsWith(ln.clause_id) ? ln.clause_id : ""}
                </span>
                <span className="min-h-[1.2em] flex-1 whitespace-pre-wrap">
                  {ln.text}
                </span>
                {owners.length > 0 && (
                  <span className="shrink-0 pt-0.5 font-sans">
                    {owners.map((o) => (
                      <button
                        type="button"
                        key={o.field}
                        onClick={() => setPicked(o.field)}
                        className="ml-1 rounded bg-blue-50 px-1.5 text-[10px] text-blue-800 hover:bg-blue-100"
                      >
                        {o.field}
                      </button>
                    ))}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <aside className="flex w-[440px] shrink-0 flex-col overflow-y-auto border-l bg-zinc-50">
        <div className="flex items-center justify-between border-b bg-white px-4 py-2">
          <h2 className="text-sm font-semibold">Extracted fields</h2>
          <label className="flex items-center gap-1.5 text-xs text-zinc-500">
            <input
              type="checkbox"
              data-testid="show-labels"
              checked={labels}
              onChange={(e) => setLabels(e.target.checked)}
            />
            compare with gold labels
          </label>
        </div>

        {flagged.length > 0 && (
          <div
            className="border-b bg-amber-50/60 px-4 py-2.5"
            data-testid="flags"
          >
            <h3 className="mb-1.5 flex items-center gap-1 text-xs font-semibold tracking-wide text-amber-900 uppercase">
              <Flag className="size-3" /> Flags ({flagged.length})
            </h3>
            <ul className="space-y-1.5">
              {flagged.map((f) => (
                <li key={f.field}>
                  <button
                    type="button"
                    data-testid={`flag-${f.field}`}
                    onClick={() => setPicked(f.field)}
                    className="w-full rounded-md border border-amber-200 bg-white px-2.5 py-1.5 text-left text-xs hover:border-amber-400"
                  >
                    <div className="flex items-center gap-1.5">
                      <b className="text-[13px]">{f.field}</b>
                      <span
                        className={`ml-auto rounded px-1.5 text-[10px] font-semibold ${fieldStatus(f).chip}`}
                      >
                        {fieldStatus(f).label}
                      </span>
                    </div>
                    <div className="text-amber-900">{f.flag_reason}</div>
                    {f.first_confidence !== null && (
                      <div
                        className="mt-0.5 flex items-center gap-1.5 font-mono text-[11px]"
                        data-testid={`before-after-${f.field}`}
                      >
                        <span className="text-zinc-500">fast pass</span>{" "}
                        {show(f.first_value)}
                        <span className="text-zinc-400">
                          ({f.first_confidence.toFixed(2)})
                        </span>
                        <ArrowRight className="size-3 text-zinc-400" />
                        <span className="text-zinc-500">re-read</span>{" "}
                        <b>{show(f.value)}</b>
                        <span className="text-zinc-400">
                          ({f.confidence.toFixed(2)})
                        </span>
                      </div>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        <ul className="divide-y">
          {view.fields.map((f) => (
            <FieldRow
              key={f.field}
              f={f}
              view={view}
              open={picked === f.field}
              labels={labels}
              onPick={() => setPicked(f.field)}
              onChanged={onChanged}
            />
          ))}
        </ul>
      </aside>
    </div>
  );
}

function FieldRow({
  f,
  view,
  open,
  labels,
  onPick,
  onChanged,
}: {
  f: Field;
  view: DocView;
  open: boolean;
  labels: boolean;
  onPick: () => void;
  onChanged: () => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(
    f.effective.value === null ? "" : String(f.effective.value),
  );
  const [note, setNote] = useState("");
  const [override, setOverride] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const st = fieldStatus(f);
  const match = f.has_label
    ? JSON.stringify(f.expected) === JSON.stringify(f.effective.value)
    : null;

  async function send(action: "accept" | "correct") {
    setErr(null);
    try {
      await api(
        `/api/jobs/${view.job.job_id}/docs/${view.document.doc_id}/fields/${f.field}/review`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Clausewright-Review": "1",
          },
          body: JSON.stringify(
            action === "correct"
              ? {
                  action,
                  value: parseValue(draft),
                  note: note || undefined,
                  override: override || undefined,
                }
              : { action, note: note || undefined },
          ),
        },
      );
      setEditing(false);
      setNote("");
      setOverride(false);
      await onChanged();
    } catch (e) {
      setErr(String((e as Error).message ?? e));
    }
  }

  return (
    <li
      className={`bg-white ${open ? "ring-2 ring-inset ring-blue-300" : ""}`}
      data-testid={`field-${f.field}`}
    >
      <button
        type="button"
        onClick={onPick}
        className="flex w-full items-center gap-2 px-4 py-2 text-left hover:bg-zinc-50"
      >
        <div className="min-w-0">
          <div className="text-[11px] text-zinc-500">{f.field}</div>
          <div
            className="truncate text-[14px] font-medium"
            data-testid={`value-${f.field}`}
          >
            {show(f.effective.value)}
          </div>
        </div>
        <div className="ml-auto flex flex-col items-end gap-0.5">
          <span
            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${st.chip}`}
          >
            {st.label}
          </span>
          <span className="text-[10px] text-zinc-400">
            {f.clause_id ? `clause ${f.clause_id}` : "no clause"} · conf{" "}
            {f.confidence.toFixed(2)}
          </span>
          {labels && match !== null && (
            <span
              data-testid={`label-${f.field}`}
              className={`text-[10px] font-semibold ${match ? "text-emerald-700" : "text-red-700"}`}
            >
              {match ? "matches label" : `label: ${show(f.expected)}`}
            </span>
          )}
        </div>
      </button>
      {open && (
        <div className="space-y-2 border-t bg-zinc-50 px-4 py-2.5 text-xs">
          {f.flag_reason && (
            <p className="text-amber-900">
              <Flag className="mr-1 inline size-3" />
              {f.flag_reason}
            </p>
          )}
          {f.reread && (
            <p className="text-zinc-600">
              <RotateCcw className="mr-1 inline size-3" />
              Re-read by {f.reread.specialist} ({f.reread.pass}) on{" "}
              {f.reread.target}: {f.reread.tokens_in}+{f.reread.tokens_out}{" "}
              tokens, {usd(f.reread.cost_usd)}
            </p>
          )}
          {f.effective.decided_by && (
            <p className="text-blue-900">
              Extracted value <b>{show(f.value)}</b> is kept in the ledger; the
              reviewer's value is used.
            </p>
          )}
          {f.reviews.length > 0 && (
            <ol className="space-y-0.5" data-testid={`history-${f.field}`}>
              {f.reviews.map((r) => (
                <li
                  key={r.review_id}
                  className="font-mono text-[11px] text-zinc-600"
                >
                  #{r.review_id} {r.action} {show(JSON.parse(r.previous_json))}{" "}
                  → {show(JSON.parse(r.value_json))} · {r.reviewer} · {r.at}
                  {r.override ? " · override" : ""}
                  {r.note ? ` · ${r.note}` : ""}
                </li>
              ))}
            </ol>
          )}
          {editing ? (
            <div className="space-y-1.5">
              <input
                aria-label={`New value for ${f.field}`}
                data-testid={`input-${f.field}`}
                className="w-full rounded border bg-white px-2 py-1 text-[13px]"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
              />
              <input
                aria-label="Note"
                placeholder="note (optional): why, and where in the contract"
                className="w-full rounded border bg-white px-2 py-1 text-[12px]"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <label className="flex items-center gap-1.5 text-[11px] text-zinc-600">
                <input
                  type="checkbox"
                  data-testid={`override-${f.field}`}
                  checked={override}
                  onChange={(e) => setOverride(e.target.checked)}
                />
                Not stated in the contract: override (note required)
              </label>
              <div className="flex gap-1.5">
                <Button
                  size="sm"
                  onClick={() => send("correct")}
                  data-testid={`save-${f.field}`}
                >
                  Save correction
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setEditing(false)}
                >
                  Cancel
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex gap-1.5">
              <Button
                size="sm"
                variant="outline"
                onClick={() => send("accept")}
                data-testid={`accept-${f.field}`}
              >
                <Check className="size-3.5" /> Accept
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setEditing(true)}
                data-testid={`correct-${f.field}`}
              >
                <Pencil className="size-3.5" /> Correct
              </Button>
            </div>
          )}
          {err && <p className="text-red-700">{err}</p>}
        </div>
      )}
    </li>
  );
}
