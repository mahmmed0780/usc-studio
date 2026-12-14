# USC Studio 3.0.0 · beta

Repository | usc-studio
--- | ---
Maintainer | @mahmmed0780
Description | Browse agent skills, inspect compatibility, compare recorded outcomes and export reviewed project bundles.
Suggested topics | agent-skills, python, codex, claude-code, github-copilot, arabic
Site entry | docs/index.html
Video | docs/walkthrough.mp4

## Release notes

USC Studio 3.0 brings an offline Arabic and English catalog to the USC command line. Search by task, inspect restrictions and export a shortlist as JSON. For reviewed candidates, create a project archive for Codex, Claude Code or GitHub Copilot and check its content digest. The sample contains metadata about 20 skill folders from five projects. No third-party skill content is installed by opening the demo.

## Evidence and limitations

The Linux test run passed 64 automated checks. The catalog sample had 15 review candidates and five blocked entries. Those counts describe structural checks only. The local site was exercised in Chromium at two viewport sizes. No independent beta feedback, Windows or macOS execution, or end-to-end host execution is claimed.

## Testing

Run `python check.py` from the repository root. See [sample sources](SOURCES.md) for the fixed input revisions. Use synthetic records and redact private paths before reporting feedback.
