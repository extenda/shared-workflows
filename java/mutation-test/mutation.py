"""PIT mutation test helpers for the mutation-test action.

targets  Prints the PIT targetClasses of the main classes a branch changed, comma separated
         (empty when it changed none). Reads changed paths, one per line, from stdin.
         With --within, keeps only the classes that match those PIT globs.
pom-has  Exits 0 when a pom.xml under the current directory declares the artifactId,
         ignoring XML comments and target directories.
summary  Writes the Markdown report of every mutations.xml under a directory, and the
         score, detected, killed, survived and total outputs. Logs a one-line result, and annotates it.
"""
import argparse
import glob
import os
import re
import sys
import xml.etree.ElementTree as ET

MAIN_SOURCES = '/src/main/java/'
MAX_ROWS = 50
UNDETECTED = ('SURVIVED', 'NO_COVERAGE')


def glob_regex(globs):
    """PIT's class glob: `*` matches any characters, dots included, and `?` matches one."""
    patterns = []
    for item in globs.split(','):
        item = item.strip()
        if item:
            patterns.append(re.escape(item).replace(r'\*', '.*').replace(r'\?', '.'))
    return re.compile('|'.join(f'(?:{p})' for p in patterns)) if patterns else None


def targets(paths, within=''):
    """Maps changed .java paths under src/main/java to PIT class globs: the class and its nested classes.

    When `within` holds PIT globs, a class that matches none of them is left out.
    """
    scope = glob_regex(within)
    classes = []
    for path in paths:
        path = path.strip()
        if not path.endswith('.java'):
            continue
        marked = '/' + path
        if MAIN_SOURCES not in marked:
            continue
        name = marked.split(MAIN_SOURCES, 1)[1][:-len('.java')].replace('/', '.')
        if name.endswith('package-info') or name.endswith('module-info'):
            continue
        if scope and not scope.fullmatch(name):
            continue
        for target in (name, name + '$*'):
            if target not in classes:
                classes.append(target)
    return classes


POM_COMMENT = re.compile(r'<!--.*?-->', re.DOTALL)
SKIPPED_DIRS = {'target', 'node_modules', '.git'}


def pom_has(root, artifact_id):
    """Whether a pom.xml under root declares artifact_id outside an XML comment."""
    wanted = re.compile(r'<artifactId>\s*' + re.escape(artifact_id) + r'\s*</artifactId>')
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = [d for d in subdirs if d not in SKIPPED_DIRS]
        if 'pom.xml' in files:
            with open(os.path.join(directory, 'pom.xml'), encoding='utf-8', errors='replace') as pom:
                if wanted.search(POM_COMMENT.sub('', pom.read())):
                    return True
    return False


def read_mutations(report_dir):
    mutations = []
    for path in sorted(glob.glob(os.path.join(report_dir, '**', 'mutations.xml'), recursive=True)):
        for node in ET.parse(path).getroot().iter('mutation'):
            mutations.append({
                'status': node.get('status', ''),
                'detected': node.get('detected') == 'true',
                'class': node.findtext('mutatedClass', ''),
                'method': node.findtext('mutatedMethod', ''),
                'line': node.findtext('lineNumber', ''),
                'mutator': node.findtext('mutator', '').rsplit('.', 1)[-1],
                'description': node.findtext('description', ''),
            })
    return mutations


def score(mutations):
    """PIT's mutation score: detected mutants (killed, timed out, memory or run error) over all of them."""
    if not mutations:
        return 0
    return round(100 * sum(m['detected'] for m in mutations) / len(mutations))


def cell(text):
    return text.replace('|', '\\|').replace('\n', ' ')


JVM_NAME_SLASH = re.compile(r'(?<=\w)/(?=\w)')


def readable(description):
    """PIT describes calls with JVM names (`java/util/List::add`): this makes them dotted Java names."""
    return JVM_NAME_SLASH.sub('.', description)


def detected_text(mutations, threshold):
    """`42 of 44 detected; 1 survived, 1 no coverage; threshold 60%`, leaving out what is zero or unset."""
    parts = [f'{sum(m["detected"] for m in mutations)} of {len(mutations)} detected']
    undetected = [f'{n} {label}' for status, label in (('SURVIVED', 'survived'), ('NO_COVERAGE', 'no coverage'))
                  if (n := sum(m['status'] == status for m in mutations))]
    if undetected:
        parts.append(', '.join(undetected))
    if threshold:
        parts.append(f'threshold {threshold}%')
    return '; '.join(parts)


def summary(mutations, mode, threshold, outcome=''):
    """The Markdown report. An empty threshold is left out (the POM's pitest-maven may set its own);
    outcome is the PIT step's outcome, so a failed run never reads as an empty one."""
    lines = ['## Mutation testing', '', f'Mode: {mode}.', '']
    failed = outcome == 'failure'
    if not mutations:
        if outcome == 'skipped':
            lines.append('Skipped: PIT did not run.')
        elif failed:
            lines.append('**PIT failed before it wrote a report.** See the log of the "Run mutation test" step.')
        else:
            lines.append('No mutations: no `mutations.xml` was found, or PIT generated no mutants.')
        return '\n'.join(lines) + '\n'

    if failed:
        lines += ['**PIT failed**, for example below a threshold. See the log of the "Run mutation test" step.', '']
    counts = {}
    for m in mutations:
        counts[m['status']] = counts.get(m['status'], 0) + 1
    limit = f'; threshold {threshold}%' if threshold else ''
    lines += [
        f'**Mutation score: {score(mutations)}%** '
        f'({sum(m["detected"] for m in mutations)} of {len(mutations)} detected{limit})',
        '',
        '| Status | Mutants |',
        '|---|---:|',
    ]
    lines += [f'| {status} | {count} |' for status, count in sorted(counts.items())]

    undetected = sorted((m for m in mutations if m['status'] in UNDETECTED),
                        key=lambda m: (m['class'], int(m['line'] or 0)))
    if undetected:
        lines += ['', '### Undetected mutants', '',
                  '| Class | Method | Line | Status | Mutator | Change |',
                  '|---|---|---:|---|---|---|']
        for m in undetected[:MAX_ROWS]:
            lines.append(f'| `{cell(m["class"])}` | `{cell(m["method"])}` | {m["line"]} | {m["status"]} '
                         f'| {cell(m["mutator"])} | {cell(readable(m["description"]))} |')
        if len(undetected) > MAX_ROWS:
            lines += ['', f'+{len(undetected) - MAX_ROWS} more in the HTML report artifact.']
    return '\n'.join(lines) + '\n'


def command_data(text):
    """Escapes a workflow command's message."""
    return text.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')


def log_lines(mutations, threshold, outcome=''):
    """The result for the step log: a plain line, then a workflow command that annotates the run."""
    if not mutations:
        if outcome == 'skipped':
            return ['Mutation test: skipped, PIT did not run.']
        if outcome == 'failure':
            return ['Mutation test: PIT failed before it wrote a report.',
                    '::error title=Mutation test::PIT failed before it wrote a report; see "Run mutation test"']
        return ['Mutation test: no mutants.']
    result = f'{score(mutations)}% ({detected_text(mutations, threshold)})'
    if outcome == 'failure':
        return [f'Mutation score: {result}; PIT failed',
                f'::error title=Mutation test::{command_data(f"PIT failed, for example below a threshold. Score {result}")}']
    return [f'Mutation score: {result}', f'::notice title=Mutation score::{command_data(result)}']


def write_outputs(mutations, output):
    values = {
        'score': score(mutations),
        'detected': sum(m['detected'] for m in mutations),
        'killed': sum(m['status'] == 'KILLED' for m in mutations),
        'survived': sum(m['status'] == 'SURVIVED' for m in mutations),
        'total': len(mutations),
    }
    with open(output, 'a', encoding='utf-8') as out:
        for key, value in values.items():
            out.write(f'{key}={value}\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    changed = commands.add_parser('targets')
    changed.add_argument('--within', default='', help='PIT globs the changed classes must match')
    declares = commands.add_parser('pom-has')
    declares.add_argument('artifact_id')
    report = commands.add_parser('summary')
    report.add_argument('--reports', default='.')
    report.add_argument('--mode', default='full')
    report.add_argument('--threshold', default='', help='empty leaves the threshold out')
    report.add_argument('--outcome', default='', help='the outcome of the PIT step')
    report.add_argument('--summary', default=os.environ.get('GITHUB_STEP_SUMMARY'))
    report.add_argument('--output', default=os.environ.get('GITHUB_OUTPUT'))
    args = parser.parse_args(argv)

    if args.command == 'targets':
        print(','.join(targets(sys.stdin, args.within)))
        return 0
    if args.command == 'pom-has':
        return 0 if pom_has('.', args.artifact_id) else 1

    mutations = read_mutations(args.reports)
    text = summary(mutations, args.mode, args.threshold, args.outcome)
    print('\n'.join(log_lines(mutations, args.threshold, args.outcome)))
    if args.summary:
        with open(args.summary, 'a', encoding='utf-8') as out:
            out.write(text)
    else:
        sys.stdout.write(text)
    if args.output and (mutations or args.outcome != 'failure'):
        write_outputs(mutations, args.output)
    return 0


if __name__ == '__main__':
    sys.exit(main())
