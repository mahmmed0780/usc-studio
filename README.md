# USC Studio 3.0

**Beta** · [Arabic walkthrough](docs/walkthrough.mp4) · [Test plan](BETA.md) · [Release notes](RELEASE.md) · [Sample sources](SOURCES.md)

![USC Studio in Arabic](docs/studio.png)

Download the project and open docs/index.html locally to try the browser demo. No server is required.

[الدليل العربي](README.ar.md)

Review agent skill folders, compare recorded results and create project archives for Codex, Claude Code or GitHub Copilot. The CLI prepares drafts and the browser page manages a local catalog. This source distribution includes two synthetic examples. No external skills or user data are bundled.

## Install

Use Python 3.9 or later. From the extracted project folder run the following commands. The package manager may need network access for PyYAML, packaging and the build tools. For PDF checks install the optional pdf extra. Token counts also need the tokens extra and a trusted local vocabulary cache.

~~~sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
usc --version
usc doctor
~~~

On Windows PowerShell use the following commands instead. Activate the environment again when opening another terminal or invoke its usc executable directly.

~~~powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\usc.exe --version
~~~

## First run

Use fresh output names on every run. On Windows replace usc with .\.venv\Scripts\usc.exe if the environment is inactive.

~~~sh
usc catalog local-list sample=examples
usc studio local-list/catalog.json local-studio.html
usc search local-list/catalog.json office
usc auto examples/intake local-draft
usc verify local-draft/candidate
~~~

Open local-studio.html in a browser. Switch languages, filter, expand a row and star favorites. Export selected records as JSON before closing. Catalogs can contain private descriptions and paths. Never publish a catalog without reviewing it.

Review the candidate and all its dependencies. Replace REVIEWED_SHA256 with the exact digest from verify. Use a separate new folder for each export.

~~~sh
usc export local-draft/candidate local-package --target codex --approve REVIEWED_SHA256
~~~

Supported targets are codex, claude and copilot. Export validates the archived file bytes. You still need to review host-specific behavior and permissions. No automatic installation or publication occurs. Exit 2 signals blocked checks and exit 1 signals an operational error. Review the JSON even after a successful command.

## Additional workflows

Use python usc_studio/scripts/usc.py wherever the following guides use the USC script path.

- [Discovery and composition](usc_studio/references/catalog.md)
- [Matched comparisons](usc_studio/references/benchmark.md)
- [Repairs and fixed artifact checks](usc_studio/references/refinement.md)
- [Project layouts](usc_studio/references/portable.md)

## Development

Run python check.py from this folder. The suite uses temporary fixture directories. Do not execute untrusted code. The output checker is not a security sandbox. The benchmark scores supplied records and does not verify billing.

## License

[MIT](LICENSE) · Copyright 2026 mahmmed0780. External skills remain subject to their own licenses.
