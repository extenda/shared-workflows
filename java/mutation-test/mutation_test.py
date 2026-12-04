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

    def test_keeps_only_classes_within_the_target_globs(self):
        paths = ['src/main/java/com/example/Greeter.java',
                 'src/main/java/com/example/deep/Nested.java',
                 'src/main/java/com/other/Tool.java']
        self.assertEqual(mutation.targets(paths, 'com.example.*'),
                         ['com.example.Greeter', 'com.example.Greeter$*',
                          'com.example.deep.Nested', 'com.example.deep.Nested$*'])
        self.assertEqual(mutation.targets(paths, 'com.other.T??l, com.example.G*'),
                         ['com.example.Greeter', 'com.example.Greeter$*', 'com.other.Tool', 'com.other.Tool$*'])

    def test_glob_dots_are_literal(self):
        self.assertEqual(mutation.targets(['src/main/java/comXexample/A.java'], 'com.example.*'), [])

    def test_empty_globs_keep_everything(self):
        self.assertEqual(len(mutation.targets(['src/main/java/a/B.java'], '')), 2)


class PomHasTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.dir.cleanup()

    def pom(self, path, text):
        os.makedirs(os.path.join(self.dir.name, path), exist_ok=True)
        with open(os.path.join(self.dir.name, path, 'pom.xml'), 'w', encoding='utf-8') as out:
            out.write(text)

    def test_finds_a_module_declaration(self):
        self.pom('.', '<project/>')
        self.pom('svc', '<plugin><artifactId>\n  pitest-maven\n</artifactId></plugin>')
        self.assertTrue(mutation.pom_has(self.dir.name, 'pitest-maven'))

    def test_ignores_comments(self):
        self.pom('.', '<project><!-- <artifactId>pitest-maven</artifactId>\n --></project>')
        self.assertFalse(mutation.pom_has(self.dir.name, 'pitest-maven'))

    def test_ignores_target_directories(self):
        self.pom('target/classes', '<artifactId>pitest-maven</artifactId>')
        self.assertFalse(mutation.pom_has(self.dir.name, 'pitest-maven'))

    def test_needs_the_whole_artifact_id(self):
        self.pom('.', '<artifactId>pitest-maven-extra</artifactId>')
        self.assertFalse(mutation.pom_has(self.dir.name, 'pitest-maven'))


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

    def test_leaves_out_an_empty_threshold(self):
        write_report(self.dir.name, mutation_xml('KILLED'))
        text = mutation.summary(mutation.read_mutations(self.dir.name), 'full', '')
        self.assertIn('(1 of 1 detected)', text)
        self.assertNotIn('threshold', text)

    def test_reports_a_skipped_run(self):
        text = mutation.summary([], 'changed-only, no main class changed', '', 'skipped')
        self.assertIn('Skipped: PIT did not run.', text)
        self.assertNotIn('No mutations', text)

    def test_shows_jvm_names_as_java_names(self):
        self.assertEqual(mutation.readable('removed call to java/security/SecureRandom::nextBytes'),
                         'removed call to java.security.SecureRandom::nextBytes')
        self.assertEqual(mutation.readable('Replaced integer division with multiplication'),
                         'Replaced integer division with multiplication')

    def test_reports_a_failed_run_without_a_report(self):
        text = mutation.summary([], 'full', '0', 'failure')
        self.assertIn('PIT failed before it wrote a report', text)
        self.assertNotIn('No mutations', text)

    def test_reports_a_failed_run_with_a_report(self):
        write_report(self.dir.name, mutation_xml('SURVIVED'))
        text = mutation.summary(mutation.read_mutations(self.dir.name), 'full', '60', 'failure')
        self.assertIn('**PIT failed**', text)
        self.assertIn('**Mutation score: 0%** (0 of 1 detected; threshold 60%)', text)

    def test_logs_the_score_and_annotates_it(self):
        write_report(self.dir.name, mutation_xml('KILLED'), mutation_xml('TIMED_OUT'),
                     mutation_xml('SURVIVED'), mutation_xml('NO_COVERAGE'))
        self.assertEqual(mutation.log_lines(mutation.read_mutations(self.dir.name), '60'), [
            'Mutation score: 50% (2 of 4 detected; 1 survived, 1 no coverage; threshold 60%)',
            '::notice title=Mutation score::50%25 (2 of 4 detected; 1 survived, 1 no coverage; threshold 60%25)'])

    def test_logs_only_what_is_undetected(self):
        write_report(self.dir.name, mutation_xml('KILLED'))
        self.assertEqual(mutation.log_lines(mutation.read_mutations(self.dir.name), '')[0],
                         'Mutation score: 100% (1 of 1 detected)')

    def test_logs_a_failed_run_as_an_error(self):
        write_report(self.dir.name, mutation_xml('SURVIVED'))
        lines = mutation.log_lines(mutation.read_mutations(self.dir.name), '60', 'failure')
        self.assertEqual(lines[0], 'Mutation score: 0% (0 of 1 detected; 1 survived; threshold 60%); PIT failed')
        self.assertTrue(lines[1].startswith('::error title=Mutation test::'))
        self.assertTrue(mutation.log_lines([], '', 'failure')[1].startswith('::error '))

    def test_logs_a_skipped_run_without_an_annotation(self):
        self.assertEqual(mutation.log_lines([], '', 'skipped'), ['Mutation test: skipped, PIT did not run.'])

    def test_summary_command_logs_the_score(self):
        write_report(self.dir.name, mutation_xml('KILLED'))
        summary = os.path.join(self.dir.name, 'summary.md')
        with mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            mutation.main(['summary', '--reports', self.dir.name, '--summary', summary,
                           '--output', os.path.join(self.dir.name, 'output')])
        self.assertTrue(out.getvalue().startswith('Mutation score: 100% (1 of 1 detected)\n::notice '))

    def test_writes_no_outputs_for_a_failed_run_without_a_report(self):
        output = os.path.join(self.dir.name, 'output')
        summary = os.path.join(self.dir.name, 'summary.md')
        mutation.main(['summary', '--reports', self.dir.name, '--summary', summary, '--output', output,
                       '--outcome', 'failure'])
        self.assertFalse(os.path.exists(output))

    def test_writes_outputs(self):
        write_report(self.dir.name, mutation_xml('KILLED'), mutation_xml('SURVIVED'))
        output = os.path.join(self.dir.name, 'output')
        summary = os.path.join(self.dir.name, 'summary.md')
        mutation.main(['summary', '--reports', self.dir.name, '--summary', summary, '--output', output])
        with open(output, encoding='utf-8') as out:
            self.assertEqual(out.read(), 'score=50\ndetected=1\nkilled=1\nsurvived=1\ntotal=2\n')

    def test_targets_command_reads_stdin(self):
        with mock.patch('sys.stdin', io.StringIO('src/main/java/a/B.java\n')), \
                mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            mutation.main(['targets'])
        self.assertEqual(out.getvalue(), 'a.B,a.B$*\n')

    def test_targets_command_filters_by_within(self):
        with mock.patch('sys.stdin', io.StringIO('src/main/java/a/B.java\nsrc/main/java/c/D.java\n')), \
                mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            mutation.main(['targets', '--within', 'c.*'])
        self.assertEqual(out.getvalue(), 'c.D,c.D$*\n')

    def test_pom_has_command_exit_status(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, 'pom.xml'), 'w', encoding='utf-8') as out:
                out.write('<artifactId>pitest-maven</artifactId>')
            cwd = os.getcwd()
            os.chdir(root)
            try:
                self.assertEqual(mutation.main(['pom-has', 'pitest-maven']), 0)
                self.assertEqual(mutation.main(['pom-has', 'pitest-junit5-plugin']), 1)
            finally:
                os.chdir(cwd)


if __name__ == '__main__':
    unittest.main()
