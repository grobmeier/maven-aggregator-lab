# SPDX-License-Identifier: Apache-2.0
"""Connect common build situations to lab cases and Maven changes."""

from html import escape


SCENARIOS = (
    (
        "The collector runs before the children",
        "The default builder reaches the root's package phase before the children produce their files.",
        "Bind an eligible root aggregator to after:all in the legacy builders. In the concurrent builder, "
        "an @After(CHILDREN) goal can stay bound to the phase whose outputs it needs, such as package.",
        ("seq-package", "seq-after-all", "legacy-parallel-after-all", "after-children-package"),
        (
            ("Legacy after:all deferral", "7eda015cea2ae30401bec166e4b14932d5cf1980"),
            ("Shared legacy aggregation rule", "dc4aa788c747d79dfe47797d5038c47ed64a8d31"),
            ("Concurrent child ordering", "39f3072faf02c7c9083f45441257096ee4862069"),
        ),
    ),
    (
        "The collector expects an excluded child",
        "Both cases use the same POM and run mvn -pl '.,a,!b' package. The fixed list still requires b, "
        "so the collector finds a missing input and writes no ZIP.",
        "Use a fixed list if the bundle requires both files. Use the plugin's selected-contributor mode "
        "if a partial bundle is valid. In the lab, the second setting produces a ZIP with only a.",
        ("partial-fixed", "partial-selected", "nested-group"),
        (),
    ),
    (
        "The root is outside the selection",
        "Running mvn -pl a package selects a without the root. The root's ordinary before:all and after:all "
        "bindings have no root project build to run in.",
        "Bind the root goals to before:reactor and after:reactor when they need to enclose the selected build. "
        "The paired case keeps the same project selection and collects only a.",
        ("partial-no-root", "partial-no-root-reactor-hooks"),
        (("Reactor hooks for partial builds", "f4001d4e48a06e618c44a4d20d930fc96d977f93"),),
    ),
    (
        "A child fails after producing output",
        "A child can write its contribution and then fail verify. The presence of its file does not establish "
        "that the child build succeeded.",
        "Require successful child work before publishing an aggregate. The concurrent builder applies that "
        "check to both aggregation declarations on after:all. Cleanup can still run. The lab records exact "
        "cleanup policy for fail-fast and fail-at-end as undefined.",
        ("failure-after-output", "seq-failure-after-output", "after-children-failure", "verify-success"),
        (
            ("Check child success", "10fb3f4ae51e8e28b243cb57e05a8f6e45e90daf"),
            ("Apply the check to @After(CHILDREN)", "63bfd7f7c3a2ad1f6ef4f5db40569d9cedc8f948"),
        ),
    ),
    (
        "An inherited hook runs more than once",
        "When a plain after:all execution is inherited from the parent POM, each child has its own execution.",
        "Set inherited to false on a plain execution intended for the root. The concurrent builder suppresses "
        "inherited copies of reactor-wide aggregator hooks and preserves hooks declared explicitly in a child.",
        ("migration-after-all-inherited", "inheritance-on", "explicit-child-hooks"),
        (
            ("Suppress inherited aggregator copies", "575f50a7fea450309bee91fb7902e65964dcc6ed"),
            ("Plain hook tests and migration guide", "3bb28a824d56524288800aed04d90335f6531914"),
        ),
    ),
    (
        "A report needs verified dependencies",
        "A report module depends on a and b. Its verify goal can reach the point where it needs their verification "
        "results after they have packaged but while one dependency is still verifying.",
        "The concurrent builder waits for the relevant direct reactor dependencies before running eligible legacy "
        "verify goals. A Maven 4 goal can declare @After(phase = verify, type = DEPENDENCIES) explicitly.",
        ("report-verify-concurrent", "report-verify-after-dependencies"),
        (("Legacy verify ordering", "c7194c6bd7ab46313a79cd5d73e5bf8c7f2c8173"),),
    ),
    (
        "A goal needs a phase the command did not request",
        "A goal with @Execute(phase = package) can run package on direct invocation. An @After(PROJECT) declaration "
        "orders the work already in the lifecycle plan.",
        "The concurrent builder uses the fork executor for package forks. When invoking a migrated goal directly, "
        "request its prerequisite phase explicitly, for example mvn package plugin-prefix:goal.",
        ("fork-package-at-verify", "after-project-at-verify"),
        (
            ("Concurrent package forks", "c90f54a7e587623dfaab83ab8901d482c8e8929e"),
            ("Direct invocation integration test", "61a38e9ee0788ec185059bce6e0db12b61030c2e"),
        ),
    ),
    (
        "A goal waits for a later phase",
        "A compile goal declares that it must wait for package. In a build through package, each phase now depends "
        "on the other.",
        "The concurrent planner reports the cycle. Bind the goal after package when it needs package output. "
        "The lab case shows the valid verify binding. The commit includes the rejected compile binding test.",
        ("after-project-at-verify",),
        (("Cycle error and integration test", "ef4aadf073a63dcbfb60f37239c428edd125d186"),),
    ),
    (
        "The build uses the site lifecycle",
        "The site lifecycle has its own phases. A plain after:all binding from the default lifecycle never runs during site.",
        "Use after:site for a root collector that needs the child sites to finish. A source-based Javadoc report can "
        "have different timing. The real-site fixture renders that report before the children render their sites.",
        ("site-seq", "site-concurrent", "real-site-report", "migration-after-all-site"),
        (("Sequential site aggregation", "6da97c15a51393effdcc5ed3077d37510523ec15"),),
    ),
)


def render_scenario_guide(selected):
    sections = []
    for title, situation, guidance, cases, commits in SCENARIOS:
        links = [f'<a class="case-link" href="#case-{case}">{case}</a>' for case in cases if case in selected]
        if not links:
            continue
        changes = [f'<a href="https://github.com/grobmeier/maven/commit/{commit}">{escape(label)}</a>'
                   for label, commit in commits]
        changes_line = f'<p><strong>Maven changes</strong> {" · ".join(changes)}</p>' if changes else ""
        sections.append(f"""<details id="scenario-{cases[0]}">
<summary>{escape(title)}</summary>
<p><strong>When it happens</strong> {escape(situation)}</p>
<p><strong>What to do</strong> {escape(guidance)}</p>
<p><strong>Cases in this report</strong> {" · ".join(links)}</p>
{changes_line}</details>""")
    if not sections:
        return ""
    return f"""<section class="scenario-guide" aria-labelledby="scenario-heading">
<h2 id="scenario-heading">Find your build situation</h2>
<p>Open a situation to see what causes it and how to address it. Case links show this run's results.
Commit links point to the Maven team branch.</p>
{"".join(sections)}</section>"""
