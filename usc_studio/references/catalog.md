# Discovery and change review

For a broad search use the available GitHub connector to locate relevant public SKILL.md folders. Prefer established upstream sources, stable revisions and suitable licenses. Inspect each repository tree, including shared documentation and license files. When direct downloads are unavailable, use the GitHub connector to materialize local snapshots, checking file hashes against the tree. Avoid importing unrelated private files. Respect source limits and never execute incoming scripts. Use the same source aliases across revisions.

~~~sh
python3 "$USC" catalog first "design=$DESIGN_DIR" "tools=$TOOLS_DIR"
python3 "$USC" search first/catalog.json "تصميم" --ready
python3 "$USC" catalog second "design=$NEW_DESIGN_DIR" "tools=$TOOLS_DIR" --previous first/catalog.json
~~~

Each alias accepts a local snapshot or public GitHub URL. Prefer pinned URLs. Use new output folders outside the sources and skill directories. The Arabic USC-Manager.html is a read-only snapshot. Keep private catalog data local. The catalog holds descriptions, relative paths, control names and hashes. Inspect the HTML before sharing it. Search includes English keywords and a limited Arabic vocabulary. The ready filter selects candidates for review. Search relevance and compatibility cannot establish which skill performs best. Use the benchmark workflow for that.

When asked to check for updates, resolve the upstream revision again and compare snapshots. Report added, modified and missing definitions, changed files, control changes and changes to conversion results. A missing definition may be a rename or a different source scope. Never remove it on that evidence alone. Review source changes and compare local customizations before using the separate approved update workflow. No background polling is installed.

Conflicts flag duplicate skill names and differing exact dependency pins for Python and Node. Investigate whether environments are shared. Version ranges, indirect dependency conflicts and contradictory natural language require independent review.

## Compose reviewed drafts

~~~sh
python3 "$USC" fuse combined "$A" "$B" --name design-review --description "Review a design, then refine its text."
python3 "$USC" verify combined/candidate
~~~

Use two to ten local candidates reviewed for licensing, restrictions and safety. Order them by intended execution. Keep the original sources. The draft contains a routing guide with separate folders for the original instructions and resources, preserving relative paths within each stage. The report records the order and original digests. Reject conflicting permissions, instructions or incompatible runtime requirements. Review all relative file references, manual tool assumptions and hard-coded names. Check that each stage can consume the previous result on a real task. Packaging checks cannot prove semantic compatibility. Install only when requested. Run python3 scripts/test_catalog.py for diagnostics.
