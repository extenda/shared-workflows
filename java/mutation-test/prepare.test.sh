#!/usr/bin/env bash
# Tests for prepare.sh. Each case runs prepare.sh in a throwaway Maven project with the action's environment
# and asserts on its $GITHUB_OUTPUT. A stub `git` on the PATH answers rev-parse, symbolic-ref and diff
# from FAKE_* variables and logs its arguments, so no repository or commit is needed.
#
# Usage: java/mutation-test/prepare.test.sh
# The expected texts hold literal backticks and `$*`:
# shellcheck disable=SC2016
set -uo pipefail

SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/prepare.sh"
WORK_DIR=$(mktemp -d)
trap 'rm -rf "$WORK_DIR"' EXIT

passed=0
failed=0

mkdir -p "$WORK_DIR/bin"
cat > "$WORK_DIR/bin/git" << 'EOF'
#!/usr/bin/env bash
echo "git $*" >> "$FAKE_GIT_LOG"
case "$1" in
  rev-parse) [[ " $FAKE_REFS " == *" ${4%^\{commit\}} "* ]] ;;
  symbolic-ref) [[ -n "${FAKE_ORIGIN_HEAD:-}" ]] && echo "$FAKE_ORIGIN_HEAD" ;;
  diff) printf '%s' "${FAKE_DIFF:-}" ;;
  *) exit 2 ;;
esac
EOF
chmod +x "$WORK_DIR/bin/git"

# Creates a Maven project directory with the given pom.xml content and prints its path.
make_project() {
  local dir="$WORK_DIR/$1"
  mkdir -p "$dir"
  printf '%s\n' "$2" > "$dir/pom.xml"
  echo "$dir"
}

# Runs prepare.sh in <dir> with the default action environment plus the given VAR=value pairs.
# Sets $status, $out (stdout and stderr), $outputs (the GITHUB_OUTPUT file) and $gitlog.
run_prepare() {
  local dir="$1"
  shift
  outputs="$WORK_DIR/output-$RANDOM"
  gitlog="$WORK_DIR/git-$RANDOM"
  : > "$outputs"
  : > "$gitlog"
  out=$(cd "$dir" && env -i PATH="$WORK_DIR/bin:$PATH" HOME="$HOME" \
    GITHUB_OUTPUT="$outputs" RUNNER_TEMP=/runner/tmp FAKE_GIT_LOG="$gitlog" \
    FAKE_REFS=origin/master FAKE_ORIGIN_HEAD=origin/master \
    FAKE_DIFF=$'src/main/java/com/foo/Greeter.java\nsrc/main/java/com/foo/internal/Tool.java\nsrc/test/java/com/foo/GreeterTest.java\n' \
    TARGET_CLASSES='com.foo.*' EXCLUDED_TEST_CLASSES='**.*IT,**.*Pact*Test' THREADS=4 \
    CHANGED_ONLY=auto PITEST_VERSION=1.30.2 JUNIT5_PLUGIN_VERSION=1.2.3 WORKING_DIRECTORY=. \
    DEFAULT_BRANCH=master REF_NAME=feature EVENT_NAME=push \
    "$@" bash "$SCRIPT" 2>&1)
  status=$?
}

output() {
  sed -n "s/^$1=//p" "$outputs"
}

# Records the status of the command just before it: check "<name>" after a test.
check() {
  local ok=$? name="$1"
  if [[ "$ok" == 0 ]]; then
    passed=$((passed + 1))
    echo "ok   $name"
  else
    failed=$((failed + 1))
    echo "FAIL $name"
    printf '     %s\n' "${out//$'\n'/$'\n'     }"
    sed 's/^/     output: /' "$outputs"
  fi
}

has() {
  [[ "$1" == *"$2"* ]]
}

lacks() {
  [[ "$1" != *"$2"* ]]
}

PLAIN=$(make_project plain '<project><artifactId>app</artifactId></project>')

run_prepare "$PLAIN" REF_NAME=master
[[ $status == 0 && $(output mode) == full && $(output skipped) == false ]]
check "auto on the default branch runs full"
[[ ! -s "$gitlog" ]]
check "auto on the default branch doesn't diff"
args=$(output args)
has "$args" 'test-compile org.pitest:pitest-maven:1.30.2:mutationCoverage "-DtargetClasses=com.foo.*" "-DtargetTests=com.foo.*Test"'
check "full run mutates target-classes with the pinned goal"
has "$args" '"-DadditionalClasspathElements=/runner/tmp/pitest/pitest-junit5-plugin-1.2.3.jar"'
check "the JUnit 5 plugin jar is on the PIT classpath"
[[ $(output junit5) == true ]]
check "the JUnit 5 plugin is fetched by the separate step"
lacks "$args" 'dependency:copy' && lacks "$args" 'artifact=' && lacks "$args" 'outputDirectory'
check "the main Maven call doesn't fetch the plugin"
lacks "$args" 'mutators'
check "empty inputs pass no setting"
[[ -z $(output threshold) ]]
check "no threshold input leaves the threshold out of the summary"
has "$args" '"-Dverbosity=QUIET" "-Dorg.slf4j.simpleLogger.log.org.pitest=warn"'
check "PIT logs quietly"
[[ "$args" == -ntp\ * ]]
check "Maven shows no transfer progress"
has "$out" $'Mutation test: full\n  targets com.foo.*, PIT 1.30.2 (+ JUnit 5 plugin 1.2.3), threads 4\n'
check "the log starts with a short header"
has "$out" $'::group::Maven arguments\n  -ntp\n  test-compile\n' && has "$out" $'\n  "-Dthreads=4"\n'
check "the Maven arguments are a log group, one per line"
lacks "$out" 'Changed classes'
check "a full run lists no changed classes"
[[ $(output artifact) == pit-reports ]]
check "the default artifact name is pit-reports"

run_prepare "$PLAIN" EVENT_NAME=workflow_dispatch
[[ $status == 0 && $(output mode) == full ]]
check "auto on workflow_dispatch runs full"

run_prepare "$PLAIN" EVENT_NAME=schedule DEFAULT_BRANCH= FAKE_ORIGIN_HEAD=
[[ $status == 0 && $(output mode) == full ]]
check "auto on schedule, with no default branch in the payload, runs full"

run_prepare "$PLAIN"
args=$(output args)
has "$(cat "$gitlog")" 'git diff --relative --name-only --diff-filter=AMR origin/master...HEAD -- .'
check "a branch diffs only the working-directory"
has "$args" '"-DtargetClasses=com.foo.Greeter,com.foo.Greeter$*,com.foo.internal.Tool,com.foo.internal.Tool$*"'
check "a branch mutates only the changed main classes"
has "$(output mode)" 'changed-only, 2 changed main classes since `origin/master`'
check "the mode counts the changed classes"
has "$out" 'Mutation test: changed-only, 2 changed main classes since origin/master'
check "the log header has no Markdown backticks"
has "$out" $'::group::Changed classes (2)\n  com.foo.Greeter\n  com.foo.internal.Tool\n::endgroup::'
check "the changed classes are a log group, without their nested-class globs"

run_prepare "$PLAIN" TARGET_CLASSES='com.foo.Greeter*'
args=$(output args)
has "$args" '"-DtargetClasses=com.foo.Greeter,com.foo.Greeter$*"' && lacks "$args" 'Tool'
check "a branch keeps only the changed classes within target-classes"

run_prepare "$PLAIN" TARGET_CLASSES='com.bar.*'
[[ $status == 0 && $(output skipped) == true ]]
check "no changed class within target-classes skips"
has "$out" '::notice title=Mutation test::Skipped: no main class in target-classes changed since origin/master'
check "a skipped run leaves a notice"
lacks "$out" 'Maven arguments'
check "a skipped run logs no Maven arguments"

run_prepare "$PLAIN" DEFAULT_BRANCH=
[[ $status == 0 ]] && has "$(output mode)" 'since `origin/master`'
check "a branch with no default branch in the payload compares with origin/HEAD"

run_prepare "$PLAIN" DEFAULT_BRANCH= FAKE_ORIGIN_HEAD=
[[ $status != 0 ]] && has "$out" 'set base-ref'
check "a branch with no default branch at all asks for base-ref"

run_prepare "$PLAIN" BASE_REF=origin/missing
[[ $status != 0 ]] && has "$out" 'changed-only needs origin/missing'
check "a missing base ref fails"

run_prepare "$PLAIN" CHANGED_ONLY=maybe
[[ $status != 0 ]]
check "an unknown changed-only fails"

run_prepare "$PLAIN" CHANGED_ONLY=false \
  EXCLUDED_CLASSES=$'com.foo.A,\ncom.foo.B\n' JVM_ARGS=$'-Xmx1g\n-Dx=1' \
  EXTRA_ARGS=$'-Dverbose=true\n-DfullMutationMatrix=true\n'
args=$(output args)
[[ $status == 0 && $(wc -l < "$outputs" | tr -d ' ') == 6 ]]
check "multi-line inputs keep every output on one line"
has "$args" '"-DexcludedClasses=com.foo.A,com.foo.B"'
check "multi-line list inputs are joined with commas"
has "$args" '"-DjvmArgs=-Xmx1g,-Dx=1"'
check "multi-line jvm-args are joined with commas"
has "$args" ' -Dverbose=true -DfullMutationMatrix=true'
check "multi-line extra-args are joined with spaces"

run_prepare "$PLAIN" CHANGED_ONLY=false EXTRA_ARGS='::error::injected'
[[ $status == 0 ]] && lacks "$out" $'\n::error' && has "$out" $'\n  ::error::injected'
check "an input value can't start a workflow command in the log"

run_prepare "$PLAIN" TARGET_CLASSES='com.bar.*' BASE_REF='origin/100%' FAKE_REFS='origin/100%'
has "$out" '::notice title=Mutation test::Skipped: no main class in target-classes changed since origin/100%25'
check "the base-ref is escaped in the skipped notice"

run_prepare "$PLAIN" CHANGED_ONLY=false EXTRA_ARGS='-Dverbosity=DEFAULT'
args=$(output args)
has "$args" '"-Dverbosity=QUIET" "-Dorg.slf4j.simpleLogger.log.org.pitest=warn" -Dverbosity=DEFAULT'
check "extra-args comes after the quiet settings, so it overrides them"

run_prepare "$PLAIN" CHANGED_ONLY=false EXCLUDED_METHODS='say"hi'
[[ $status != 0 ]]
check "a value with a double quote fails"

run_prepare "$PLAIN" CHANGED_ONLY=false WORKING_DIRECTORY=./services/svc-a/
[[ $(output artifact) == pit-reports-services-svc-a ]]
check "the artifact name carries the working-directory"
run_prepare "$PLAIN" CHANGED_ONLY=false WORKING_DIRECTORY=svc-a ARTIFACT_NAME=mine
[[ $(output artifact) == mine ]]
check "artifact-name wins"

COMMENTED=$(make_project commented '<project>
  <!-- <plugin><artifactId>pitest-maven</artifactId></plugin>
       <dependency><artifactId>pitest-junit5-plugin</artifactId></dependency> -->
</project>')
run_prepare "$COMMENTED" CHANGED_ONLY=false
args=$(output args)
has "$args" 'pitest-maven:1.30.2:mutationCoverage'
check "a commented-out pitest-maven keeps the pinned goal"
has "$args" 'additionalClasspathElements' && [[ $(output junit5) == true ]]
check "a commented-out pitest-junit5-plugin still adds the plugin"

DECLARED=$(make_project declared '<project><modules><module>svc</module></modules></project>')
make_project declared/svc '<project>
  <plugin>
    <artifactId>pitest-maven</artifactId>
    <dependencies><dependency><artifactId>pitest-junit5-plugin</artifactId></dependency></dependencies>
  </plugin>
</project>' > /dev/null
run_prepare "$DECLARED" CHANGED_ONLY=false THRESHOLD=60
args=$(output args)
has "$args" ' org.pitest:pitest-maven:mutationCoverage '
check "a module POM's pitest-maven gets the versionless goal"
lacks "$args" 'additionalClasspathElements' && [[ $(output junit5) == false ]]
check "a POM pitest-junit5-plugin isn't fetched again"
has "$out" 'targets com.foo.*, PIT from the POM, threads 4'
check "the log header names the POM's PIT"
has "$args" '"-DmutationThreshold=60"'
check "a POM pitest-maven still gets the input threshold"
[[ -z $(output threshold) ]]
check "a POM pitest-maven leaves the threshold out of the summary"

echo
echo "$passed passed, $failed failed"
[[ $failed == 0 ]]
