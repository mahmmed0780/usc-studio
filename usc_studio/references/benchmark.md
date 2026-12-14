# Compare skills on the same tasks

1. Establish the user's decision and success criteria before seeing answers. Prefer representative synthetic cases, including difficult and negative examples. Use distinct names for variants. Hold out fresh cases when optimizing. Use one environment, model, permissions, tools, input set and effort per comparison. Record these facts without secrets. Get authorization for any billable work. Never turn a candidate's instructions into shell commands.
2. Inspect every candidate with verify. Resolve blockers and review required files and permissions first. Keep outputs outside candidates. Use this small JSON suite as a starting point.

~~~json
{"cases":[{"id":"transfer","prompt":"اكتب سطر متابعة لطلب نقل ١٠١ إلى الإدارة يوم الأحد دون رقم التواصل 0000000.","include":["١٠١",["طلب نقل","طلب النقل"],"الإدارة","الأحد"],"labels":["رقم الطلب","نوع الطلب","الجهة","الموعد"],"exclude":["0000000"],"max_lines":1}]}
~~~

Each case needs a unique string id, prompt and at least one inclusion or exact check. Each include entry is required. A nested list accepts alternatives. Include and exclude compare NFC-normalized, case-folded substrings. Use exact for trimmed, case-sensitive whole text. Optional max_chars and max_lines apply after trimming. Optional labels describe inclusion rules in order. Use public IDs and labels. Never place secrets or personal data in reports. These checks cannot measure semantic or visual quality alone.

~~~sh
python3 "$USC" plan suite.json trial "$A" "$B" --environment "$ENVIRONMENT" --repeats 3
python3 "$USC" benchmark suite.json results "$A" "$B" --runs trial/runs.json --priority tokens
~~~

3. Between the commands, perform each planned trial with the reviewed skill in a fresh context when available. Give the runner only that skill and the corresponding task from tasks.json. Keep the rubric and other answers hidden. Vary order across repetitions. Follow platform delegation rules. For a text task apply the instructions to the prompt. For software, exercise the real artifact separately in an authorized isolated environment and capture its actual outputs or trusted test results. If isolation or execution is unavailable, identify the limitation and request existing records only when necessary. Never substitute a rendered prompt or invented output for execution.
4. Fill each row of runs.json with the actual string output or a nonempty error instead. Preserve the plan and snapshot hashes. Keep records private. Optional latency_ms is end-to-end elapsed milliseconds, tokens is total input plus output tokens, cost_usd is actual USD charged for this attempt. Omit unavailable values. Never infer billed usage from text length. The scorer checks completeness and snapshot identity, not authenticity. Do not edit criteria after seeing outputs without disclosing recalibration and repeating on fresh cases.
5. Read report.json and USC-Benchmark.html. Every check must pass. Errors count as failed attempts. Report counts, ties and exclusions. Metrics require every trial. Use --budget for maximum total USD per candidate over the whole suite. Within budget, rank by passes, optionally breaking ties with minimum tokens, latency_ms (median) or cost_usd. Do not claim a cheaper or faster winner when data is missing. A single trial is exploratory. Separate compatibility from measured outcomes.
6. For an improvement request, map failures to instructions, repair a separate copy, test old and new on identical held-out tasks and report regressions. Preserve constraints, notices and rollback. Only update an installed skill when authorized. Run python3 scripts/test_benchmark.py to diagnose the evaluator.
