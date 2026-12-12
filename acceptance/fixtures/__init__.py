# SPDX-License-Identifier: Apache-2.0
"""Explicit fixture registry shared by planning and execution."""

from fixtures.markers import create_fixture, create_nested, create_reactor_hooks, execution, pom, child_pom, PLUGIN
from fixtures.site import _create_fixture, _pom, SITE_VERSION, JAVADOC_VERSION
from fixtures import after_children, migration
from model import Handler


def create_site(root, case):
    _create_fixture(root)


BUILDERS = {
    "markers": Handler(create_fixture, (create_nested, execution, pom, child_pom), (PLUGIN,)),
    "reactor-hooks": Handler(create_reactor_hooks, (create_fixture, create_nested, execution, pom, child_pom), (PLUGIN,)),
    "site": Handler(create_site, (_create_fixture, _pom), (SITE_VERSION, JAVADOC_VERSION)),
    "after-children": Handler(after_children.create, (pom, child_pom, execution, after_children.prepare),
                              (PLUGIN, after_children.PLUGIN_INPUTS)),
}

MIGRATION_FIXTURES = ("reactor", "reporting", "single")
BUILDERS.update({f"migration-{project}": migration.fixture_handler(project) for project in MIGRATION_FIXTURES})
PREPARERS = {"after-children": after_children.prepare,
             **{f"migration-{project}": migration.prepare for project in MIGRATION_FIXTURES}}


def build(root, case):
    BUILDERS[case.fixture_kind].function(root, case)


def prepare(root, case, maven, common):
    prepare_case = PREPARERS.get(case.fixture_kind)
    if prepare_case is not None:
        prepare_case(root, maven, common)
