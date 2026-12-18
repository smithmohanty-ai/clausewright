import { ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";
import { usd } from "./review";
import type { JobTree, TreeDoc } from "./types";

const STEP_CHIP: Record<string, string> = {
  gate: "bg-zinc-100 text-zinc-700",
  extract: "bg-blue-100 text-blue-800",
  reread: "bg-amber-100 text-amber-800",
};

function docState(d: TreeDoc) {
  if (d.status === "rejected")
    return { t: "rejected at gate", c: "bg-zinc-200 text-zinc-700" };
  if (d.needs_review.length)
    return {
      t: `waiting on review: ${d.needs_review.join(", ")}`,
      c: "bg-red-100 text-red-700",
    };
  if (d.reviewed.length)
    return {
      t: `reviewed: ${d.reviewed.join(", ")}`,
      c: "bg-blue-100 text-blue-800",
    };
  if (d.reread)
    return { t: "done after re-read", c: "bg-amber-100 text-amber-800" };
  return { t: "done", c: "bg-emerald-100 text-emerald-800" };
}

export function JobTreeView({
  tree,
  onOpen,
}: {
  tree: JobTree;
  onOpen: (doc: string) => void;
}) {
  const [open, setOpen] = useState<Set<string>>(
    new Set(
      tree.documents
        .filter((d) => d.needs_review.length || d.reread > 1)
        .map((d) => d.doc_id),
    ),
  );
  const toggle = (id: string) =>
    setOpen((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  const total = tree.documents.reduce((a, d) => a + d.cost_usd, 0);
  const tokens = tree.documents.reduce(
    (a, d) => a + d.tokens_in + d.tokens_out,
    0,
  );
  const subtasks = tree.documents.reduce((a, d) => a + d.subtasks.length, 0);
  const waiting = tree.documents.filter((d) => d.needs_review.length).length;

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-5" data-testid="job-tree">
      <div className="mb-4 grid grid-cols-5 gap-3">
        {[
          ["Job", `#${tree.job.job_id} · ${tree.job.mode}`],
          ["Documents", String(tree.documents.length)],
          ["Subtasks", String(subtasks)],
          [
            "Tokens · est. cost",
            `${tokens.toLocaleString("en-US")} · ${usd(total, 4)}`,
          ],
          ["Waiting on review", String(waiting)],
        ].map(([k, v]) => (
          <div key={k} className="rounded-lg border bg-white px-3 py-2">
            <div className="text-[11px] text-zinc-500">{k}</div>
            <div
              className="text-[15px] font-semibold"
              data-testid={`stat-${k}`}
            >
              {v}
            </div>
          </div>
        ))}
      </div>
      <div className="rounded-lg border bg-white">
        <div className="grid grid-cols-[1fr_110px_90px_90px_80px] border-b px-4 py-2 text-[11px] font-semibold tracking-wide text-zinc-500 uppercase">
          <span>Job › document › subtask</span>
          <span className="text-right">tokens</span>
          <span className="text-right">est. $</span>
          <span className="text-right">ms</span>
          <span />
        </div>
        <div className="px-4 py-1.5 text-[13px] font-semibold">
          Job #{tree.job.job_id} · {tree.job.mode} · started{" "}
          {tree.job.started_at} · corpus {tree.job.corpus}
        </div>
        {tree.documents.map((d) => {
          const s = docState(d);
          const isOpen = open.has(d.doc_id);
          return (
            <div
              key={d.doc_id}
              className="border-t"
              data-testid={`tree-${d.doc_id}`}
            >
              <div className="grid grid-cols-[1fr_110px_90px_90px_80px] items-center px-4 py-1.5 text-[13px] hover:bg-zinc-50">
                <button
                  type="button"
                  onClick={() => toggle(d.doc_id)}
                  className="flex items-center gap-1.5 pl-4 text-left"
                >
                  {isOpen ? (
                    <ChevronDown className="size-3.5" />
                  ) : (
                    <ChevronRight className="size-3.5" />
                  )}
                  <b>{d.doc_id}</b>
                  <span
                    className={`rounded px-1.5 text-[10px] font-semibold ${s.c}`}
                  >
                    {s.t}
                  </span>
                  <span className="text-[11px] text-zinc-400">
                    {d.subtasks.length} subtasks
                  </span>
                </button>
                <span className="text-right tabular-nums">
                  {d.tokens_in + d.tokens_out}
                </span>
                <span className="text-right tabular-nums">
                  {usd(d.cost_usd)}
                </span>
                <span className="text-right tabular-nums">
                  {d.ms.toFixed(2)}
                </span>
                <button
                  type="button"
                  className="text-right text-[11px] text-blue-700 hover:underline"
                  onClick={() => onOpen(d.doc_id)}
                >
                  open
                </button>
              </div>
              {isOpen &&
                d.subtasks.map((t) => (
                  <div
                    key={t.subtask_id}
                    className="grid grid-cols-[1fr_110px_90px_90px_80px] items-center px-4 py-1 text-[12px] text-zinc-600"
                  >
                    <span className="flex min-w-0 items-center gap-1.5 pl-12">
                      <span
                        className={`rounded px-1.5 text-[10px] font-semibold ${STEP_CHIP[t.step] ?? STEP_CHIP.gate}`}
                      >
                        {t.step}
                      </span>
                      {t.specialist && (
                        <span className="text-zinc-800">{t.specialist}</span>
                      )}
                      <span className="text-zinc-400">[{t.pass}]</span>
                      <span className="truncate">
                        {t.target}
                        {t.detail ? `: ${t.detail}` : ""}
                      </span>
                    </span>
                    <span className="text-right tabular-nums">
                      {t.tokens_in}+{t.tokens_out}
                    </span>
                    <span className="text-right tabular-nums">
                      {usd(t.cost_usd)}
                    </span>
                    <span className="text-right tabular-nums">
                      {t.ms.toFixed(2)}
                    </span>
                    <span />
                  </div>
                ))}
            </div>
          );
        })}
      </div>
    </div>
  );
}
