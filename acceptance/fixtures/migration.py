# SPDX-License-Identifier: Apache-2.0
"""Prepare the GH-13762 projects and read their execution evidence."""

from collections import Counter
import hashlib
from pathlib import Path
import re
import shutil
import subprocess

from model import Assessment, Handler
from run_support import environment


SOURCE = Path(__file__).with_name("gh13762")
PLUGIN_NAMES = ("plugin", "plugin-v4")
PROBE_HEADER = (
    r"^\[INFO\] --- probe(?:-v4)?:1\.0-SNAPSHOT:"
    r"(?:aggregator-probe|probe|site-probe|report-probe|fork-probe|after-project-probe)"
    r" \([^)]*\) @ (\S+) ---$"
)
CHILD_FAILURE = (
    "[ERROR] Failed to execute goal org.apache.maven.its.gh13762:probe-maven-plugin:"
    "1.0-SNAPSHOT:touch (touch) on project b: Intentional failure in b"
)


def create(root, case):
    project = case.fixture_kind.removeprefix("migration-")
    shutil.copytree(SOURCE / project, root)


def prepare(root, maven, common):
    tooling = root.parent / "tooling" / "gh13762"
    tooling.mkdir(parents=True, exist_ok=True)
    for name in PLUGIN_NAMES:
        plugin = tooling / name
        log_name = name + "-build.log"
        log_path = tooling / log_name
        ready = tooling / (name + ".installed")
        if not ready.is_file():
            if not plugin.exists():
                shutil.copytree(SOURCE / name, plugin)
            with log_path.open("w") as log:
                result = subprocess.run([maven, *common, "clean", "install"], cwd=plugin,
                                        env=environment(), stdout=log, stderr=subprocess.STDOUT)
            shutil.copyfile(log_path, root / log_name)
            if result.returncode:
                raise ValueError(f"Probe preparation failed. Inspect {log_name}.")
            ready.touch()
        else:
            shutil.copyfile(log_path, root / log_name)

def fixture_handler(project):
    inputs = []
    for name in (project, *PLUGIN_NAMES):
        inputs.extend((str(path.relative_to(SOURCE)), hashlib.sha256(path.read_bytes()).hexdigest())
                      for path in sorted((SOURCE / name).rglob("*"))
                      if path.is_file() and path.suffix in (".xml", ".java"))
    return Handler(create, (prepare, environment), (tuple(inputs), PLUGIN_NAMES))


def read_probes(run, projects, pattern):
    counts = Counter(re.findall(PROBE_HEADER, run.log, re.MULTILINE))
    links = [{"path": name + "-build.log", "label": name + " build"} for name in PLUGIN_NAMES]
    records = {}
    for name, directory in projects.items():
        path = run.root / directory / "target/probe.txt"
        if path.is_file():
            records[name] = path.read_text().strip()
            links.append({"path": str(path.relative_to(run.root)), "label": f"Probe output ({name})"})
    evidence = {"artifact_links": links, "probe_counts": dict(counts), "probe_records": records}
    if set(counts) != set(records) or any(not re.fullmatch(pattern, value) for value in records.values()):
        return None, evidence
    return counts, evidence


def incomplete(reason, evidence):
    return Assessment("inconclusive", "FAILED", reason, reason, (), evidence)


def evaluate_reactor(case, run):
    counts, evidence = read_probes(
        run, {"reactor": ".", "a": "a", "b": "b"},
        r"module a (?:not )?packaged, module b (?:not )?packaged",
    )
    errors = [line for line in run.log.splitlines() if line.startswith("[ERROR] Failed to execute goal ")]
    packaged = tuple(name for name in ("a", "b")
                     if (run.root / name / "target/touched.txt").is_file())
    expected_files = ("a",) if case.failure else ("a", "b") if case.lifecycle == "package" else ()
    if (counts is None or bool(run.exit_code) != bool(case.failure)
            or errors != ([CHILD_FAILURE] if case.failure else []) or packaged != expected_files):
        return incomplete("Require the expected build result, package markers, and matching probe evidence.", evidence)
    locations = ", ".join(f"{label} {counts[name]}" for label, name in
                          (("root", "reactor"), ("a", "a"), ("b", "b")))
    seen = evidence["probe_records"].get("reactor")
    observation = f"Probe executions: {locations}."
    if seen is not None:
        observation += f" Root saw {seen}."
    return Assessment("observation_only", "passed", observation, observation, (), evidence)


def evaluate_reporting(case, run):
    counts, evidence = read_probes(
        run, {"report": "report"}, r"module a (?:not )?verified, module b (?:not )?verified",
    )
    if (run.exit_code or counts is None or not all((run.root / name / "target/verified.txt").is_file()
                                                  for name in ("a", "b"))):
        return incomplete("Require a successful build, both final verify markers, and consistent probe evidence.", evidence)
    seen = evidence["probe_records"].get("report")
    observation = f"Report executions: {counts['report']}. "
    observation += f"The report saw {seen}." if seen is not None else "The report did not run."
    state = "met" if counts == {"report": 1} and seen == "module a verified, module b verified" else "not_met"
    return Assessment(state, "passed", observation, observation, (), evidence)


def evaluate_fork(case, run):
    counts, evidence = read_probes(run, {"single": "."}, r"own module (?:not )?packaged")
    if run.exit_code or counts is None:
        return incomplete("Require a successful verify build and consistent probe evidence.", evidence)
    seen = evidence["probe_records"].get("single")
    observation = f"Verify probe executions: {counts['single']}."
    if seen is not None:
        observation += f" The probe saw its {seen}."
    packaged = (run.root / "target/touched.txt").is_file()
    state = "met" if counts == {"single": 1} and seen == "own module packaged" and packaged else "not_met"
    return Assessment(state, "passed", observation, observation, (), evidence)
