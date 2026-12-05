# December evidence pack

All first-run outputs are preserved. Do not overwrite them when rerunning experiments.

- `protocol.json`: six familiar known-item diagnostics and two constrained topic cases, frozen before their searches. Asta and Scholar title lists and 8 PaperTrail run records are adjacent.
- `extension/protocol.json`: eight official LitSearch queries, quality 2 / specificity 1, sampled from rows >=100 with seed 20261205. Gold titles were fetched from official corpus_clean records. Expert Scholar queries were written from the questions before comparator results. Eight runs per system are preserved.
- `extension/metadata-exclusions.json`: query 111 has an empty official gold title. Keep all observations, but exclude this case uniformly from exact-title metric denominators. Seven official tasks remain scorable. The frozen protocol is unchanged.
- `audit-protocol.json`: 20 constructed checks over four papers, frozen before model calls. Source page anchors and extracted-page hashes are retained. Labels are agent-authored, not independently human-adjudicated.
- `audit/`: first abstract/PDF audit outputs. The only experimental input change is source context; model, prompt, criteria and deterministic quote checks stay fixed. Both arms used Gemini 3.6 Flash.
- `ranking-policy-protocol.json` and `ranking-policy-replay.json`: automatic semantic anchoring helped familiar tasks but hurt the extension. Automatic switching was rejected. The app exposes the policy only as an explicit search goal. Replay changes final ordering only, on the existing retained 30-paper pools; it is not a fresh end-to-end run.

Protocol `.sha256` files hash UTF-8 text after normalizing line endings to LF, matching Git's JSON normalization. Verify with `hashlib.sha256(path.read_text(encoding='utf8').encode()).hexdigest()`.

Recompute with `python -m evaluation.december_metrics`, `python -m evaluation.december_metrics --extension`, and `python -m evaluation.ranking_policy_replay`. Metric scripts perform no new network or inference calls. Query-level paired bootstrap intervals use 20,000 resamples, seed 20261205. Audit intervals resample papers as clusters, not individual correlated checks.

Retrieval matching canonicalizes full titles and removes Scholar's visible PDF/HTML/CITATION badges. No fuzzy or LLM title matching is used. Unknown papers are not labelled irrelevant. These metrics are known-target diagnostics, not precision, nDCG, exhaustive recall, or official fixed-corpus LitSearch results.

The first-run PaperTrail default was criteria-first ordering. Six of 16 runs preserved hosted-assessment warnings; retrieval completed but assessment was incomplete in those cases. Some audit and search activity shared the provider account during collection. Final hosting now uses a configurable 15-second inference interval, but the old observations were not rerun to hide quota failures. API keys, private workspace capabilities, raw signed-in snapshots, uploaded PDFs and full paper text are excluded.

Fresh collection requires a running local app and the user's keys. Runners skip existing output files. The audit runner verifies source-page text hashes before using a changed PDF snapshot. Check source terms before redistributing any additional data.
