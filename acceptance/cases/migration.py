# SPDX-License-Identifier: Apache-2.0
"""Comparisons adapted from the Maven GH-13762 integration tests."""

from model import Case


LEGACY = "org.apache.maven.its.gh13762:probe-maven-plugin:1.0-SNAPSHOT:"


def migration_case(name, purpose, *, profile="", binding="", lifecycle="package", failure="",
                   goal="", compare=()):
    return Case(
        name, purpose=purpose, group="migration", sets=("gh13762",),
        fixture_kind="migration-reactor", assessment_kind="migration-reactor",
        requirement_policy="migration_observation", expectation="migration-probe",
        requirement="Observe where the probe runs and which children have packaged at that point.",
        phase=binding, lifecycle=lifecycle, failure=failure, threads=2,
        profile=profile, cli_goal=goal, comparisons=compare,
        order=1100,
        limitations=("The probe records package markers. The site variant measures execution scope.",),
    )


CASES = [
    migration_case("migration-legacy-package", "Run the legacy aggregator at package.",
                   profile="aggregator-flag", binding="package"),
    migration_case("migration-after-all-inherited", "Bind the plain probe to after:all with inheritance enabled.",
                   profile="after-all", binding="after:all",
                   compare=(("migration-legacy-package", "Replace the package aggregator with after:all"),
                            ("migration-after-all-package", "Disable inheritance"))),
    migration_case("migration-after-all-package", "Bind the plain probe to after:all with inheritance disabled.",
                   profile="after-all-not-inherited", binding="after:all",
                   compare=(("migration-legacy-package", "Successful package control"),)),
    migration_case("migration-legacy-failure", "Fail child b during package with a legacy aggregator.",
                   profile="aggregator-flag", binding="package", failure="--fail-at-end"),
    migration_case("migration-after-all-failure", "Observe the plain after:all probe when child b fails.",
                   profile="after-all-not-inherited", binding="after:all", failure="--fail-at-end",
                   compare=(("migration-legacy-failure", "Replace the package aggregator with after:all"),
                            ("after-children-failure", "Compare phase-bound child ordering"))),
    migration_case("migration-legacy-compile", "Stop at compile with a legacy aggregator bound to package.",
                   profile="aggregator-flag", binding="package", lifecycle="compile"),
    migration_case("migration-after-all-compile", "Stop at compile with a plain after:all probe.",
                   profile="after-all-not-inherited", binding="after:all", lifecycle="compile",
                   compare=(("migration-legacy-compile", "Replace the package aggregator with after:all"),)),
    migration_case("migration-after-children-compile", "Stop at compile with @After(CHILDREN) bound to package.",
                   profile="after-children", binding="package", lifecycle="compile",
                   compare=(("migration-after-all-compile", "Use a phase-bound child constraint"),)),
    migration_case("migration-legacy-direct", "Invoke the legacy aggregator directly after validate.",
                   lifecycle="validate", goal=LEGACY + "aggregator-probe"),
    migration_case("migration-plain-direct", "Invoke the plain goal directly after validate.",
                   lifecycle="validate", goal=LEGACY + "probe",
                   compare=(("migration-legacy-direct", "Remove the aggregator flag"),
                            ("after-children-direct-cli", "Invoke a goal with @After(CHILDREN)"))),
    migration_case("migration-legacy-site", "Run the legacy aggregator bound to site.",
                   profile="aggregator-flag-site", binding="site", lifecycle="site"),
    migration_case("migration-after-all-site", "Request site with a plain probe bound to after:all.",
                   profile="after-all-not-inherited", binding="after:all", lifecycle="site",
                   compare=(("migration-legacy-site", "Replace the site aggregator with after:all"),)),
    migration_case("migration-after-children-site", "Request site with a probe that declares @After(CHILDREN).",
                   profile="after-children-site", binding="site", lifecycle="site",
                   compare=(("migration-legacy-site", "Use a site-phase child constraint"),)),
]


def reporting_case(name, purpose, builder, threads, profile, comparisons=()):
    return Case(
        name, purpose=purpose, group="ordering", sets=("gh13762", "dependency-reporting"),
        fixture_kind="migration-reporting", assessment_kind="migration-reporting",
        requirement_policy="dependency_verification", expectation="migration-probe",
        requirement="The report goal sees both dependencies verified when it runs.",
        phase="verify", lifecycle="verify", profile=profile, builder=builder, threads=threads,
        comparisons=comparisons, order=1101,
        limitations=("Child b delays its verify marker by five seconds. The plain concurrent run is timing-sensitive.",),
    )


CASES += [
    reporting_case("report-verify-default", "Observe dependency verification with a plain goal and one worker.",
                   "singlethreaded", 1, "report-plain"),
    reporting_case("report-verify-concurrent", "Observe dependency verification with a plain goal and two workers.",
                   "concurrent", 2, "report-plain",
                   (("report-verify-default", "Change the builder and worker count"),)),
    reporting_case("report-verify-after-dependencies", "Wait for dependency verification with @After(DEPENDENCIES).",
                   "concurrent", 2, "report-after-dependencies",
                   (("report-verify-concurrent", "Add the dependency phase constraint"),)),
]


def fork_case(name, purpose, profile, comparisons=()):
    return Case(
        name, purpose=purpose, group="fork", sets=("gh13762",),
        fixture_kind="migration-single", assessment_kind="migration-single",
        requirement_policy="fork_probe", expectation="migration-probe",
        requirement="Run the verify probe once and observe the project's package marker.",
        phase="verify", lifecycle="verify", profile=profile, threads=2, single=True,
        comparisons=comparisons, order=1102,
        limitations=("This case uses a single project and measures a lifecycle-bound goal.",),
    )


CASES += [
    fork_case("fork-package-at-verify", "Run a verify goal that explicitly forks package.", "fork-at-verify"),
    fork_case("after-project-at-verify", "Run a verify goal with @After(PROJECT) targeting package.",
              "after-project-at-verify", (("fork-package-at-verify", "Use same-project phase ordering"),)),
]
