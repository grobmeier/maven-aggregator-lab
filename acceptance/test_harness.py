# SPDX-License-Identifier: Apache-2.0
"""Check the harness without building Maven, accessing the network, or changing lab outputs.

Run from the lab directory: python3 acceptance/test_harness.py
All test fixtures use temporary directories. Synthetic report records test the renderer,
not Maven runtime behaviour.
"""

from collections import Counter
from contextlib import redirect_stdout
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from xml.etree import ElementTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pages
import report
import suite
from explanations import WHY
from reactor_diagram import render_reactor_diagram


class ReportParser(HTMLParser):
    """Read visible status counts and card classifications independently of the renderer."""

    def __init__(self, text):
        super().__init__()
        self.cards = {}
        self.counts = {}
        self.links = []
        self.scripts = []
        self.images = []
        self.ids = []
        self.current_filter = None
        self.in_strong = False
        self.feed(text)

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag == "article" and "data-case" in attributes:
            self.cards[attributes["data-case"]] = attributes.get("data-status")
        if tag == "button":
            self.current_filter = attributes.get("data-filter")
        if tag == "strong" and self.current_filter:
            self.in_strong = True
        if tag == "a":
            self.links.append(attributes.get("href", ""))
        if tag == "script":
            self.scripts.append(attributes)
        if tag == "img":
            self.images.append(attributes)

    def handle_endtag(self, tag):
        if tag == "button":
            self.current_filter = None
        if tag == "strong":
            self.in_strong = False

    def handle_data(self, text):
        if self.in_strong and self.current_filter and text.strip().isdigit():
            self.counts[self.current_filter] = int(text.strip())


class TemporaryFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="aggregator-harness-")
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)

    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))




class OrderingOracleTests(TemporaryFixture):
    def setUp(self):
        super().setUp()
        self.case = next(case for case in suite.CASES if case.name == "seq-after-all")
        self.events = self.root / "target/events.txt"
        self.events.parent.mkdir()
        self.events.write_text("start:fixture-root\ncleanup:fixture-root\nend-attempt:fixture-root\n")

    def test_exact_expected_failure_has_a_positive_control(self):
        observation, events = suite.check(
            self.case, self.root, 1, "[ERROR] DEMO_MISSING_CONTRIBUTIONS:a,b -> build failed\n")
        self.assertTrue(observation.startswith("KNOWN GAP:"))
        self.assertEqual(len(events), 3)

    def test_an_unrelated_plugin_error_does_not_pass_the_diagnostic(self):
        with self.assertRaises(AssertionError):
            suite.check(self.case, self.root, 1, "[ERROR] Plugin resolution failed\n")

    def test_a_different_missing_contributor_does_not_pass_the_diagnostic(self):
        with self.assertRaises(AssertionError):
            suite.check(self.case, self.root, 1, "[ERROR] DEMO_MISSING_CONTRIBUTIONS:a -> build failed\n")

    def test_duplicate_hooks_fail_instead_of_being_ignored(self):
        self.events.write_text("start:fixture-root\nstart:fixture-root\ncleanup:fixture-root\nend-attempt:fixture-root\n")
        with self.assertRaisesRegex(AssertionError, "more than once"):
            suite.check(self.case, self.root, 1, "DEMO_MISSING_CONTRIBUTIONS:a,b\n")

    def test_work_before_start_fails_the_ordering_requirement(self):
        self.events.write_text("work:a\nstart:fixture-root\ncleanup:fixture-root\nend-attempt:fixture-root\n")
        with self.assertRaisesRegex(AssertionError, "before the start hook"):
            suite.check(self.case, self.root, 1, "DEMO_MISSING_CONTRIBUTIONS:a,b\n")


class ReportContractTests(TemporaryFixture):
    def setUp(self):
        super().setUp()
        self.results = self.root / "results"
        self.results.mkdir()

    def record(self, name, **changes):
        value = {
            "case": name, "purpose": "Inspect a bounded fixture.", "builder": "concurrent", "threads": 1,
            "lifecycle": "package", "end_binding": "after:all", "expectation": "success",
            "intended_requirement": "Run the end hook after the contributors.",
            "expected_diagnostic": "Check ordered output.", "assertions": "passed", "exit_code": 0,
            "observation": "REQUIREMENT MET IN FIXTURE: ordered output.", "events": ["start:fixture-root"],
            "command": ["mvn", "--builder", "concurrent", "package"],
        }
        value.update(changes)
        self.write_json(self.results / name / "result.json", value)
        return value

    def manifest(self, names):
        self.write_json(self.results / "manifest.json", {"cases": [{"case": name} for name in names]})

    def render(self):
        text = report.generate_report(self.results).read_text()
        return text, ReportParser(text)

    def test_every_registered_case_has_a_collapsed_explanation(self):
        names = [case.name for case in suite.CASES]
        self.assertEqual(set(WHY), set(names))
        self.manifest(names)
        text, _ = self.render()
        self.assertEqual(text.count('<details class="case-explanation"><summary>Explain this case</summary>'), len(names))
        self.assertEqual(text.count('<figure class="reactor-diagram">'), len(names))
        self.assertIn("No complete result is available for this case.", text)

    def test_scenario_guide_links_only_to_cases_in_the_report(self):
        self.manifest(["partial-selected", "after-project-at-verify"])
        text, parsed = self.render()
        guide = text.split('<section class="scenario-guide"', 1)[1].split("</section>", 1)[0]
        self.assertIn("The collector expects an excluded child", guide)
        self.assertIn('href="#case-partial-selected"', guide)
        self.assertNotIn('href="#case-partial-fixed"', guide)
        self.assertNotIn("The root is outside the selection", guide)
        self.assertIn("Cycle error and integration test", guide)
        self.assertTrue(all(link[1:] in parsed.ids for link in ReportParser(guide).links if link.startswith("#")))

    def test_reactor_diagrams_show_project_scope_and_hook_ownership(self):
        cases = (
            ("partial-root-expansion", {".": "selected", "a": "selected", "b": "selected"}, ".", "Declares hooks"),
            ("partial-selected", {".": "selected", "a": "selected", "b": "excluded"}, ".", "Declares hooks"),
            ("partial-no-root", {".": "excluded", "a": "selected", "b": "excluded"}, ".", "Declares hooks"),
            ("nested-selected", {".": "excluded", "group": "selected", "group/a": "selected",
                                 "group/b": "excluded", "outside": "excluded"}, "group", "Declares hooks"),
            ("explicit-child-hooks", {".": "selected", "a": "selected", "b": "selected"}, "a", "Declares own hooks"),
            ("report-verify-concurrent", {".": "selected", "a": "selected", "b": "selected", "report": "selected"},
             "report", "Depends on a and b"),
            ("site-single", {".": "selected"}, ".", "Declares hooks"),
        )
        for name, expected, owner, role in cases:
            with self.subTest(case=name):
                figure = ElementTree.fromstring(render_reactor_diagram(name))
                nodes = {node.get("data-project"): node for node in figure.iter() if node.get("data-project")}
                self.assertEqual({path: node.get("data-selection") for path, node in nodes.items()}, expected)
                self.assertIn(role, "".join(nodes[owner].itertext()))

    def test_partial_report_has_distinct_layouts_and_links_to_all_cases(self):
        self.manifest(["partial-selected"])
        text, parsed = self.render()
        self.assertEqual(text.count('data-diagram-view="overview"'), 7)
        self.assertEqual(text.count('data-diagram-view="gallery"'), len(suite.CASES))
        self.assertEqual(len(parsed.ids), len(set(parsed.ids)))
        for case in suite.CASES:
            self.assertIn(f"diagram-{case.name}", parsed.ids)
            expected_link = "#case-partial-selected" if case.name == "partial-selected" else f"#diagram-{case.name}"
            self.assertIn(expected_link, parsed.links)
        self.assertIn("Show all " + str(len(suite.CASES)) + " case diagrams", text)
        self.assertIn("Fixed inputs a,b", text)
        self.assertIn("singlethreaded · 1 worker · mvn package · Binding package", text)
        self.assertIn("concurrent · 1 worker · mvn package · Binding package", text)

    def test_explanations_use_baseline_evidence_for_comparable_changes(self):
        current = self.record("after-children-direct-cli", requirement_state="met", requirement_contract="same",
                              observation="Direct collector executions: fixture-root 1, a 0, b 0.")
        second = self.record("after-children-failure", requirement_state="met", requirement_contract="new",
                             observation="Child a failed during package as intended, b produced output, and the collector never ran.")
        self.manifest([current["case"], second["case"]])
        self.write_json(self.results / "baseline.json", {"results": [
            {**current, "requirement_state": "not_met",
             "observation": "Direct collector executions: fixture-root 1, a 1, b 1."},
            {**second, "requirement_state": "not_met", "requirement_contract": "old",
             "observation": "Child a failed during package as intended. The collector ran in: a, b, fixture-root."},
        ]})
        text, _ = self.render()
        self.assertEqual(text.count("<strong>Baseline</strong>"), 1)
        self.assertIn("<strong>Baseline</strong> The direct call succeeded, and the collector ran once at the root and once in each child.", text)
        self.assertIn("<strong>This run</strong> The direct call succeeded and ran the collector once at the root.", text)
        self.assertIn("Child b produced its file. The collector never ran.", text)
        self.assertNotIn("The collector still ran at the root and in both children.", text)

    def test_status_labels_and_summary_counts_match_case_json(self):
        records = [
            self.record("met"),
            self.record("gap", observation="KNOWN GAP: aggregation ran early.", expectation="early", exit_code=1),
            self.record("expected", expectation="child-failure", exit_code=1,
                        observation="FAILED BUILD DETECTED: no success output."),
            self.record("observed", observation="OBSERVED SUCCESS: no barrier guarantee."),
            self.record("unexpected", assertions="FAILED", observation="The ZIP has the wrong contributors."),
        ]
        self.manifest([record["case"] for record in records] + ["pending"])
        text, parsed = self.render()
        self.assertEqual(parsed.cards, {
            "met": "met", "gap": "known-gap", "expected": "expected-failure",
            "observed": "observation", "unexpected": "unexpected", "pending": "incomplete",
        })
        actual = Counter(parsed.cards.values())
        self.assertEqual(parsed.counts, {status: actual[status] for status in parsed.counts})
        self.assertEqual(sum(parsed.counts.values()), len(records) + 1)
        self.assertIn("4 cases passed their diagnostic assertions", text)
        self.assertIn("5 of 6 selected cases have complete results", text)
        self.assertIn("Expected failure reproduced", text)
        self.assertNotEqual(parsed.cards["expected"], "met")
        self.assertTrue(all(not link.startswith(("/", "file:", "http:")) for link in parsed.links))

    def test_malformed_result_and_missing_manifest_do_not_look_complete(self):
        result = self.results / "broken/result.json"
        result.parent.mkdir()
        result.write_text("{invalid JSON")
        text, parsed = self.render()
        self.assertEqual(parsed.cards["broken"], "incomplete")
        self.assertIn("Expected coverage is unknown", text)
        self.assertIn("0 cases passed their diagnostic assertions", text)

    def test_empty_results_do_not_claim_success(self):
        text, parsed = self.render()
        self.assertEqual(parsed.cards, {})
        self.assertIn("No case results are available", text)
        self.assertIn("Expected coverage is unknown", text)

    def test_reasons_distinguish_builder_timing_from_a_site_observation(self):
        gap = self.record("seq-after-all", builder="singlethreaded", expectation="early", exit_code=1,
                          observation="KNOWN GAP: aggregation ran before required contributions.",
                          events=["start:fixture-root", "end-attempt:fixture-root"])
        reason = report.outcome_reason(gap, report.status_for(gap))
        self.assertIn("singlethreaded builder and after:all binding", reason)
        self.assertIn("missing-output diagnostic", reason)
        ordered = self.record("concurrent-after-all", events=["start:fixture-root", "work:a", "work:b", "end-attempt:fixture-root"])
        self.assertIn("matches the child barrier checked by this fixture", report.outcome_reason(ordered, report.status_for(ordered)))
        site = self.record("site-concurrent", lifecycle="site", end_binding="after:site",
                           observation="OBSERVED SUCCESS: no barrier guarantee.", events=ordered["events"])
        self.assertIn("successful interleaving does not establish a site child barrier", report.outcome_reason(site, report.status_for(site)))
        early_site = self.record("site-seq", builder="singlethreaded", lifecycle="site", end_binding="after:site",
                                 expectation="early", exit_code=1, observation="KNOWN GAP: missing outputs.", events=gap["events"])
        self.assertIn("hook-only trace does not establish reactor-wide site ordering", report.outcome_reason(early_site, report.status_for(early_site)))

    def test_unexpected_results_override_known_case_explanations(self):
        unexpected = self.record("seq-after-all", builder="singlethreaded", expectation="early", assertions="FAILED",
                                 exit_code=17, observation="UNEXPECTED_PLUGIN_RESOLUTION_FAILURE")
        reason = report.outcome_reason(unexpected, report.status_for(unexpected))
        self.assertIn("Inconclusive", reason)
        self.assertIn("No Maven scheduling cause is established", reason)
        self.assertNotIn("reproduces this timing gap", reason)
        self.manifest(["seq-after-all", "concurrent-after-all"])
        text, parsed = self.render()
        self.assertEqual(parsed.cards["seq-after-all"], "unexpected")
        self.assertEqual(parsed.cards["concurrent-after-all"], "incomplete")
        self.assertIn("a complete result is missing", text)
        self.assertIn("does not establish the intended Maven behaviour", text)

    def test_non_builder_gaps_explain_the_recorded_context(self):
        cases = [
            ("partial-no-root", "no-root", ["work:a"], "selection excludes the root"),
            ("partial-fixed", "missing-b", ["work:a", "end-attempt:fixture-root"], "b was outside the selected build"),
            ("inheritance-on", "inherited-copies", ["start:fixture-root", "start:a", "start:b"], "Inheritance copied those bindings"),
            ("failure-fast", "child-failure", ["child-failure:a", "cleanup:fixture-root", "end-attempt:fixture-root"], "Cleanup and the end attempt still ran"),
            ("failure-after-output", "false-success", ["child-failure:a", "end-success:fixture-root"], "Maven still exited with failure"),
        ]
        for name, expectation, events, explanation in cases:
            with self.subTest(case=name):
                value = self.record(name, expectation=expectation, events=events, exit_code=1,
                                    observation="KNOWN GAP: the checked diagnostic was reproduced.")
                reason = report.outcome_reason(value, report.status_for(value))
                self.assertIn(explanation, reason)
                self.assertNotIn("reproduces this timing gap", reason)

    def test_fixed_contributor_report_explains_the_excluded_module(self):
        value = self.record(
            "partial-fixed", expectation="missing-b", events=["work:a", "end-attempt:fixture-root"],
            exit_code=1, requirement_state="not_met",
            requirement_reason="KNOWN GAP: aggregation ran before required contributions (b).",
        )
        reason = report.outcome_reason(value, report.status_for(value))
        self.assertIn("b was outside the selected build", reason)

    def test_controlled_comparisons_link_selected_peers_and_name_absent_peers(self):
        self.record("seq-after-all", builder="singlethreaded", expectation="early", exit_code=1,
                    observation="KNOWN GAP: missing outputs.")
        self.record("concurrent-after-all")
        self.write_json(self.results / "manifest.json", {"cases": [
            {"case": "seq-after-all", "builder": "singlethreaded", "end_binding": "after:all"},
            {"case": "concurrent-after-all", "builder": "concurrent", "end_binding": "after:all"},
        ]})
        text, parsed = self.render()
        self.assertIn('id="case-concurrent-after-all"', text)
        self.assertIn('href="#case-concurrent-after-all"', text)
        self.assertIn('href="#case-seq-after-all"', text)
        self.assertIn("Builder only", text)
        self.assertIn("concurrent · after:all", text)
        self.assertIn("End binding only", text)
        self.assertIn("<code>seq-package</code>", text)
        self.assertIn("(not selected)", text)
        self.assertNotIn('href="#case-seq-package"', text)
        self.assertEqual(sum(parsed.counts.values()), 2)

    def test_dynamic_html_is_escaped_and_private_paths_are_redacted(self):
        attack = '<img src=x onerror="DYNAMIC_PAYLOAD">'
        private = "/home/private-user/workspace/sensitive-project"
        self.record("escaped", purpose=attack + " " + private,
                    observation="KNOWN GAP: " + attack + " " + private,
                    events=[attack, "event:" + private], command=[private + "/bin/mvn", "--settings", private + "/settings.xml",
                        "-Ddemo.eventRoot=" + private, "package"])
        self.manifest(["escaped"])
        (self.results / "maven-version.txt").write_text(
            "Apache Maven 4.1.0-SNAPSHOT\nMaven home: " + private + "\n"
            "Java version: 21.0.1, vendor: Test, runtime: " + private + "\n")
        text, parsed = self.render()
        self.assertIn("&lt;img", text)
        self.assertIn("DYNAMIC_PAYLOAD", text)
        self.assertEqual(parsed.images, [])
        self.assertTrue(all("src" not in script for script in parsed.scripts))
        self.assertNotIn("private-user", text)
        self.assertNotIn("sensitive-project", text)
        self.assertIn("Apache Maven 4.1.0-SNAPSHOT", text)
        self.assertIn("Java version: 21.0.1", text)


class PublishedReportTests(TemporaryFixture):
    run_url = "https://github.com/grobmeier/maven-aggregator-lab/actions/runs/123/attempts/2"

    def write_run(self, directory, commit, direct_state, direct_observation):
        records = [{"case": case.name, "assertions": "passed", "purpose": "PRIVATE_MARKER",
                    "requirement_state": "met", "requirement_contract": "same",
                    "observation": "PRIVATE_MARKER", "requirement_reason": "PRIVATE_MARKER",
                    "command": ["mvn", "-Dprivate=PRIVATE_MARKER"]} for case in suite.CASES]
        for item in records:
            if item["case"] == "after-children-direct-cli":
                item.update(requirement_state=direct_state, observation=direct_observation)
            if item["case"] == "after-children-package":
                item["observation"] = "Probe executions: root 1, a 0, b 0. Child outputs seen at the root: PRIVATE_MARKER."
        self.write_json(directory / "results.json", records)
        self.write_json(directory / "run.json", {"maven_source": {"commit": commit, "checkout": "PRIVATE_MARKER"}})
        (directory / "build.log").write_text("PRIVATE_MARKER")

    def test_public_report_has_comparison_explanations_and_no_raw_evidence(self):
        candidate, baseline, output = (self.root / name for name in ("candidate", "baseline", "public"))
        self.write_run(candidate, "1" * 40, "met", "Direct collector executions: fixture-root 1, a 0, b 0.")
        self.write_run(baseline, "2" * 40, "not_met", "Direct collector executions: fixture-root 1, a 1, b 1.")
        saved_results = (candidate / "results.json").read_bytes()
        html = pages.generate_page(candidate, output, self.run_url, baseline).read_text()
        parsed = ReportParser(html)

        self.assertEqual(set(parsed.cards), {case.name for case in suite.CASES})
        self.assertEqual(html.count("<summary>Explain this case</summary>"), len(suite.CASES))
        self.assertEqual(html.count('<figure class="reactor-diagram">'), len(suite.CASES))
        self.assertEqual(html.count('data-diagram-view="gallery"'), len(suite.CASES))
        self.assertLess(html.index('id="scenario-heading"'), html.index('aria-label="Case results"'))
        self.assertIn("https://github.com/grobmeier/maven/commit/f4001d4e48a06e618c44a4d20d930fc96d977f93", parsed.links)
        self.assertIn(self.run_url, parsed.links)
        self.assertIn("1" * 40, html)
        self.assertIn("2" * 40, html)
        self.assertIn("improved: 1", html)
        self.assertIn("once at the root and once in each child", html)
        self.assertIn("The direct call succeeded and ran the collector once at the root.", html)
        self.assertNotIn("PRIVATE_MARKER", html)
        self.assertNotIn("Inspect events and command", html)
        self.assertTrue(all(link.startswith(("#case-", "https://github.com/")) for link in parsed.links))
        self.assertEqual([path.name for path in output.iterdir()], ["index.html"])
        self.assertEqual((candidate / "results.json").read_bytes(), saved_results)
        self.assertFalse((candidate / "comparison.json").exists())

    def test_review_comparison_identifies_its_own_revision_and_links_to_the_fork(self):
        candidate = self.root / "candidate"
        self.write_run(candidate, "1" * 40, "met", "A different candidate.")
        html = pages.generate_page(candidate, self.root / "public", self.run_url).read_text()
        comparison = html.split('id="spec-heading"', 1)[1].split("</section>", 1)[0]
        self.assertIn("b6ee641a4378de6fcb20f1b8d9a013777c5590d9", comparison)
        self.assertIn("aggregator-goals.md#L98-L205", comparison)
        self.assertIn("does not affect the case counts", comparison)
        self.assertIn("Once, neither file", comparison)
        self.assertIn("Once, both files", comparison)
        self.assertIn("before:each and after:each", comparison)
        for number in range(3, 11):
            self.assertIn(f'href="https://github.com/grobmeier/maven/issues/{number}"', comparison)

    def test_public_report_counts_fixed_contributors_as_a_control(self):
        candidate = self.root / "candidate"
        self.write_run(candidate, "1" * 40, "not_met", "An open requirement.")
        results = candidate / "results.json"
        records = json.loads(results.read_text())
        fixed = next(item for item in records if item["case"] == "partial-fixed")
        fixed.update(expectation="missing-b", requirement_state="not_met",
                     events=["work:a", "end-attempt:fixture-root"])
        self.write_json(results, records)
        saved = results.read_bytes()

        html = pages.generate_page(candidate, self.root / "public", self.run_url).read_text()
        self.assertEqual(ReportParser(html).cards["partial-fixed"], "control")
        self.assertIn('<b>1</b> not met', html)
        self.assertIn('<b>1</b> intentional control', html)
        control = html.split('<article id="case-partial-fixed"', 1)[1].split("</article>", 1)[0]
        self.assertIn('href="#case-partial-selected"', control)
        self.assertIn("b was outside the selected build", control)
        self.assertEqual(results.read_bytes(), saved)

    def test_public_report_links_legacy_root_exclusion_to_opt_in_hooks(self):
        candidate = self.root / "candidate"
        self.write_run(candidate, "1" * 40, "met", "A passing case.")
        results = candidate / "results.json"
        records = json.loads(results.read_text())
        fixed = next(item for item in records if item["case"] == "partial-fixed")
        fixed.update(expectation="missing-b", requirement_state="not_met",
                     events=["work:a", "end-attempt:fixture-root"])
        root = next(item for item in records if item["case"] == "partial-no-root")
        root.update(expectation="no-root", requirement_state="not_met", exit_code=0, events=["work:a"])
        self.write_json(results, records)
        saved = results.read_bytes()

        html = pages.generate_page(candidate, self.root / "public", self.run_url).read_text()
        cards = ReportParser(html).cards
        self.assertEqual(cards["partial-no-root"], "control")
        self.assertEqual(cards["partial-no-root-reactor-hooks"], "met")
        self.assertIn("<b>0</b> not met", html)
        self.assertIn("<b>2</b> intentional controls", html)
        legacy = html.split('<article id="case-partial-no-root"', 1)[1].split("</article>", 1)[0]
        self.assertIn('href="#case-partial-no-root-reactor-hooks"', legacy)
        self.assertIn("before:all and after:all", legacy)
        opted_in = html.split('<article id="case-partial-no-root-reactor-hooks"', 1)[1].split("</article>", 1)[0]
        self.assertIn('href="#case-partial-no-root"', opted_in)
        self.assertEqual(results.read_bytes(), saved)
        self.assertEqual(report.status_for({**root, "case": "partial-no-root-reactor-hooks"}), "known-gap")
        self.assertEqual(report.status_for({**root, "exit_code": 1}), "known-gap")
        self.assertEqual(report.status_for({**root, "events": ["start:fixture-root", "work:a"]}), "known-gap")

    def test_a_single_run_can_publish_but_an_incomplete_run_cannot(self):
        candidate = self.root / "candidate"
        self.write_run(candidate, "1" * 40, "met", "Direct collector executions: fixture-root 1, a 0, b 0.")
        html = pages.generate_page(candidate, self.root / "public", self.run_url).read_text()
        self.assertIn("This run has no baseline.", html)
        self.assertNotIn("Baseline Maven commit", html)

        self.write_json(candidate / "results.json", [])
        incomplete = self.root / "incomplete"
        with self.assertRaisesRegex(ValueError, "complete run"):
            pages.generate_page(candidate, incomplete, self.run_url)
        self.assertFalse(incomplete.exists())


class FailedRunReportTests(TemporaryFixture):
    def test_unexpected_maven_failure_still_produces_the_automatic_report(self):
        acceptance = self.root / "isolated lab/acceptance"
        acceptance.mkdir(parents=True)
        executable = self.root / "mvn"
        executable.write_text(
            "#!/usr/bin/env bash\n"
            "if [[ ${1:-} == --version ]]; then\n"
            "  printf '%s\\n' 'Apache Maven 4.1.0-SNAPSHOT'\n"
            "  exit 0\n"
            "fi\n"
            "printf '%s\\n' 'UNEXPECTED_PLUGIN_RESOLUTION_FAILURE' >&2\n"
            "exit 17\n"
        )
        executable.chmod(0o755)
        output = acceptance.parent / "acceptance-runs/test"
        arguments = ["acceptance-suite.sh", "--maven", str(executable), "--case", "seq-after-all", "--output-dir", str(output)]
        # Relocate the production runner's output root to the temporary test lab.
        with mock.patch.object(suite, "__file__", str(acceptance / "suite.py")), \
                mock.patch.object(sys, "argv", arguments), mock.patch.object(suite, "prepare_plugin", return_value=[]), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:
                suite.main()
        self.assertEqual(stopped.exception.code, 1)
        results = json.loads((output / "results.json").read_text())
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["exit_code"], 17)
        self.assertEqual(results[0]["assertions"], "FAILED")
        self.assertIn("UNEXPECTED_PLUGIN_RESOLUTION_FAILURE", (output / "seq-after-all/build.log").read_text())
        parsed = ReportParser((output / "report.html").read_text())
        self.assertEqual(parsed.cards, {"seq-after-all": "unexpected"})
        self.assertEqual(parsed.counts["unexpected"], 1)
        self.assertEqual(parsed.counts["met"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
