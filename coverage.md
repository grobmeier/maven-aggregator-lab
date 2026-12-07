# Requirement coverage

The [generated case reference](acceptance/CASES.md) is the current catalogue.
Use `./acceptance-suite.sh show CASE` to inspect a requirement, its evidence, limitations, artifacts, and related cases.

| Group | Cases | Scope |
|---|---:|---|
| Ordering | 14 | Builders, bindings, standalone projects, and reporting dependencies |
| Failure | 5 | Deliberate child failures, aggregate safety, and unresolved cleanup policy |
| Selection | 6 | Active contributors, root exclusion, and nested group boundaries |
| Inheritance | 3 | Inherited copies and explicit child declarations |
| Site | 4 | Hook timing and actual site/Javadoc rendering |
| Migration | 13 | Legacy aggregation, plain after:all, inheritance, failure, compile, direct goals, and site |
| Fork | 2 | A package fork and same-project ordering for a verify goal |

Use `./acceptance-suite.sh run --set gh13762 --maven /path/to/mvn` to run the cases adapted from the Maven team branch integration tests.
Use `--set dependency-reporting` to select the three report-module comparisons.
The migration probes record what happens when the collector runs.
The report and fork cases define requirements that can independently pass or fail.

These fixtures cover bounded scenarios. They do not establish a complete fix for aggregator issue #47.
Requirement satisfaction is separate from harness assertion success. Use saved run reports for measured results.

The [extension guide](acceptance/EXTENDING.md) explains adding cases and preserving saved comparisons.
