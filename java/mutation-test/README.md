# Java mutation test

Runs [PIT](https://pitest.org) mutation testing on a Maven project and writes the result to the job summary.
The POM needs no PIT configuration: the action runs `org.pitest:pitest-maven:<version>:mutationCoverage`
with `-D` settings and adds `pitest-junit5-plugin` to the classpath itself.

- **Unit tests only.** `*IT` and `*Pact*Test` are excluded by default.
- **Changed classes on branches.**
  On a branch, only the main classes changed since the default branch are mutated,
  within `working-directory` and `target-classes`.
  The default branch, `workflow_dispatch` and `schedule` run fully.
  Open-source PIT has no incremental history (`withHistory` needs Arcmutate),
  so this is the incremental mode.
- **Surefire's argLine is reused.**
  PIT starts its minions with surefire's `<argLine>`,
  so the Mockito agent (`test.jvm.args`) and the JaCoCo agent stay.
  `test-compile` runs JaCoCo's `prepare-agent`, so `@{jacoco.argLine}` resolves.
  Extra JVM arguments go in `jvm-args`.
- **The summary** shows the mode, the mutation score, the mutants by status
  and up to 50 surviving or uncovered mutants.
  When PIT fails, the summary says so.
  The HTML report is uploaded as the `pit-reports` artifact for 7 days,
  suffixed with the `working-directory` when it isn't `.`.
- **A short log.** The step log starts with the mode, the targets and the PIT version;
  the changed classes and the Maven arguments are collapsed groups.
  PIT runs with `-Dverbosity=QUIET` and its plugin list at `warn`,
  so the log keeps the module headers and PIT's statistics without the spinner and minion JVM warnings.
  The result is a log line and an annotation on the run: the score as a notice,
  a failed PIT run as an error, a skipped run as a notice.
  For PIT's full log, set `extra-args: -Dverbosity=DEFAULT -Dorg.slf4j.simpleLogger.log.org.pitest=info`.
- **A POM that declares `pitest-maven` itself** keeps its plugin version.
  Its `<configuration>` wins over the action's `-D` settings,
  so a POM `targetClasses` also stops changed-only from narrowing the run,
  and the summary leaves out the threshold.
  The JUnit 5 plugin is fetched (a separate `-N` Maven call) and added
  only when the POM doesn't declare `pitest-junit5-plugin`.
  Commented-out declarations don't count.
- **List inputs can be YAML `|` blocks.** Their lines are joined with commas (`extra-args`: with spaces).

## Usage

```yaml
name: mutation
on:
  push:
  workflow_dispatch:

permissions:
  contents: read
  id-token: write

jobs:
  mutation:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0

      - uses: actions/setup-java@v6
        with:
          distribution: temurin
          java-version-file: .java-version
          cache: maven

      - uses: extenda/shared-workflows/java/mutation-test@v0
        with:
          target-classes: com.retailsvc.foo.*
          service-account-key: ${{ secrets.SECRET_AUTH }}
```

Override any setting with `with:`, for example:

```yaml
      - uses: extenda/shared-workflows/java/mutation-test@v0
        with:
          target-classes: com.retailsvc.foo.*
          excluded-classes: com.retailsvc.foo.AppLauncher,com.retailsvc.foo.generated.*
          mutators: STRONGER
          threshold: 60
          jvm-args: -Xmx1g
          extra-args: -Dverbose=true
          service-account-key: ${{ secrets.SECRET_AUTH }}
```

## Inputs

An empty input passes no `-D` setting, so PIT's own default applies.
Lists are comma separated.

| Input | PIT setting | Default | Description |
|---|---|---|---|
| `target-classes` | `targetClasses` | (required) | Classes to mutate, e.g. `com.retailsvc.foo.*` |
| `target-tests` | `targetTests` | each `target-classes` glob + `Test` | Tests to run |
| `excluded-classes` | `excludedClasses` | | Classes never mutated |
| `excluded-methods` | `excludedMethods` | | Methods never mutated |
| `excluded-test-classes` | `excludedTestClasses` | `**.*IT,**.*Pact*Test` | Tests never run |
| `avoid-calls-to` | `avoidCallsTo` | | Packages whose calls are never mutated |
| `mutators` | `mutators` | PIT `DEFAULTS` | Mutators or groups, e.g. `STRONGER` |
| `features` | `features` | | `+name` / `-name` PIT features |
| `threshold` | `mutationThreshold` | PIT `0` | Fails below this mutation score (%) |
| `coverage-threshold` | `coverageThreshold` | PIT `0` | Fails below this line coverage (%) |
| `threads` | `threads` | `4` | Minion threads |
| `timeout-factor` | `timeoutFactor` | PIT `1.25` | Multiplier on a test's normal run time before a timeout |
| `timeout-constant` | `timeoutConstant` | PIT `3000` | Milliseconds added to that timeout |
| `jvm-args` | `jvmArgs` | | Extra minion JVM arguments, on top of surefire's argLine |
| `changed-only` | | `auto` | `true`, `false`, or `auto`: true except on the default branch, `workflow_dispatch` and `schedule` |
| `base-ref` | | `origin/<default branch>` | What changed-only compares with; needs `fetch-depth: 0` |
| `artifact-name` | | `pit-reports[-<working-directory>]` | The HTML report artifact; set it when the action runs twice on one directory |
| `working-directory` | | `.` | The Maven project (root POM of a multi-module build) |
| `extra-args` | | | Further Maven arguments, appended as given |
| `pitest-version` | | `1.30.2` | pitest-maven version, unless the POM declares it |
| `junit5-plugin-version` | | `1.2.3` | pitest-junit5-plugin version, unless the POM declares it |
| `service-account-key` | | (required) | For `extenda/actions/maven` |

## Outputs

| Output | Description |
|---|---|
| `score` | Mutation score in percent: detected mutants over all mutants |
| `detected` | Detected mutants, which the score counts: killed, timed out, memory or run error |
| `killed` | Mutants with status `KILLED` only; timed-out and errored ones are in `detected` |
| `survived` | Surviving mutants |
| `total` | All mutants |
| `skipped` | `true` when changed-only found no changed main class and PIT didn't run |

## Running locally

```bash
./mvnw -N dependency:copy -Dartifact=org.pitest:pitest-junit5-plugin:1.2.3 -DoutputDirectory=target/pitest
./mvnw test-compile org.pitest:pitest-maven:1.30.2:mutationCoverage \
  '-DtargetClasses=com.retailsvc.foo.*' '-DtargetTests=com.retailsvc.foo.*Test' \
  '-DexcludedTestClasses=**.*IT,**.*Pact*Test' \
  -DadditionalClasspathElements=target/pitest/pitest-junit5-plugin-1.2.3.jar \
  -DoutputFormats=XML,HTML -DtimestampedReports=false -Dthreads=4
```

The report is `target/pit-reports/index.html`.

## Files

| File | Purpose |
|---|---|
| `action.yaml` | Runs `prepare.sh`, then PIT, then writes the summary |
| `prepare.sh` | Works out the mode, the Maven arguments and the artifact name |
| `prepare.test.sh` | Tests for `prepare.sh`, with a stub `git`: `./prepare.test.sh` |
| `mutation.py` | `targets`: changed paths to PIT class globs; `pom-has`: POM declarations; `summary`: the report and outputs |
| `mutation_test.py` | Tests: `python3 -m unittest mutation_test` |
