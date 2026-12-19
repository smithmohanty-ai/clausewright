// Shapes returned by the local API (src/clausewright/api.py).

export type Scalar = string | number | boolean | null;

export type Job = {
  job_id: number;
  mode: string;
  corpus: string;
  started_at: string;
  documents: number;
  cost_usd: number;
  reviews: number;
};

export type Subtask = {
  subtask_id: number;
  step: string;
  specialist: string | null;
  pass: string;
  target: string;
  detail: string | null;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  ms: number;
};

export type TreeDoc = {
  doc_id: string;
  doc_type: string | null;
  status: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  ms: number;
  flagged: number;
  reread: number;
  needs_review: string[];
  reviewed: string[];
  subtasks: Subtask[];
};

export type JobTree = { product: string; job: Job; documents: TreeDoc[]; reviews: number };

export type Review = {
  review_id: number;
  field: string;
  action: "accept" | "correct";
  value_json: string;
  previous_json: string;
  reviewer: string;
  note: string | null;
  override?: number;
  at: string;
};

export type Field = {
  field: string;
  value: Scalar;
  status: "accepted" | "resolved_by_reread" | "needs_review";
  confidence: number;
  clause_id: string | null;
  flag_reason: string | null;
  first_value: Scalar;
  first_confidence: number | null;
  reread: Subtask | null;
  expected: Scalar;
  has_label: boolean;
  reviews: Review[];
  effective: {
    value: Scalar;
    decided_by: { action: string; reviewer: string; at: string } | null;
  };
};

export type Line = { n: number; text: string; section: string | null; clause_id: string | null };

export type DocView = {
  job: Job;
  document: TreeDoc;
  title: string;
  lines: Line[];
  fields: Field[];
  subtasks: Subtask[];
  trap: string | null;
};
