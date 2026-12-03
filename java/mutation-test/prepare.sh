#!/usr/bin/env bash
# Works out the mutation test mode and the Maven arguments for the mutation-test action.
# Runs in the Maven project directory. Reads the action inputs from the environment (see action.yaml)
# and writes skipped, mode, threshold, artifact and args to $GITHUB_OUTPUT.
#
# Usage: prepare.sh (tests: prepare.test.sh)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# A `|` block input spans lines; a GITHUB_OUTPUT `key=value` line must not.
# list joins the lines of a comma separated input with commas, extra joins them with spaces.
list() {
  tr '\r\n' ',,' <<< "$1" | sed 's/[[:space:]]*,[[:space:]]*/,/g; s/,,*/,/g; s/^,//; s/,$//'
}
extra() {
  tr '\r\n' '  ' <<< "$1" | sed 's/^ *//; s/ *$//'
}

pom_has() {
  python3 "$HERE/mutation.py" pom-has "$1"
}

TARGET_CLASSES=$(list "${TARGET_CLASSES:-}")
TARGET_TESTS=$(list "${TARGET_TESTS:-}")
EXCLUDED_CLASSES=$(list "${EXCLUDED_CLASSES:-}")
EXCLUDED_METHODS=$(list "${EXCLUDED_METHODS:-}")
EXCLUDED_TEST_CLASSES=$(list "${EXCLUDED_TEST_CLASSES:-}")
AVOID_CALLS_TO=$(list "${AVOID_CALLS_TO:-}")
MUTATORS=$(list "${MUTATORS:-}")
FEATURES=$(list "${FEATURES:-}")
JVM_ARGS=$(list "${JVM_ARGS:-}")
EXTRA_ARGS=$(extra "${EXTRA_ARGS:-}")
DEFAULT_BRANCH="${DEFAULT_BRANCH:-}"

# Events without a repository payload (schedule) have no default branch: ask the clone instead.
default_branch() {
  if [[ -z "$DEFAULT_BRANCH" ]]; then
    DEFAULT_BRANCH=$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2> /dev/null || true)
    DEFAULT_BRANCH="${DEFAULT_BRANCH#origin/}"
  fi
}

case "${CHANGED_ONLY:-auto}" in
  auto)
    # The default branch, a manual run and a scheduled run mutate everything.
    changed=true
    if [[ "${EVENT_NAME:-}" == workflow_dispatch || "${EVENT_NAME:-}" == schedule ]]; then
      changed=false
    else
      default_branch
      if [[ -n "$DEFAULT_BRANCH" && "${REF_NAME:-}" == "$DEFAULT_BRANCH" ]]; then
        changed=false
      fi
    fi
    ;;
  true | false) changed="$CHANGED_ONLY" ;;
  *)
    echo "::error::changed-only must be auto, true or false, not '$CHANGED_ONLY'"
    exit 1
    ;;
esac

targets="$TARGET_CLASSES"
mode=full
skipped=false
if [[ "$changed" == true ]]; then
  base="${BASE_REF:-}"
  if [[ -z "$base" ]]; then
    default_branch
    if [[ -z "$DEFAULT_BRANCH" ]]; then
      echo "::error::changed-only can't tell the default branch: set base-ref"
      exit 1
    fi
    base="origin/$DEFAULT_BRANCH"
  fi
  if ! git rev-parse --verify --quiet "$base^{commit}" > /dev/null; then
    echo "::error::changed-only needs $base: check out with fetch-depth: 0, or set base-ref"
    exit 1
  fi
  # Only this Maven project's changes (--relative, -- .), and only classes within target-classes.
  targets=$(git diff --relative --name-only --diff-filter=AMR "$base...HEAD" -- . \
    | python3 "$HERE/mutation.py" targets --within "$TARGET_CLASSES")
  if [[ -z "$targets" ]]; then
    skipped=true
    mode="changed-only, no main class in target-classes changed since \`$base\`"
  else
    count=$(tr ',' '\n' <<< "$targets" | grep -cv '\$\*$')
    mode="changed-only, $count changed main classes since \`$base\`"
  fi
fi

tests="$TARGET_TESTS"
if [[ -z "$tests" ]]; then
  tests=$(sed 's/,/Test,/g; s/$/Test/' <<< "$TARGET_CLASSES")
fi

goal="org.pitest:pitest-maven:${PITEST_VERSION:?}:mutationCoverage"
threshold="${THRESHOLD:-0}"
if pom_has pitest-maven; then
  goal="org.pitest:pitest-maven:mutationCoverage"
  mode="$mode; the POM's pitest-maven configuration overrides these inputs"
  # The POM may set its own mutationThreshold, so the summary doesn't claim one.
  threshold=
fi

args=()
# extenda/actions/maven runs `mvn -B -V <args>` through @actions/exec, which splits the string on spaces
# and honours double quotes, with no shell. So each -D value is wrapped in literal double quotes: a value
# with spaces, `$` or `*` stays one argument. A value can't hold a double quote itself.
add() {
  if [[ -n "$2" ]]; then
    if [[ "$2" == *'"'* ]]; then
      echo "::error::the $1 setting can't contain a double quote: $2"
      exit 1
    fi
    args+=("\"-D$1=$2\"")
  fi
}

if ! pom_has pitest-junit5-plugin; then
  # Fetch the JUnit 5 plugin in the same Maven run: dependency:copy runs first in each module
  # and skips a jar it already copied.
  jar_dir="${RUNNER_TEMP:?}/pitest"
  args+=(dependency:copy)
  add artifact "org.pitest:pitest-junit5-plugin:${JUNIT5_PLUGIN_VERSION:?}"
  add outputDirectory "$jar_dir"
  add additionalClasspathElements "$jar_dir/pitest-junit5-plugin-$JUNIT5_PLUGIN_VERSION.jar"
fi
args+=(test-compile "$goal")
add targetClasses "$targets"
add targetTests "$tests"
add excludedClasses "$EXCLUDED_CLASSES"
add excludedMethods "$EXCLUDED_METHODS"
add excludedTestClasses "$EXCLUDED_TEST_CLASSES"
add avoidCallsTo "$AVOID_CALLS_TO"
add mutators "$MUTATORS"
add features "$FEATURES"
add mutationThreshold "${THRESHOLD:-}"
add coverageThreshold "${COVERAGE_THRESHOLD:-}"
add threads "${THREADS:-}"
add timeoutFactor "${TIMEOUT_FACTOR:-}"
add timeoutConstant "${TIMEOUT_CONSTANT:-}"
add jvmArgs "$JVM_ARGS"
add outputFormats XML,HTML
add timestampedReports false
add failWhenNoMutations false
if [[ -n "$EXTRA_ARGS" ]]; then
  args+=("$EXTRA_ARGS")
fi

# One artifact per working directory, so a matrix or a second use in the run doesn't clash (409).
artifact="${ARTIFACT_NAME:-}"
if [[ -z "$artifact" ]]; then
  artifact=pit-reports
  if [[ "${WORKING_DIRECTORY:-.}" != . && "${WORKING_DIRECTORY:-.}" != ./ ]]; then
    artifact="pit-reports-$(sed 's#^\./##; s#/*$##; s#[^A-Za-z0-9._-]#-#g' <<< "$WORKING_DIRECTORY")"
  fi
fi

{
  echo "skipped=$skipped"
  echo "mode=$mode"
  echo "threshold=$threshold"
  echo "artifact=$artifact"
  echo "args=${args[*]}"
} >> "${GITHUB_OUTPUT:?}"
echo "Mode: $mode"
echo "Maven: ${args[*]}"
