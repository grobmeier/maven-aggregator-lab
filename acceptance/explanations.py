# SPDX-License-Identifier: Apache-2.0
"""Plain-language report copy. These explanations do not affect the case checks."""

import re


WHY = {
    "seq-package": (
        "Imagine the root makes a ZIP from two child JARs. During mvn package, a collector bound to the root's package "
        "phase can run while the children are still waiting to build."
    ),
    "concurrent-package": (
        "If your collector reads child files, changing the builder can change when those files are ready. "
        "This case keeps the package binding and observes the concurrent builder's timing with one worker."
    ),
    "seq-after-all": (
        "For a distribution ZIP, you need both JARs first. This runs the same mvn package command as seq-package. "
        "It binds the root collector to after:all to check if it waits for both children."
    ),
    "concurrent-after-all": (
        "You might use the concurrent builder with one worker to debug a build. This checks whether the root's "
        "after:all collector waits for both children under that scheduler."
    ),
    "legacy-parallel-after-all": (
        "A build using the legacy multithreaded builder can package two modules in parallel. "
        "The root still needs to wait for both files before it creates their combined ZIP."
    ),
    "concurrent-after-all-t2": (
        "When two workers build the children, either child can finish first. "
        "This case checks that the root waits for both under the concurrent builder."
    ),
    "single-seq": (
        "A plugin may also run in a project with no child modules. "
        "This case checks that startup and collection each happen once around that project's own output."
    ),
    "single-concurrent": (
        "The concurrent builder also runs single-project builds. "
        "This checks the same startup and collection behavior on that path."
    ),
    "failure-fast": (
        "If one module fails and you ask Maven to stop quickly, an incomplete ZIP can look ready to publish. "
        "This case checks that the build produces no successful aggregate and records what cleanup did."
    ),
    "failure-end": (
        "You may want Maven to finish independent work after one module fails. "
        "This case checks that the failed build produces no successful ZIP and records whether child b finishes."
    ),
    "verify-success": (
        "A release bundle can depend on both modules passing their checks. "
        "This case runs through verify and checks that a successful build still produces one complete ZIP."
    ),
    "failure-after-output": (
        "A module can write its files and then fail verification. "
        "This case checks whether the concurrent builder keeps the root from producing a successful ZIP in that situation."
    ),
    "partial-root-expansion": (
        "You might select the root POM and child a to limit a build to one child. "
        "This case shows which projects Maven actually includes when the root is part of the selection."
    ),
    "partial-fixed": (
        "Both cases use identical POMs and run with -pl '.,a,!b'. Maven selects the root and a, and excludes b. "
        "Only the collector's command-line setting differs. Here, -Ddemo.contributors=a,b requires both inputs. "
        "The collector rejects the build and produces no ZIP because b has no output."
    ),
    "partial-selected": (
        "Both cases use identical POMs and run with -pl '.,a,!b'. Maven selects the root and a, and excludes b. "
        "Here, -Ddemo.contributors=selected tells the collector to use the leaf modules in the selected build. "
        "The ZIP contains only a's contribution."
    ),
    "partial-no-root": (
        "Both cases run with -pl a, which excludes the root and b. This control uses before:all and after:all "
        "in the root POM. Maven builds a without running the root hooks or writing a root archive."
    ),
    "partial-no-root-reactor-hooks": (
        "Keep the same -pl a selection and the same goals. The only POM change is to bind the root goals "
        "to before:reactor and after:reactor. The root starts and finishes once, and the archive contains only a."
    ),
    "nested-group": (
        "A repository can contain a group of modules that needs its own report. "
        "The group should collect from its own children even when a project outside the group also builds."
    ),
    "nested-selected": (
        "You might build only one module inside a group and still want that group's report. "
        "This case checks that the group collects only from the child you selected."
    ),
    "inheritance-off": (
        "If only the root should open and close a reporting session, you can disable inheritance on those bindings. "
        "This case checks that both hooks run once at the root."
    ),
    "inheritance-on": (
        "Children can inherit plugin executions from their parent POM. "
        "This case checks whether the old aggregator flag prevents those inherited start and finish hooks from repeating."
    ),
    "explicit-child-hooks": (
        "A child might need its own setup and cleanup even when the root disables inheritance. "
        "This case gives child a its own bindings and records both its hooks and the root's."
    ),
    "site-seq": (
        "You might want a root website to use pages generated by both children. "
        "This case uses small output files to check whether the root's after:site collector waits on the sequential path."
    ),
    "site-concurrent": (
        "A concurrent site build can schedule the same hooks differently. "
        "This case uses the same small files as site-seq to check whether the root sees both contributions."
    ),
    "site-single": (
        "A single-project website has no child pages to wait for. "
        "This case checks that the project's own site work happens between its start and finish hooks."
    ),
    "real-site-report": (
        "The Maven Javadoc Plugin can put the classes from two modules into one site report. "
        "This case builds a real site and checks whether the aggregate Javadoc includes both classes."
    ),
    "after-children-package": (
        "Imagine a collector that should combine the child packages as soon as they are ready. "
        "In this case, the plugin uses @After(type = CHILDREN) and the POM binds its goal to package. "
        "This checks whether only the root runs the collector and sees both child files."
    ),
    "seq-failure-after-output": (
        "A module can also fail verification after writing files in a sequential build. "
        "This case checks that the single-threaded builder keeps the root from producing a successful ZIP."
    ),
    "after-children-failure": (
        "If a child fails during packaging, the collector should stay off even if its sibling finishes. "
        "This case deliberately fails child a and checks that the failure is the one Maven reports."
    ),
    "after-children-direct-cli": (
        "Think of mvn javadoc:aggregate. You ask for one set of documentation across the modules. "
        "Javadoc declares aggregator=true. The lab tests the same kind of call with a goal that declares @After(type = CHILDREN). "
        "Calling the test goal directly does not package the children."
    ),
    "migration-legacy-package": "The aggregator flag makes this the legacy control for a collector bound to package.",
    "migration-after-all-inherited": "Child POMs inherit the plain goal. Count executions in the root and both children.",
    "migration-after-all-package": "Disable inheritance to see whether a successful package build gives the same root result.",
    "migration-legacy-failure": "Fail child b during package. Observe whether the legacy collector runs when only a packages.",
    "migration-after-all-failure": "Use the same child failure to see whether the after:all hook runs during cleanup.",
    "migration-legacy-compile": "The command stops at compile. The legacy collector is bound to package.",
    "migration-after-all-compile": "The command stops at compile. Check whether after:all still runs before either child packages.",
    "migration-after-children-compile": "Bind the child-dependent goal to package. Check whether stopping at compile leaves it idle.",
    "migration-legacy-direct": "Invoke the legacy aggregator after validate and count the projects that run it.",
    "migration-plain-direct": "Invoke the plain goal after validate. A lifecycle binding supplies no ordering to this command.",
    "migration-legacy-site": "Bind the legacy aggregator to site and record where Maven runs the goal.",
    "migration-after-all-site": "Request the site lifecycle with the plain goal still bound to after:all.",
    "migration-after-children-site": "Bind the child-dependent goal to site and record where Maven runs it.",
    "report-verify-default": "A report module reads both dependencies' verify markers with the single-threaded builder.",
    "report-verify-concurrent": "Child b delays its verify marker. Check what the plain report sees with two workers.",
    "report-verify-after-dependencies": "The annotation tells Maven to wait for verify in the report module's dependencies.",
    "fork-package-at-verify": "A verify goal forks package. Check whether the goal runs and sees its own package marker.",
    "after-project-at-verify": "The verify goal declares same-project ordering after package. Check the same package evidence.",
}


SUCCESS = {
    "partial-selected": "The root made a ZIP containing only a's output.",
    "nested-group": "The group made one ZIP from a and b. The outside project built and its file stayed out of the ZIP.",
    "nested-selected": "The group made one ZIP containing only a's output.",
    "inheritance-off": "The start and finish hooks each ran once at the root, and the ZIP contained both child outputs.",
    "verify-success": "Both children passed verification and the root made one ZIP containing both outputs.",
}


def plain_observation(result, *, fallback=None):
    """Explain recognised evidence and retain the recorded wording for other outcomes."""
    observation = result.get("observation") or "No complete result is available for this case."
    unrecognized = observation if fallback is None else fallback
    if result.get("assertions") != "passed":
        return unrecognized
    name = result.get("case")
    if observation.startswith(("REQUIREMENT MET IN FIXTURE: one start", "OBSERVED SUCCESS: this execution order")):
        if name in SUCCESS:
            return SUCCESS[name]
        if result.get("single_project") or name in {"single-seq", "single-concurrent", "site-single"}:
            return "The start hook ran once. The project produced its file, and the collector ran once."
        return "Both children produced their files before the root ran its collector once."
    if observation.startswith("KNOWN GAP: aggregation ran before required contributions"):
        if name == "partial-fixed":
            return "Only a produced a file. The collector still asked for b's file, so the build failed."
        return "The root tried to collect before the child files were ready. The missing files caused the build to fail."
    if observation.startswith("KNOWN GAP: the build failed verification, but after:all"):
        return "Child a wrote its file and then failed verification. Maven reported a failed build, but the root still made a ZIP."
    if observation.startswith(("The deliberate child failure produced no successful aggregate.", "FAILED BUILD DETECTED:")):
        events = result.get("events") or []
        failure = "Child a failed after producing its file." if "work:a" in events else "Child a failed before producing its file."
        sibling = " Child b produced its file." if "work:b" in events else ""
        attempt = " The collector tried to run but produced no ZIP." if any(
            event.startswith("end-attempt:") for event in events
        ) else " No successful ZIP was produced."
        return failure + sibling + attempt
    if observation.startswith("REQUIREMENT MET IN FIXTURE: actual source-based Javadoc"):
        return "The root site included Javadoc for both child classes. That report appeared before the child sites finished."
    if observation.startswith("KNOWN GAP: root bindings do not provide hooks"):
        return "Child a built successfully. The root was excluded, so its start and finish hooks did not run."
    if observation.startswith("KNOWN GAP: aggregator=true did not suppress inherited"):
        return "The start and finish hooks ran at the root and in both children."
    if observation.startswith("OBSERVED EXPLICIT COPIES:"):
        return "The root ran its hooks, child a ran its own hooks, and child b ran neither."
    if observation.startswith("OBSERVED SELECTION:"):
        return "Maven included both children even though the command listed only the root and a."
    if observation == "Child a failed during package as intended. The collector ran in: a, b, fixture-root.":
        return "Child a failed during packaging as intended. The collector still ran at the root and in both children."
    if observation == "Child a failed during package as intended, b produced output, and the collector never ran.":
        return "Child a failed during packaging as intended. Child b produced its file. The collector never ran."
    match = re.fullmatch(r"Probe executions: root (\d+), a (\d+), b (\d+)\. Child outputs seen at the root: (.*)\.", observation)
    if match:
        root, a, b, outputs = match.groups()
        seen = {"a,b": "both child files", "(none)": "neither child file"}.get(outputs)
        if seen is None and fallback is not None:
            return fallback
        seen = seen or outputs
        if (root, a, b) == ("1", "0", "0"):
            return f"The collector ran once at the root and did not run in the children. It saw {seen}."
        if (root, a, b) == ("1", "1", "1"):
            return f"The collector ran once at the root and once in each child. The root saw {seen}."
    match = re.fullmatch(r"Direct collector executions: fixture-root (\d+), a (\d+), b (\d+)\.", observation)
    if match and match.groups() == ("1", "0", "0"):
        return "The direct call succeeded and ran the collector once at the root."
    if match and match.groups() == ("1", "1", "1"):
        return "The direct call succeeded, and the collector ran once at the root and once in each child."
    return unrecognized
