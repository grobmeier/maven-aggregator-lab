# SPDX-License-Identifier: Apache-2.0
"""Prepare the public GitHub Pages report from completed lab results."""

import argparse
from collections import Counter
from pathlib import Path
import re

from catalogue import CASES, case_metadata
from progress import compare_runs, read_results, state
from reactor_diagram import render_reactor_overview
from report import (STATUSES, case_explanation, comparison_links, load_json, outcome_reason,
                    render_progress, render_status_counts, report_document, safe_text, status_for)
from scenarios import render_scenario_guide
from specification import render_specification_comparison


def completed_run(directory, case_names):
    results = read_results(directory)
    if ({item["case"] for item in results} != case_names or
            any(item.get("assertions") != "passed" or state(item) in ("not_run", "inconclusive") for item in results)):
        raise ValueError("Publish only a complete run with passing diagnostic checks.")
    provenance = load_json(directory / "run.json")
    source = provenance.get("maven_source") if isinstance(provenance, dict) else None
    commit = source.get("commit") if isinstance(source, dict) else None
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("The run must record a full Maven commit SHA.")
    return results, commit


def commit_link(commit):
    return f'<a href="https://github.com/grobmeier/maven/commit/{commit}"><code style="overflow-wrap:anywhere">{commit}</code></a>'


def generate_page(candidate, output, run_url, baseline=None):
    if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/actions/runs/\d+(?:/attempts/\d+)?", run_url, re.ASCII):
        raise ValueError("Use the GitHub Actions URL for this run.")
    catalogue = [case_metadata(case) for case in CASES]
    selected = {case["case"]: case for case in catalogue}
    current, current_commit = completed_run(Path(candidate), set(selected))
    provenance = [f"Candidate Maven commit {commit_link(current_commit)}"]
    before = []
    if baseline is not None:
        before, baseline_commit = completed_run(Path(baseline), set(selected))
        provenance.append(f"Baseline Maven commit {commit_link(baseline_commit)}")
    comparison = compare_runs(current, before, catalogue)
    comparison["has_baseline"] = bool(before)
    comparison["requirement_counts"] = Counter(state(item) for item in current)
    progress = render_progress(comparison, "Compare only matching fixture contracts.",
                               "This run has no baseline.",
                               controls={item["case"] for item in current if status_for(item) == "control"})
    changes = {row["case"] for row in comparison["rows"] if row["change"] in ("improved", "regressed")}
    earlier = {item["case"]: item for item in before if item["case"] in changes}
    by_name = {item["case"]: item for item in current}
    counts = Counter()
    cards = []
    for name, spec in selected.items():
        result = by_name[name]
        status = status_for(result)
        counts[status] += 1
        icon, label = STATUSES[status]
        explanation = case_explanation(name, result, earlier.get(name),
                                       fallback="The workflow artifact contains the detailed observation.")
        heading = "What this control shows" if status == "control" else "Intended requirement"
        detail = outcome_reason(result, status) if status == "control" else spec["intended_requirement"]
        cards.append(f"""<article id="case-{name}" data-case="{name}" data-status="{status}">
<header><h2>{name}</h2><span class="badge {status}">{icon} {label}</span></header>
<p class="purpose">{safe_text(spec["purpose"])}</p>
{explanation}
<h3>{heading}</h3><p>{safe_text(detail)}</p>
{comparison_links(name, selected)}
</article>""")
    content = f"""<main><p><strong>{len(current)} cases passed their diagnostic assertions.</strong></p>
<p class="note">{"<br>".join(provenance)}</p>
<p><a href="{run_url}">View the GitHub Actions run and download evidence</a></p>
{render_scenario_guide(selected)}
{render_specification_comparison()}
{render_reactor_overview(selected)}
{progress}
<section class="summary" aria-label="Case status counts">{render_status_counts(counts)}</section>
<div class="toolbar"><button data-filter="all">Show all cases</button></div>
<section aria-label="Case results">{"".join(cards)}</section></main>"""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    page = output / "index.html"
    page.write_text(report_document(content, "Published acceptance report"), encoding="utf-8")
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", required=True, type=Path, help="Directory with the candidate and optional baseline runs.")
    parser.add_argument("--output-dir", required=True, type=Path, help="New directory for the public report.")
    parser.add_argument("--run-url", required=True, help="GitHub Actions URL for the completed comparison.")
    args = parser.parse_args()
    baseline = args.runs_dir / "baseline"
    try:
        print(generate_page(args.runs_dir / "candidate", args.output_dir, args.run_url,
                            baseline if baseline.is_dir() else None))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
