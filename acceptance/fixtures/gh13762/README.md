# GH-13762 fixture inputs

These projects adapt the `gh-13762-after-all-vs-aggregator` resources from Maven commit `45999928d7`.
The Maven 4 probe POM uses the released Maven API. The reactor disables page rendering during `site`.
The single-project fixture retains the two `verify` profiles.

- `reactor` records probe invocations and the package markers visible to the root probe.
- `reporting` records which dependencies have reached their `verify` marker when the report runs.
- `single` records whether a goal bound to `verify` sees its own package marker.
- `plugin` and `plugin-v4` provide the probe goals for these projects.
