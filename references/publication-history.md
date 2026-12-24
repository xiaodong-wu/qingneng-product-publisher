# Check publication history before selection

Use the publishing workspace's existing `campaign-runs` root, including every prior run. Create
it if this is genuinely the first run. Keep history checks under a timestamped `history-checks/`
directory outside the skill/repository. Do not store account history in the public repository.

## Read and reconcile

1. Load `google-drive:google-sheets`. Read the Sheet identified in [reporting.md](reporting.md):
   metadata, headers and **all populated A:E rows**, using bounded chunks. Save actual tool
   returns. A failed read is not an empty publication history.
2. `publication_history.py` scans local live manifests. A verified published Facebook post
   counts even when Sheet reporting is pending/failed. Any submission marker without a verified
   post reserves that product until reconciled; never assume it failed. Dry runs and unsubmitted
   drafts do not count as publications. Product IDs/official URLs determine identity, not titles.
3. Map every Qingneng Sheet permalink to a local post or inspect its Facebook author and body.
   For an unmatched product post, save the verified official product URL(s), full copy, and
   tool/screenshot evidence. Several products in one post all count as published. Resolve a
   verified company/event post without products as `non_product`; never guess this classification
   because a link cannot be opened. If identification remains uncertain, stop before selection.
   If manual/unreported target-page posts are encountered, reconcile them too (using saved
   platform evidence and `resolved_posts`); do not assume the Sheet is a complete platform export.
4. Build a history snapshot. The script checks coverage, target IDs, source evidence hashes and
   post mappings. It normalizes story/permalink/posts URLs with the same Facebook story ID;
   different opaque IDs require actual platform evidence, not an assumed alias.
5. Scrape the **whole** current catalog. Apply the cycle rules below before shuffling or
   checking a requested product URL. Keep skipped IDs, reasons and attempts in the ledger.

## Publication cycles

- Count distinct active product IDs with verified Facebook posts. Legacy records form cycle 1.
  Multiple posts about one product count once per cycle. One verified post covering multiple
  products counts for each mapped ID. Include newly listed products and ignore inactive ones.
- Once every active ID has a verified publication in this cycle and no active submission is
  unresolved, the next selection automatically opens the next numbered cycle. Shuffle the full
  active pool again. Each invocation still prepares and publishes at most one product.
- Unresolved submissions remain reserved across runs. If only reserved products remain, stop
  and reconcile. Drafts, dry runs, failed checks and rejected candidates never fill a slot.
  Exhausting the ten attempts or the remaining retry pool stops that job without a rollover.
- The first submission in a new cycle freezes the prior Facebook story IDs with the history.
  Subsequent runs ignore those IDs for cycle coverage, including Sheet aliases. Preserve all
  history for recent-copy comparisons and permanent link deduplication. Never reset files,
  reuse an old post as proof, or bypass the cycle by targeting a URL.
- Recheck the saved full catalog and pinned cycle before reselection or first submission.
  A stale candidate cannot cross a cycle boundary. Use a fresh job on the next invocation.

## Sheet history evidence

Create `sheet-history.json` from actual observations, alongside the raw readback files:

```json
{
  "spreadsheet_id": "18iLpJ7bpDbJzxYtg0vsSOQxOR2e0KBuMI9C7LK0MhAw",
  "sheet_title": "工作表1",
  "headers": ["域名", "发布时间", "发布的站内链接", "Facebook链接", "LinkedIn链接"],
  "checked_at": "<actual ISO timestamp with offset>",
  "complete": true,
  "last_row": 1,
  "checked_ranges": ["工作表1!A1:E1"],
  "raw_readback_file": "sheet-readback.json",
  "rows": [],
  "resolved_posts": []
}
```

The empty rows/last_row=1 example is valid **only for a genuinely empty Sheet**. For a populated
Sheet, `rows` contains every row 2 through the observed `last_row`, each as
`{"row_number": N, "values": [A, B, C, D, E]}`; pad cells omitted by the connector with empty
strings, retaining blank rows. Do not drop other domains or rows between read chunks. Store
the actual complete raw responses in `raw_readback_file` (relative path).

Each unmatched post resolution has `post_url`, `author_verified: true`, `product_urls` (all
verified canonical product URLs), `copy` (full actual body), and `evidence_file` (relative
readback/screenshot path). For verified non-product content use `product_urls: []` and
`non_product: true`. The same structure can include encountered unreported Facebook posts.
New social copy omits website links. Use local manifests to map these posts to product IDs.
For an unmatched post, identify the actual model from its copy/image and verify its canonical
URL through the official catalog/detail page; save both platform and official-source evidence.
Never fabricate a product URL from a model name. Keep raw observations and derived mappings
separate; the JSON validator cannot establish semantic truth or authenticate a screenshot.

```bash
python3 scripts/publication_history.py --runs-root WORKSPACE/campaign-runs \
  --sheet-evidence CHECK/sheet-history.json --output CHECK/history.json
python3 scripts/scrape_product.py --mode live --output-root WORKSPACE/campaign-runs \
  --history CHECK/history.json
```

History must be no older than two hours when selecting. Immediately before the first submit,
refresh the Sheet read/mappings and rebuild if needed; `update_manifest.py --history ...`
requires evidence within 30 minutes and rescans local runs under a short filesystem lock before
recording the submission reservation. This blocks a competing submission for the same
product in the same cycle. If refresh fails, keep prepared assets and stop before submit.
The script does not itself read Facebook or Google. All live checks still require the
authenticated tools.

The candidate's `publication-history.json` preserves the selection/editorial snapshot; the
fresh submission snapshot is stored separately in `evidence/submission-history.json` and frozen.
Old completed batches remain valid. An old unsubmitted batch must obtain fresh history before
its first submit. Explicit resumes after a submission still require platform reconciliation
and preserve the frozen content; reporting-only repair never runs selection or publishes again.
