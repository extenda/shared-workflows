"""Tests for mutation.py. Usage: python3 -m unittest discover -s java/mutation-test -p '*_test.py'"""
import io
import os
import tempfile
import unittest
from unittest import mock

import mutation


def mutation_xml(status, cls='com.example.Greeter', line=10, detected=None):
    detected = status in ('KILLED', 'TIMED_OUT') if detected is None else detected
    return (f"<mutation detected='{str(detected).lower()}' status='{status}' numberOfTestsRun='1'>"
            f'<sourceFile>Greeter.java</sourceFile><mutatedClass>{cls}</mutatedClass>'
            f'<mutatedMethod>greet</mutatedMethod><methodDescription>()V</methodDescription>'
            f'<lineNumber>{line}</lineNumber>'
            f'<mutator>org.pitest.mutationtest.engine.gregor.mutators.MathMutator</mutator>'
            f'<description>Replaced integer addition with subtraction</description></mutation>')


def write_report(directory, *mutations):
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, 'mutations.xml'), 'w', encoding='utf-8') as out:
        out.write('<?xml version="1.0" encoding="UTF-8"?>\n<mutations partial="true">\n')
        out.write('\n'.join(mutations))
        out.write('\n</mutations>\n')


class TargetsTest(unittest.TestCase):
    def test_maps_main_sources_to_class_and_nested_classes(self):
        self.assertEqual(
            mutation.targets(['src/main/java/com/example/Greeter.java\n']),
            ['com.example.Greeter', 'com.example.Greeter$*'])

    def test_maps_module_sources(self):
        self.assertEqual(
            mutation.targets(['api/src/main/java/com/example/api/Handler.java']),
            ['com.example.api.Handler', 'com.example.api.Handler$*'])

    def test_ignores_tests_resources_and_package_info(self):
        self.assertEqual(mutation.targets([
            'src/test/java/com/example/GreeterTest.java',
            'src/main/resources/application.yaml',
            'src/main/java/com/example/package-info.java',
            'README.md',
        ]), [])

    def test_lists_each_class_once(self):
        path = 'src/main/java/com/example/Greeter.java'
        self.assertEqual(len(mutation.targets([path, path])), 2)


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.dir.cleanup()

    def test_scores_detected_over_total(self):
        write_report(self.dir.name, mutation_xml('KILLED'), mutation_xml('TIMED_OUT'),
                     mutation_xml('SURVIVED'), mutation_xml('NO_COVERAGE'))
        mutations = mutation.read_mutations(self.dir.name)
        self.assertEqual(mutation.score(mutations), 50)
        text = mutation.summary(mutations, 'full', '0')
        self.assertIn('**Mutation score: 50%** (2 of 4 detected; threshold 0%)', text)
        self.assertIn('| SURVIVED | 1 |', text)
        self.assertIn('| `com.example.Greeter` | `greet` | 10 | NO_COVERAGE | MathMutator |', text)

    def test_merges_module_reports(self):
        write_report(os.path.join(self.dir.name, 'a', 'target', 'pit-reports'), mutation_xml('KILLED'))
        write_report(os.path.join(self.dir.name, 'b', 'target', 'pit-reports', '202612030811'),
                     mutation_xml('SURVIVED'))
        self.assertEqual(len(mutation.read_mutations(self.dir.name)), 2)

    def test_caps_the_undetected_table(self):
        write_report(self.dir.name, *(mutation_xml('SURVIVED', line=n) for n in range(60)))
        text = mutation.summary(mutation.read_mutations(self.dir.name), 'full', '0')
        self.assertEqual(text.count('| SURVIVED | MathMutator |'), mutation.MAX_ROWS)
        self.assertIn('+10 more in the HTML report artifact.', text)

    def test_reports_no_mutations(self):
        text = mutation.summary(mutation.read_mutations(self.dir.name), 'changed-only', '0')
        self.assertIn('No mutations', text)
        self.assertEqual(mutation.score([]), 0)

    def test_writes_outputs(self):
        write_report(self.dir.name, mutation_xml('KILLED'), mutation_xml('SURVIVED'))
        output = os.path.join(self.dir.name, 'output')
        summary = os.path.join(self.dir.name, 'summary.md')
        mutation.main(['summary', '--reports', self.dir.name, '--summary', summary, '--output', output])
        with open(output, encoding='utf-8') as out:
            self.assertEqual(out.read(), 'score=50\nkilled=1\nsurvived=1\ntotal=2\n')

    def test_targets_command_reads_stdin(self):
        with mock.patch('sys.stdin', io.StringIO('src/main/java/a/B.java\n')), \
                mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            mutation.main(['targets'])
        self.assertEqual(out.getvalue(), 'a.B,a.B$*\n')


if __name__ == '__main__':
    unittest.main()
