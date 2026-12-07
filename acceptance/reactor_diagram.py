# SPDX-License-Identifier: Apache-2.0
"""Draw the project structure and selection declared by a lab fixture."""

from html import escape
from pathlib import PurePosixPath

from catalogue import CASES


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
    if case.fixture_kind == "markers":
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


def render_reactor_diagram(name):
    case = CASES_BY_NAME.get(name)
    if case is None:
        return ""
    layout = project_layout(case)
    roles = project_roles(case)
    selectors = case.selection.split(",") if case.selection else ["."]
    included = {selector for selector in selectors if not selector.startswith("!")}
    excluded = {selector[1:] for selector in selectors if selector.startswith("!")}
    edges = []
    nodes = []
    description = []
    for path, (label, x, y) in layout.items():
        project = PurePosixPath(path)
        scope = {path, *(str(parent) for parent in project.parents)}
        selected = bool(scope & included) and not scope & excluded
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
    return f'''<figure class="reactor-diagram">
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 456 {height}" role="img"
 aria-labelledby="reactor-title-{name} reactor-desc-{name}">
<title id="reactor-title-{name}">Reactor layout for {name}</title>
<desc id="reactor-desc-{name}">{escape(' '.join(description))}</desc>
<g fill="none" stroke="#8799b1" stroke-width="1.5">{''.join(edges)}</g>
<g fill="#17243b" text-anchor="middle" font-family="sans-serif">{''.join(nodes)}</g>
</svg><figcaption>{caption}. Lines connect projects to their subprojects.</figcaption></figure>'''
