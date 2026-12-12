# SPDX-License-Identifier: Apache-2.0
"""Build Maven commands without preparing fixtures or starting Maven."""


def build_command(case, root, maven, common):
    command = [maven, *common, "--builder", case.builder, f"-T{case.threads}"]
    if case.fixture_kind in ("markers", "after-children", "reactor-hooks"):
        command += [f"-Ddemo.eventRoot={root}", f"-Ddemo.contributors={case.contributors}"]
    if case.profile:
        command += [f"-P{case.profile}"]
    if case.failure:
        failure_property = "-DfailModule=b" if case.fixture_kind == "migration-reactor" else "-Ddemo.failContributor=a"
        command += [case.failure, failure_property]
    if case.failure_stage:
        command += [f"-Ddemo.failureStage={case.failure_stage}"]
    if case.selection:
        command += ["-pl", case.selection]
    command.append(case.lifecycle)
    if case.cli_goal:
        command.append(case.cli_goal)
    return command
