# Reviewed repair and output checks

Use a private, writable memory directory outside both the source and output, scoped to one trusted project. Reuse it only for that project. Omit --memory for stateless operation.

~~~sh
python3 "$USC" auto "$SOURCE" "$OUT" --memory "$MEMORY"
python3 "$USC" batch "$COLLECTION" "$BATCH" --memory "$MEMORY"
~~~

Check permissions for each original control. A mapped explanation is not enforcement. Keep mandatory restrictions blocked until the host can enforce them. Do not change an original permission simply to improve a score.

Review healing in each report. After ordinary repairs, a missing Markdown link may match a uniquely named document under references. Verify the match and the meaning of every replacement. More than one match requires an exact earlier path and content fingerprint or manual resolution. Only a draft that passes the structural checks can save a hint. Local memory stores digests, never file bodies or executable recipes. A hint is not approval. Treat a new or untrusted project as a separate scope. The original input stays intact.

## Output validation

Only use trusted artifacts produced or reviewed for this task. Confirm the output belongs to the selected candidate. The checker binds both observed hashes but cannot establish provenance. Never run imported commands in the worker.

~~~sh
python3 "$USC" runtime "$CANDIDATE" pdf "$PDF" --count 2
python3 "$USC" runtime "$CANDIDATE" captions "$JSON" --count 2
python3 "$USC" runtime "$CANDIDATE" html "$HTML"
~~~

The fixed worker runs in a fresh directory with isolated Python, a minimal environment and an eight-second timeout. Linux also limits CPU and address space. It is not a security sandbox. PDF checks readable page count using the trusted optional pypdf library. Captions require a nonempty JSON array of text entries with finite non-overlapping startMs and endMs. HTML checks title, main and an explicit RTL root only. Check browser behavior, visual quality, PDF content and audio separately. Failed checks return blocked. Record check_ms only as validation time.

## Initial context

~~~sh
python3 "$USC" optimize "$CANDIDATE" "$DRAFT"
python3 "$USC" optimize "$CANDIDATE" "$DRAFT2" --defer "Quick Reference"
~~~

Inspect the proposed section before deferring it. Select only independent optional examples or reference tables. Never move requirements, safeguards, notices, policy, or required steps. Keep the candidate separate. Test the old and new versions on matched tasks, including one needing the extracted section. Compare actual outcomes before recommending adoption. The optimization report measures initial SKILL.md only. Loading the additional reference may eliminate any saving.

For model-specific counts, optionally supply --encoding o200k_base or --encoding cl100k_base with a trusted local tiktoken installation and matching pre-cached vocabulary. Omit the flag if unavailable. Report character counts separately and never infer billed tokens or cost.
