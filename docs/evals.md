# Evals

Run `uv run pytest -q` (offline, under a second) or `uv run clausewright compare`.

| Case | Agreement | Check | Test |
| --- | --- | --- | --- |
| Clean agreement, digits in parentheses | doc-01 | all eight fields correct, no flags | `test_supervisor_has_no_escaped_errors` |
| Term in years | doc-02 | 3 years read as 36 months | `test_term_in_years_is_months` |
| Payment days in words only | doc-03 | flagged, resolved by re-read | `test_careful_reads_number_words` |
| No automatic renewal | doc-04 | renewal false, notice empty, not flagged | `test_no_renewal_means_no_notice` |
| Cap points at Annual Fees | doc-05 | re-read follows the pointer to Pricing only | `test_cap_cross_reference_follows_lookup`, `test_show_prints_trail` |
| Amendment changes 4.2 | doc-06 | flagged for the amendment, amended value wins | `test_amendment_triggers_reread` |
| Notice days in words only | doc-07 | flagged, resolved by re-read | suite total |
| Amendment changes 2.2 | doc-08 | renewal and notice re-read on the amended clause | suite total |
| Formula cap | doc-09 | sent to review, never accepted | `test_formula_cap_goes_to_review`, `test_formula_cap_never_auto_accepted` |
| Longhand effective date | doc-10 | flagged, resolved by re-read | `test_careful_longhand_date` |
| Not a supply agreement | inline NDA | rejected at the gate, no fields | `test_gate_rejects_other_documents` |
| Re-read budget | all | at most one re-read per field | `test_one_reread_at_most_per_field` |
| Re-read ablation | all | with re-reads off, all 8 flags go to review, 0 escaped | `test_no_reread_sends_flags_to_review` |
| Baseline | all | single pass lets wrong payment terms through | `test_baseline_lets_errors_through` |
| Reproducible corpus | all | same seed gives the same bytes as the committed corpus | `test_committed_corpus_matches_generator` |

## Phase 2: review screen

Browser tests run the real pipeline into a fresh ledger and drive the built page (`pnpm -C ui test:e2e`); API tests are in `tests/test_api.py`.

| Case | Check | Test |
| --- | --- | --- |
| W2-1 API | jobs, job tree, document view; localhost only, other origins and hosts refused, review needs its header | `test_http_round_trip`, `test_another_origin_is_refused`, `test_post_needs_the_review_header` |
| W2-2 Field to clause | click a field, its clause highlights | `review.spec.ts` "W2-2", `test_every_field_points_at_a_clause_line_in_the_text` |
| W2-3 / DOC-07 Flags panel | re-read visible with fast-pass and re-read values | `review.spec.ts` "W2-3 / DOC-07", `test_doc_07_reread_shows_before_and_after` |
| W2-4 Corrections | correction appended as a review, extraction kept, reviews append-only | `review.spec.ts` "W2-4", `test_correction_is_appended_and_the_extraction_is_kept`, `test_reviews_cannot_be_edited_or_deleted` |
| W2-5 Job tree | every document, subtask, status and cost | `review.spec.ts` "W2-5", `test_job_tree_lists_every_document_with_cost_and_subtasks` |
