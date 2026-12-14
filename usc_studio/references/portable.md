# USC Studio and portable archives

Create a catalog first. Use the same reviewed inputs as for the catalog workflow. Keep the HTML and JSON private when they contain nonpublic descriptions, paths or other metadata. The page embeds a copy of the supplied catalog.

~~~sh
python3 "$USC" studio first/catalog.json USC-Studio.html
python3 "$USC" verify "$CANDIDATE"
python3 "$USC" export "$CANDIDATE" "$OUT" --target codex --approve "$REVIEWED_SHA256"
~~~

Open the standalone HTML in a browser. Filter, inspect controls, shortlist with stars and export a selection as JSON. Opening a catalog replaces the in-memory list. A selection contains catalog metadata only. Do not use a shortlist as the previous full catalog when checking for removed skills.

| Target | Project folder inside archive |
| --- | --- |
| codex | .agents/skills/NAME |
| claude | .claude/skills/NAME |
| copilot | .github/skills/NAME |

Review the original license, permissions, scripts, tool requirements and destination before packaging. Recheck the source hash. Export writes a new tar.gz and export.json, then leaves the original project untouched. File bytes are preserved with regular file mode 0644. Review executable needs, provider-specific features and invocation semantics on the target host. Never promise identical behavior or install without authorization. A local archive cannot activate an account skill. Run scripts/test_portable.py to check packaging.
