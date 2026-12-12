# SPDX-License-Identifier: Apache-2.0
"""Draw the project structure and selection declared by a lab fixture."""

from html import escape
from pathlib import PurePosixPath

from catalogue import CASES, case_metadata


CASES_BY_NAME = {case.name: case for case in CASES}
WIDTH, HEIGHT = 132, 64


def project_layout(case):
    root = "fixture-single" if case.single else "fixture-root"
    if case.fixture_kind == "site":
        root = "real-site-root"
    elif case.fixture_kind.startswith("migration-"):
        root = case.fixture_kind.removeprefix("migration-")

    if case.single:
        return {".": (root, 228, 8)}
    if case.nested:
        return {
            ".": (root, 228, 8), "group": ("group", 152, 100), "outside": ("outside", 380, 100),
            "group/a": ("a", 76, 192), "group/b": ("b", 228, 192),
        }
    if case.fixture_kind == "migration-reporting":
        return {
            ".": (root, 228, 8), "a": ("a", 76, 100), "b": ("b", 228, 100), "report": ("report", 380, 100),
        }
    return {".": (root, 228, 8), "a": ("a", 152, 100), "b": ("b", 304, 100)}


def project_roles(case):
    if case.fixture_kind in ("markers", "reactor-hooks"):
        roles = {"group" if case.nested else ".": "Declares hooks"}
        if case.inheritance == "on":
            roles.update({"a": "Inherits hooks", "b": "Inherits hooks"})
        elif case.inheritance == "explicit":
            roles["a"] = "Declares own hooks"
        if case.expectation == "missing-b":
            roles["b"] = "Required input"
        return roles
    if case.fixture_kind == "site":
        return {".": "Javadoc report"}
    if case.fixture_kind == "after-children":
        return {".": "Collector target"}
    if case.fixture_kind == "migration-reporting":
        return {"report": "Depends on a and b"}
    return {}


def project_selection(case, layout):
    selectors = case.selection.split(",") if case.selection else ["."]
    included = {selector for selector in selectors if not selector.startswith("!")}
    excluded = {selector[1:] for selector in selectors if selector.startswith("!")}
    selection = {}
    for path in layout:
        scope = {path, *(str(parent) for parent in PurePosixPath(path).parents)}
        selection[path] = bool(scope & included) and not scope & excluded
    return selection


def render_reactor_diagram(name, *, instance="", overview_label=""):
    case = CASES_BY_NAME.get(name)
    if case is None:
        return ""
    layout = project_layout(case)
    roles = {} if overview_label else project_roles(case)
    selection = project_selection(case, layout)
    edges = []
    nodes = []
    description = []
    for path, (label, x, y) in layout.items():
        project = PurePosixPath(path)
        selected = selection[path]
        if overview_label and path == ".":
            label = "project" if len(layout) == 1 else "root"
        status = "Selected" if selected else "Excluded"
        role = roles.get(path, "Root project" if path == "." else "Subproject")
        description.append(f"{path if path != '.' else label}: {status.lower()}, {role.lower()}.")
        if path != ".":
            _, parent_x, parent_y = layout[str(project.parent)]
            start_y = parent_y + HEIGHT
            bend = (start_y + y) // 2
            edges.append(f'<path d="M{parent_x} {start_y}V{bend}H{x}V{y}"/>')
        fill, stroke, dash = ("#e8f0fe", "#5279ab", "none") if selected else ("#fff", "#6e7c91", "5 3")
        nodes.append(f'''<g data-project="{escape(path)}" data-selection="{status.lower()}">
<rect x="{x - WIDTH // 2}" y="{y}" width="{WIDTH}" height="{HEIGHT}" rx="9" fill="{fill}"
 stroke="{stroke}" stroke-width="1.5" stroke-dasharray="{dash}"/>
<text x="{x}" y="{y + 20}" font-size="15" font-weight="700">{escape(label)}</text>
<text x="{x}" y="{y + 37}" font-size="12">{escape(role)}</text>
<text x="{x}" y="{y + 54}" font-size="12" font-weight="600">{status}</text></g>''')

    height = max(y for _, _, y in layout.values()) + HEIGHT + 8
    caption = f"Project selection <code>-pl {escape(case.selection)}</code>" if case.selection else "Full fixture selected"
    svg_id = f"{instance}-{name}" if instance else name
    title = overview_label or f"Reactor layout for {name}"
    caption = "" if overview_label else f"<figcaption>{caption}. Lines connect projects to their subprojects.</figcaption>"
    view = f' data-diagram-view="{escape(instance)}"' if instance else ""
    return f'''<figure class="reactor-diagram"{view}>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 456 {height}" role="img"
 aria-labelledby="reactor-title-{svg_id} reactor-desc-{svg_id}">
<title id="reactor-title-{svg_id}">{escape(title)}</title>
<desc id="reactor-desc-{svg_id}">{escape(' '.join(description))}</desc>
<g fill="none" stroke="#8799b1" stroke-width="1.5">{''.join(edges)}</g>
<g fill="#17243b" text-anchor="middle" font-family="sans-serif">{''.join(nodes)}</g>
</svg>{caption}</figure>'''


def layout_heading(selection):
    if len(selection) == 1:
        return 6, "Single project"
    if "report" in selection:
        return 5, "Reactor with a reporting module"
    if "group" in selection:
        return (3, "Full nested reactor") if selection["."] else (4, "Nested group and a selected")
    if not selection["."]:
        return 2, "Only a selected"
    if not selection["b"]:
        return 1, "Root and a selected"
    return 0, "Root and both subprojects selected"


def case_configuration(case):
    meta = case_metadata(case)
    fields = [case.builder, f"{case.threads} {'worker' if case.threads == 1 else 'workers'}", f"mvn {case.lifecycle}"]
    if case.cli_goal:
        fields.append(f"Direct goal {case.cli_goal.rsplit(':', 1)[-1]}")
    elif meta.get("end_binding"):
        fields.append(f"Binding {meta['end_binding']}")
    if case.profile:
        fields.append(f"Profile {case.profile}")
    if case.failure:
        fields.append(case.failure)
    if case.inheritance in ("on", "off"):
        fields.append(f"Inheritance {case.inheritance}")
    if "," in case.contributors:
        fields.append(f"Fixed inputs {case.contributors}")
    return " · ".join(escape(field) for field in fields)


def render_reactor_overview(available_cases):
    groups = {}
    for case in CASES:
        scope = tuple(project_selection(case, project_layout(case)).items())
        groups.setdefault(scope, []).append(case)

    summaries = []
    gallery = []
    for scope, cases in sorted(groups.items(), key=lambda item: layout_heading(dict(item[0]))):
        _, heading = layout_heading(dict(scope))
        overview = render_reactor_diagram(cases[0].name, instance="overview", overview_label=heading)
        links = []
        for case in cases:
            name = escape(case.name)
            purpose = escape(case.purpose)
            configuration = case_configuration(case)
            has_card = case.name in available_cases
            case_link = f'<a class="case-link" href="#case-{name}">{name}</a>'
            overview_link = case_link if has_card else f'<a href="#diagram-{name}">{name}</a>'
            links.append(f'<li>{overview_link}<p>{purpose}</p><p class="case-config">{configuration}</p></li>')
            diagram = render_reactor_diagram(case.name, instance="gallery")
            detail = case_link if has_card else name
            result_note = "" if has_card else '<p class="case-config">No result in this report.</p>'
            gallery.append(f'''<div class="reactor-card" id="diagram-{name}"><h3>{detail}</h3>
<p>{purpose}</p><p class="case-config">{configuration}</p>{result_note}{diagram}</div>''')
        count = len(cases)
        summaries.append(f'''<div class="reactor-card"><h3>{escape(heading)}</h3>{overview}
<details><summary>{count} {'case' if count == 1 else 'cases'} and what they test</summary>
<ul class="reactor-case-list">{''.join(links)}</ul></details></div>''')

    return f'''<section class="reactor-overview" id="reactor-layouts" aria-labelledby="reactor-layout-heading">
<h2 id="reactor-layout-heading">Reactor layouts</h2>
<p>Compare the project trees and selections. Expand a case list to see what each test changes.</p>
<details id="reactor-gallery"><summary>Show all {len(CASES)} case diagrams</summary>
<div class="reactor-grid">{''.join(gallery)}</div></details>
<div class="reactor-grid">{''.join(summaries)}</div></section>'''
