# SPDX-License-Identifier: Apache-2.0
"""Show the original aggregation design alongside a fixed set of review observations."""

from html import escape


SPEC = ("https://github.com/apache/maven/blob/bec4e1c64b2d955f4af0363c7ea6d087ffc8ab5d/"
        "src/site/markdown/aggregator-goals.md")
FORK = "https://github.com/grobmeier/maven"
REVISION = "b6ee641a4378de6fcb20f1b8d9a013777c5590d9"

# Each row records a separate review experiment. Keep these out of the acceptance counts.
EXAMPLES = (
    ("Plain goal at after:all", "One call after both children", "Once, neither file", "Once, both files",
     "Existing gap", 10),
    ("Legacy aggregator=true at after:all", "One call after both children", "Once, both files", "Once, both files",
     "Fixed on legacy builders", 10),
    ("CHILDREN at after:all", "One call after both children", "Once, both files", "Once, both files",
     "Fixed on all three", 10),
    ("CHILDREN at package", "Wait for child outputs. Exact binding unspecified.", "Once, neither file",
     "Once, both files", "Builder difference", 9),
    ("Inherited aggregator at after:all", "Parent execution can be inherited", "Three calls, root sees both files",
     "One root call, both files", "Scope decision", 9),
    ("before:each and after:each", "Run around each project", "Neither hook ran", "Both ran per project",
     "Existing gap", 10),
    ("clean verify with old child files", "Collect after the children finish", "ZIP contains old files",
     "ZIP contains new files", "Existing defect", 5),
    ("Consumer after collector at after:all", "No rule for splitting the phase", "Consumer ran first",
     "Collector ran first", "Regression", 6),
    ("A fails during package, B succeeds", "Failure policy unspecified", None,
     "With -fae verify, after:all skips collection. At after:verify the collector reads B alone.",
     "Incomplete fix", 4),
    ("Direct goal needing package", "Replace a phase fork with ordering", None,
     "The fork produces files. The ordered goal needs an explicit package request.", "Migration limit", 10),
    ("Root reactor hooks with -pl a", "Excluded root unspecified", "ZIP for package only",
     "ZIP for package only", "Adding clean skips hooks", 7),
)


def render_specification_comparison():
    rows = []
    for example, concept, legacy, concurrent, result, issue in EXAMPLES:
        legacy_text = escape(legacy) if legacy else "Outside this experiment"
        rows.append(f"""<tr><th scope="row">{escape(example)}</th><td>{escape(concept)}</td>
<td>{legacy_text}</td><td>{escape(concurrent)}</td>
<td>{escape(result)} · <a href="{FORK}/issues/{issue}">#{issue}</a></td></tr>""")
    return f"""<section class="scenario-guide" aria-labelledby="spec-heading">
<h2 id="spec-heading">Original specification and observed behavior</h2>
<p>This comparison records a separate review of <a href="{FORK}/commit/{REVISION}">Maven {REVISION[:10]}</a>
against the <a href="{SPEC}#L98-L205">original specification, sections 3.1–3.6</a>.
It stays fixed when the candidate changes and does not affect the case counts.</p>
<p>Run <code>mvn package</code> unless the row gives another command. The root is the parent of A and B.
Each child writes a file at package. The table shows which files the root saw when it ran.
The root executions disable inheritance unless marked inherited. The binding tests gave the same results
with POM models 4.0.0 and 4.1.0.</p>
<p><strong>Try the first two rows.</strong> In the
<a href="{FORK}/blob/{REVISION}/its/core-it-suite/src/test/resources/gh-13762-after-all-vs-aggregator/reactor/pom.xml">test POM</a>,
compare <code>-Pafter-all-not-inherited</code> with <code>-Paggregator-flag-after-all</code> in fresh builds.
Both run once. Only the flagged goal waits on the legacy builders.</p>
<p><code>CHILDREN</code> means <code>@After(phase = "package", type = After.Type.CHILDREN)</code>.
The issue links include supporting tests and design questions.</p>
<div class="table-scroll" tabindex="0" role="region" aria-label="Builder comparison">
<table style="min-width:760px"><thead><tr><th scope="col">Example</th><th scope="col">Original concept</th>
<th scope="col">Default and -T2</th><th scope="col">-b concurrent -T2</th><th scope="col">Finding and issue</th>
</tr></thead><tbody>{"".join(rows)}</tbody></table></div>
<p>Related review findings cover <a href="{FORK}/issues/3">single-project planning (#3)</a>
and <a href="{FORK}/issues/8">project listener callbacks (#8)</a>.</p></section>"""
