import { FileText, ListTree, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { DocumentList, ReviewPane } from "./review";
import { JobTreeView } from "./tree";
import type { DocView, Job, JobTree } from "./types";

const params = new URLSearchParams(window.location.search);


export default function App() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [jobId, setJobId] = useState<number | null>(null);
  const [tree, setTree] = useState<JobTree | null>(null);
  const [docId, setDocId] = useState<string | null>(params.get("doc"));
  const [view, setView] = useState<DocView | null>(null);
  const [tab, setTab] = useState<"review" | "tree">(
    params.get("tab") === "tree" ? "tree" : "review",
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Job[]>("/api/jobs")
      .then((list) => {
        setJobs(list);
        const want =
          Number(params.get("job")) ||
          list.find((j) => j.mode === "supervisor")?.job_id ||
          list[0]?.job_id;
        setJobId(want ?? null);
      })
      .catch((e) => setError(String(e)));
  }, []);

  const loadTree = useCallback(async () => {
    if (jobId === null) return;
    const t = await api<JobTree>(`/api/jobs/${jobId}`);
    setTree(t);
    setDocId((d) =>
      d && t.documents.some((x) => x.doc_id === d)
        ? d
        : (t.documents.find((x) => x.needs_review.length)?.doc_id ??
          t.documents[0]?.doc_id ??
          null),
    );
  }, [jobId]);

  const loadDoc = useCallback(async () => {
    if (jobId === null || !docId) return;
    setView(await api<DocView>(`/api/jobs/${jobId}/docs/${docId}`));
  }, [jobId, docId]);

  useEffect(() => {
    loadTree().catch((e) => setError(String(e)));
  }, [loadTree]);
  useEffect(() => {
    loadDoc().catch((e) => setError(String(e)));
  }, [loadDoc]);

  const refresh = async () => {
    await loadTree();
    await loadDoc();
  };

  if (error)
    return (
      <div className="flex h-screen items-center justify-center p-8 text-sm text-zinc-600">
        Could not reach the local API ({error}). Start it with{" "}
        <code className="mx-1">uv run clausewright serve</code>.
      </div>
    );

  return (
    <div className="flex h-screen flex-col bg-zinc-50 text-zinc-900">
      <header className="flex items-center gap-3 border-b bg-white px-5 py-2.5">
        <FileText className="size-5 text-blue-900" />
        <div>
          <h1 className="text-[15px] leading-tight font-semibold">
            Clausewright · review
          </h1>
          <p className="text-xs text-zinc-500">
            Key terms from supply agreements, each tied to its clause.
          </p>
        </div>
        <nav className="ml-6 flex gap-1">
          <TabButton
            on={tab === "review"}
            onClick={() => setTab("review")}
            icon={<FileText className="size-3.5" />}
          >
            Review
          </TabButton>
          <TabButton
            on={tab === "tree"}
            onClick={() => setTab("tree")}
            icon={<ListTree className="size-3.5" />}
          >
            Job tree
          </TabButton>
        </nav>
        <div className="ml-auto flex items-center gap-2 text-xs">
          <label className="text-zinc-500" htmlFor="job">
            Job
          </label>
          <select
            id="job"
            data-testid="job-select"
            className="rounded-md border bg-white px-2 py-1 text-xs"
            value={jobId ?? ""}
            onChange={(e) => setJobId(Number(e.target.value))}
          >
            {jobs.map((j) => (
              <option key={j.job_id} value={j.job_id}>
                #{j.job_id} · {j.mode} · {j.documents} docs
              </option>
            ))}
          </select>
          <Button size="sm" variant="outline" onClick={refresh}>
            <RefreshCw className="size-3.5" /> Reload
          </Button>
        </div>
      </header>
      {!tree ? (
        <div className="p-8 text-sm text-zinc-500">
          {jobs.length === 0
            ? "No jobs yet: run `clausewright run`."
            : "Loading…"}
        </div>
      ) : tab === "tree" ? (
        <JobTreeView
          tree={tree}
          onOpen={(d) => {
            setDocId(d);
            setTab("review");
          }}
        />
      ) : (
        <div className="flex min-h-0 flex-1">
          <DocumentList tree={tree} selected={docId} onSelect={setDocId} />
          {view && view.document.doc_id === docId ? (
            <ReviewPane
              key={`${jobId}-${docId}`}
              view={view}
              onChanged={refresh}
            />
          ) : (
            <div className="p-8 text-sm text-zinc-500">Loading document…</div>
          )}
        </div>
      )}
    </div>
  );
}

function TabButton({
  on,
  onClick,
  icon,
  children,
}: {
  on: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium ${on ? "bg-blue-50 text-blue-900" : "text-zinc-600 hover:bg-zinc-100"}`}
    >
      {icon}
      {children}
    </button>
  );
}
