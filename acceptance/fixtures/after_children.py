# SPDX-License-Identifier: Apache-2.0
"""Build and assess a Maven 4 collector bound to package with @After(CHILDREN)."""

from collections import Counter
from pathlib import Path
import hashlib
import re
import shutil
import subprocess

from evidence import read_events
from fixtures.markers import child_pom, execution, pom
from model import Assessment
from run_support import environment


PLUGIN = Path(__file__).with_name("after-children-plugin")
PLUGIN_INPUTS = tuple(
    (str(path.relative_to(PLUGIN)), hashlib.sha256(path.read_bytes()).hexdigest())
    for path in (PLUGIN / "pom.xml", *sorted((PLUGIN / "src").rglob("*.java")))
)
CHILD_FAILURE = (
    "[ERROR] Failed to execute goal maven.aggregator.lab:aggregator-lab-maven-plugin:"
    "1.0-SNAPSHOT:work (contribute) on project a: DEMO_CHILD_FAILURE:a"
)
PROBE_EXECUTION = r"^\[INFO\] --- after-children-lab:1\.0-SNAPSHOT:probe \(probe\) @ (\S+) ---$"
DIRECT_PROBE_EXECUTION = r"^\[INFO\] --- after-children-lab:1\.0-SNAPSHOT:probe \(default-cli\) @ (\S+) ---$"


def create(root, case):
    root.mkdir(parents=True, exist_ok=False)
    (root / "pom.xml").write_text(pom(f"""
<groupId>maven.aggregator.lab.acceptance</groupId><artifactId>fixture-root</artifactId>
<version>1.0-SNAPSHOT</version><packaging>pom</packaging>
<modules><module>a</module><module>b</module></modules>
<build><plugins><plugin>
<groupId>maven.aggregator.lab</groupId><artifactId>after-children-maven-plugin</artifactId>
<version>1.0-SNAPSHOT</version><executions><execution><id>probe</id><phase>{case.phase}</phase>
<goals><goal>probe</goal></goals></execution></executions>
</plugin></plugins></build>"""))
    for name in ("a", "b"):
        child = root / name
        child.mkdir()
        work = execution("contribute", "package", "work", "work")
        (child / "pom.xml").write_text(child_pom(name, "fixture-root", work))


def prepare(root, maven, common):
    plugin = root / "probe-plugin"
    shutil.copytree(PLUGIN, plugin, ignore=shutil.ignore_patterns("target", ".DS_Store"))
    with (root / "probe-build.log").open("w") as log:
        result = subprocess.run([maven, *common, "install"], cwd=plugin,
                                env=environment(), stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise ValueError("Maven 4 probe preparation failed. Inspect probe-build.log.")


def evaluate(case, run):
    root = run.root
    projects = {"root": root, "a": root / "a", "b": root / "b"}
    probes = {name: directory / "target/probe.txt" for name, directory in projects.items()}
    records = {name: path.read_text().splitlines() if path.is_file() else [] for name, path in probes.items()}
    events = tuple(read_events(root))
    links = [{"path": "probe-build.log", "label": "Maven 4 probe build"}]
    links += [{"path": str(path.relative_to(root)), "label": f"Probe output ({name})"}
              for name, path in probes.items() if path.is_file()]
    contributions = {name: projects[name] / "target/contribution.txt" for name in ("a", "b")}
    complete = all(
        path.is_file() and path.read_text() == name + "\n"
        for name, path in contributions.items()
    )
    valid = any(records.values()) and all(
        line in ("", "a", "b", "a,b") for lines in records.values() for line in lines
    )
    if run.exit_code or not complete or not valid:
        reason = "A successful build, both child outputs, and valid probe records are required."
        return Assessment("inconclusive", "FAILED", reason, reason, events, {"artifact_links": links})
    counts = ", ".join(f"{name} {len(lines)}" for name, lines in records.items())
    seen = ", ".join(line or "(none)" for line in records["root"]) or "(collector did not run)"
    observation = f"Probe executions: {counts}. Child outputs seen at the root: {seen}."
    if records == {"root": ["a,b"], "a": [], "b": []}:
        reason = "The root collector ran once after both package outputs. Neither child ran the inherited probe."
        return Assessment("met", "passed", observation, reason, events, {"artifact_links": links})
    return Assessment("not_met", "passed", observation,
                      "Both children produced output, but the probe did not run once at the root after both outputs.",
                      events, {"artifact_links": links})


def evaluate_failure(case, run):
    root = run.root
    events = tuple(read_events(root))
    errors = [line for line in run.log.splitlines() if line.startswith("[ERROR] Failed to execute goal ")]
    sibling = root / "b/target/contribution.txt"
    if (not run.exit_code or errors != [CHILD_FAILURE]
            or sorted(events) != ["child-failure:a", "work:b"]
            or (root / "a/target/contribution.txt").exists()
            or not sibling.is_file() or sibling.read_text() != "b\n"):
        reason = "The evidence does not establish the deliberate package failure in child a and a completed contribution from b."
        return Assessment("inconclusive", "FAILED", reason, reason, events)

    probes = {"fixture-root": root / "target/probe.txt",
              "a": root / "a/target/probe.txt", "b": root / "b/target/probe.txt"}
    observed = set(re.findall(PROBE_EXECUTION, run.log, re.MULTILINE))
    observed.update(name for name, path in probes.items() if path.exists())
    links = [{"path": str(path.relative_to(root)), "label": f"Collector output ({name})"}
             for name, path in probes.items() if path.is_file()]
    links.append({"path": str(sibling.relative_to(root)), "label": "Child b contribution"})
    if observed:
        observation = "Child a failed during package as intended. The collector ran in: " + ", ".join(sorted(observed)) + "."
        return Assessment("not_met", "passed", observation, observation, events, {"artifact_links": links})

    observation = "Child a failed during package as intended, b produced output, and the collector never ran."
    return Assessment("met", "passed", observation, observation, events, {"artifact_links": links})


def evaluate_direct(case, run):
    root = run.root
    projects = {"fixture-root": root, "a": root / "a", "b": root / "b"}
    probes = {name: directory / "target/probe.txt" for name, directory in projects.items()}
    records = {name: path.read_text().splitlines() for name, path in probes.items() if path.is_file()}
    logged = Counter(re.findall(DIRECT_PROBE_EXECUTION, run.log, re.MULTILINE))
    events = tuple(read_events(root))
    if (run.exit_code or not logged or logged != {name: len(lines) for name, lines in records.items()}
            or any(line for lines in records.values() for line in lines) or events
            or any((directory / "target/contribution.txt").exists() for directory in projects.values())):
        reason = "Require a successful direct invocation with matching probe logs and files and no package output."
        return Assessment("inconclusive", "FAILED", reason, reason, events)

    links = [{"path": str(probes[name].relative_to(root)), "label": f"Collector output ({name})"}
             for name in records]
    counts = ", ".join(f"{name} {logged[name]}" for name in projects)
    observation = f"Direct collector executions: {counts}."
    if logged == {"fixture-root": 1}:
        return Assessment("met", "passed", observation, "The CLI goal ran once at the root.", events,
                          {"artifact_links": links})
    return Assessment("not_met", "passed", observation, "The CLI goal did not run exactly once at the root only.",
                      events, {"artifact_links": links})
