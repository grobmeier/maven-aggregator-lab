# SPDX-License-Identifier: Apache-2.0
"""Check that the GH-13762 assessments preserve the evidence from the running goal."""

from pathlib import Path
import tempfile
import unittest

from assessment import evaluate
from catalogue import select_cases
from fixtures.migration import CHILD_FAILURE
from model import Execution
from planning import build_command


class MigrationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def write(self, name, contents=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)

    def assess(self, case_name, log="", exit_code=0):
        case, = select_cases(names=[case_name])
        return evaluate(case, Execution(self.root, (), exit_code, log))

    def test_explicit_failure_keeps_partial_probe_evidence(self):
        name = "migration-after-all-failure"
        case, = select_cases(names=[name])
        self.assertEqual(build_command(case, self.root, "mvn", [])[-4:],
                         ["-Pafter-all-not-inherited", "--fail-at-end", "-DfailModule=b", "package"])
        self.write("a/target/touched.txt")
        self.write("target/probe.txt", "module a packaged, module b not packaged")
        probe = "[INFO] --- probe:1.0-SNAPSHOT:probe (probe) @ reactor ---"
        result = self.assess(name, probe + "\n" + CHILD_FAILURE, 1)
        self.assertEqual(result.state, "observation_only")
        self.assertIn("Root saw module a packaged, module b not packaged.", result.observation)
        self.assertEqual(self.assess(name, probe, 1).state, "inconclusive")

    def test_report_uses_probe_snapshot_even_when_both_final_markers_exist(self):
        name = "report-verify-concurrent"
        self.write("a/target/verified.txt")
        self.write("b/target/verified.txt")
        log = "[INFO] --- probe:1.0-SNAPSHOT:report-probe (report) @ report ---"
        self.write("report/target/probe.txt", "module a verified, module b not verified")
        self.assertEqual(self.assess(name, log).state, "not_met")
        self.write("report/target/probe.txt", "module a verified, module b verified")
        self.assertEqual(self.assess(name, log).state, "met")
        self.assertEqual(self.assess(name).state, "inconclusive")

    def test_fork_success_with_no_execution_is_a_requirement_gap(self):
        name = "fork-package-at-verify"
        self.assertEqual(self.assess(name).state, "not_met")
        self.write("target/touched.txt")
        self.write("target/probe.txt", "own module packaged")
        log = "[INFO] --- probe:1.0-SNAPSHOT:fork-probe (probe) @ single ---"
        self.assertEqual(self.assess(name, log).state, "met")
        self.assertEqual(self.assess(name, log, 1).state, "inconclusive")
