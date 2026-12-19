# Clausewright: flows and architecture

![Storyboard: gate, segment, route, re-read, review](../img/storyboard.png)

The storyboard is the short version. The diagrams below render on GitHub as Mermaid.

## 1. User journey

```mermaid
journey
  title From a supply agreement to terms finance can use
  section Intake
    generate writes 25 synthetic agreements with labels: 4: Contracts analyst
    A document that is not a supply agreement is rejected: 5: Clausewright
  section Extract
    Specialists read only the sections they own: 5: Clausewright
    Eight unsure fields get one targeted re-read each: 4: Clausewright
    A payment term changed by an amendment is recovered: 5: Clausewright
  section Review
    One field is held for review, a greater-of liability cap: 3: Contracts analyst
    Inspect that cap and its source clause: 4: Contracts analyst
  section Hand off
    Finance gets 79 values ready to use and 1 held: 5: Finance lead
    clausewright show doc-id traces any field to its clause: 5: Auditor
```

## 2. Extraction flow

```mermaid
flowchart TD
  A(["Agreement text"]) --> S["Segment into sections,<br/>numbered clauses,<br/>amendments"]
  S --> G{"Gate: title is<br/>SUPPLY AGREEMENT?"}
  G -- no --> X(["rejected"])
  G -- yes --> R["Route by manifest:<br/>each field to its section"]
  R --> P1["parties-and-term<br/>supplier, effective date,<br/>initial term, governing law"]
  R --> P2["commercial-terms<br/>auto renewal, notice days,<br/>payment days, liability cap"]
  P1 --> FR["Fast reader on the<br/>section text"]
  P2 --> FR
  FR --> F{"Flag? confidence below<br/>threshold 0.8, or the<br/>clause is amended"}
  F -- no --> OK(["accepted"])
  F -- yes --> LIM{"Re-reads allowed?"}
  LIM -- no --> HR(["needs_review"])
  LIM -- yes --> RR["One careful re-read: the clause<br/>with amendments applied, plus<br/>sections it points at"]
  RR --> F2{"Confident, and every<br/>amendment applied?"}
  F2 -- yes --> RB(["resolved_by_reread"])
  F2 -- no --> HR
```

Formula caps ("greater of", "lesser of") stay below the threshold on purpose, so they always end in `needs_review`. The CLI then writes the gate, extract and re-read steps, the field rows and the document row to the job ledger.

## 3. One field's life

```mermaid
stateDiagram-v2
  state "accepted" as accepted
  state "resolved_by_reread" as resolved
  state "needs_review" as review
  [*] --> fast_read: routed to its section
  fast_read --> accepted: not flagged
  fast_read --> flagged: low confidence or amended clause
  flagged --> review: re-reads disabled
  flagged --> careful_reread: one re-read
  careful_reread --> resolved: confident and amendments applied
  careful_reread --> review: still unsure or an amendment did not apply
  accepted --> [*]
  resolved --> [*]
  review --> [*]
```

The three end states are what the ledger records. Review itself happens outside Clausewright in phase 1.

## 4. System architecture

```mermaid
flowchart TB
  subgraph CLI["CLI: clausewright"]
    c_gen[generate]
    c_run[run]
    c_cmp[compare]
    c_show[show]
    c_fields[fields]
    runner["shared runner:<br/>start job, run each doc,<br/>write ledger, score"]
  end

  subgraph Core["Core: src/clausewright"]
    generate["generate.py<br/>seeded agreements + labels,<br/>FIELDS"]
    segment["segment.py<br/>sections, clauses,<br/>amendments"]
    pipeline["pipeline.py<br/>Supervisor, routing, flags,<br/>re-reads, single-pass baseline,<br/>Meter"]
    manifests[/"manifests/*.json<br/>field to section map,<br/>threshold, max re-reads"/]
    readers["readers.py<br/>fast and careful readers,<br/>dates"]
    words["words.py<br/>number words"]
    evaluate["evaluate.py<br/>score against labels"]
  end

  subgraph Storage["Local storage"]
    corpus[/"corpus/<br/>agreements + labels"/]
    rates[/"config/rates.json"/]
    ledger[("ledger.py SQLite<br/>jobs, documents,<br/>subtasks, fields")]
  end

  c_gen --> generate --> corpus
  c_fields --> generate
  c_run --> runner
  c_cmp -- "baseline, no re-read,<br/>full supervisor" --> runner
  corpus --> runner
  rates --> runner
  runner --> pipeline
  pipeline --> segment
  manifests --> pipeline
  pipeline --> readers
  readers --> words
  runner --> ledger
  runner --> evaluate
  c_show --> ledger
```

The Meter estimates input tokens as 150 instruction tokens plus characters / 4, and output as 25 tokens per field, priced at the rates in `config/rates.json`.

## 5. One agreement, step by step

```mermaid
sequenceDiagram
  autonumber
  participant CLI as CLI runner
  participant Sup as Supervisor
  participant Seg as Segmenter
  participant FR as Fast reader
  participant CR as Careful reader
  participant L as Job ledger

  CLI->>L: start job
  CLI->>Sup: run(doc id, text)
  Sup->>Seg: text
  Seg-->>Sup: sections, clauses, amendments
  Sup->>Sup: gate on the title
  loop each manifest, each field
    Sup->>FR: section text
    FR-->>Sup: value, confidence, evidence
    Sup->>Sup: find clause id, flag if unsure or amended
  end
  loop each flagged field
    Sup->>CR: clause with amendments, lookup for pointers
    CR-->>Sup: value, confidence
    Sup->>Sup: resolved_by_reread or needs_review
  end
  Sup-->>CLI: DocResult
  CLI->>L: subtasks, then fields, then the document row
  CLI->>CLI: score against the label
```

## 6. Why routing beats one big read

```mermaid
flowchart LR
  subgraph Base["Single pass over the whole document"]
    b1["Whole document"] --> b2["Fast reader"] --> b3["65/80 correct, 81.2%<br/>15 escaped"]
  end
  subgraph NoRR["Supervisor, flags go straight to review"]
    n1["Section pointers"] --> n2["Fast reader"] --> n3["72/80 correct, 90.0%<br/>8 review, 0 escaped"]
  end
  subgraph Sup["Supervisor with one targeted re-read"]
    s1["Section pointers"] --> s2["Fast reader"]
    s2 --> s3["72 fields accepted"]
    s2 --> s4["8 flagged, re-read"]
    s4 --> s5["7 resolved"]
    s4 --> s6["1 held for review"]
    s3 --> s7["79/80 correct, 98.8%<br/>1 review, 0 escaped"]
    s5 --> s7
    s6 --> s7
  end
```

Seed 7, ten agreements, 80 fields (phase 1; the 25-agreement results are in the README). Accuracy counts fields held for review as not correct. The same fast reader runs in all three, so the gap comes from routing, flags and re-reads.
