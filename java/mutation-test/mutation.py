"""PIT mutation test helpers for the mutation-test action.

targets  Prints the PIT targetClasses of the main classes a branch changed, comma separated
         (empty when it changed none). Reads changed paths, one per line, from stdin.
summary  Writes the Markdown report of every mutations.xml under a directory, and the
         score, killed, survived and total outputs.
"""
import argparse
import glob
import os
import sys
import xml.etree.ElementTree as ET

MAIN_SOURCES = '/src/main/java/'
MAX_ROWS = 50
UNDETECTED = ('SURVIVED', 'NO_COVERAGE')


def targets(paths):
    """Maps changed .java paths under src/main/java to PIT class globs: the class and its nested classes."""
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
        for target in (name, name + '$*'):
            if target not in classes:
                classes.append(target)
    return classes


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


def summary(mutations, mode, threshold):
    lines = ['## Mutation testing', '', f'Mode: {mode}.', '']
    if not mutations:
        lines.append('No mutations: no `mutations.xml` was found, or PIT generated no mutants.')
        return '\n'.join(lines) + '\n'

    counts = {}
    for m in mutations:
        counts[m['status']] = counts.get(m['status'], 0) + 1
    lines += [
        f'**Mutation score: {score(mutations)}%** '
        f'({sum(m["detected"] for m in mutations)} of {len(mutations)} detected; threshold {threshold}%)',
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
                         f'| {cell(m["mutator"])} | {cell(m["description"])} |')
        if len(undetected) > MAX_ROWS:
            lines += ['', f'+{len(undetected) - MAX_ROWS} more in the HTML report artifact.']
    return '\n'.join(lines) + '\n'


def write_outputs(mutations, output):
    values = {
        'score': score(mutations),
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
    commands.add_parser('targets')
    report = commands.add_parser('summary')
    report.add_argument('--reports', default='.')
    report.add_argument('--mode', default='full')
    report.add_argument('--threshold', default='0')
    report.add_argument('--summary', default=os.environ.get('GITHUB_STEP_SUMMARY'))
    report.add_argument('--output', default=os.environ.get('GITHUB_OUTPUT'))
    args = parser.parse_args(argv)

    if args.command == 'targets':
        print(','.join(targets(sys.stdin)))
        return 0

    mutations = read_mutations(args.reports)
    text = summary(mutations, args.mode, args.threshold)
    if args.summary:
        with open(args.summary, 'a', encoding='utf-8') as out:
            out.write(text)
    else:
        sys.stdout.write(text)
    if args.output:
        write_outputs(mutations, args.output)
    return 0


if __name__ == '__main__':
    sys.exit(main())
