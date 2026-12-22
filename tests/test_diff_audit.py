import pathlib
import subprocess
import sys
import tempfile
import unittest


AUDIT = pathlib.Path(__file__).resolve().parent.parent / "bin/diff-audit"


class DiffAuditTests(unittest.TestCase):
    def setUp(self):
        self.repo = pathlib.Path(tempfile.mkdtemp())
        self.git("init", "-q", "-b", "main")
        self.write("src/price.ts", "export function price(n: number) {\n  return n * 2;\n}\n")
        self.write("src/price.test.ts", "it('doubles', () => {\n  expect(price(2)).toBe(4);\n});\n"
                   "it('zero', () => {\n  expect(price(0)).toBe(0);\n});\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                       check=True, capture_output=True)

    def write(self, relative, text):
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def audit(self, *args):
        return subprocess.run([sys.executable, str(AUDIT), "main", *args], cwd=self.repo,
                              text=True, capture_output=True, timeout=20)

    def test_naming_a_head_reads_that_commit_and_ignores_the_working_tree(self):
        self.git("checkout", "-qb", "work")
        self.write("package.json", '{"dependencies": {"kept": "1"}}\n')
        self.git("add", "-A")
        self.git("commit", "-qm", "add a dependency")
        self.write("package.json", '{"dependencies": {"scratch": "1"}}\n')
        self.write("src/scratch.test.ts", "it." + "skip('x', () => {});\n")
        output = self.audit("HEAD").stdout
        self.assertIn("kept", output)
        self.assertNotIn("scratch", output)

    def test_each_reward_hack_and_slop_shape_blocks(self):
        cases = {
            "skip": ("src/price.test.ts", "it.skip('doubles', () => {\n  expect(price(2)).toBe(4);\n});\n"
                     "it('zero', () => {\n  expect(price(0)).toBe(0);\n});\n"),
            "test-removed": ("src/price.test.ts", "it('doubles', () => {\n  expect(price(2)).toBe(4);\n});\n"),
            "weak-assert": ("src/price.test.ts", "it('doubles', () => {\n  expect(price(2)).toBe(4);\n});\n"
                            "it('zero', () => {\n  expect(price(0)).toBe(0);\n});\n"
                            "it('one', () => {\n  expect(price(1)).toBeTruthy();\n});\n"),
            "doc-read": ("src/price.test.ts", "it('doubles', () => {\n  expect(price(2)).toBe(4);\n});\n"
                         "it('zero', () => {\n  expect(price(0)).toBe(0);\n});\n"
                         "it('docs', () => {\n  expect(readFileSync('AGENTS.md', 'utf8')).toContain('x');\n});\n"),
            "escape-hatch": ("src/price.ts", "export function price(n: any) {\n  return n * 2;\n}\n"),
            "swallowed-error": ("src/price.ts", "export function price(n: number) {\n"
                                "  try { return n * 2; } catch {}\n}\n"),
            "comment": ("src/price.ts", "export function price(n: number) {\n  // double it\n  return n * 2;\n}\n"),
            "debug-leftover": ("src/price.ts", "export function price(n: number) {\n  debugger;\n  return n * 2;\n}\n"),
            "dependency": ("package.json", '{\n  "dependencies": {\n    "left-pad": "^1.3.0"\n  }\n}\n'),
            "instructions-grew": ("policy/AGENTS.md", "Ask before you deploy.\n" * 12),
        }
        for kind, (relative, text) in cases.items():
            with self.subTest(kind=kind):
                self.git("checkout", "-q", "--", ".")
                self.git("clean", "-qfd")
                self.write(relative, text)
                result = self.audit()
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(f"block {kind}: {relative}", result.stdout)
                self.assertEqual(self.audit("--allow", kind).returncode, 0)

    def test_asserting_that_a_call_never_happened_is_not_a_weak_assertion(self):
        source = "it('denies', () => {\n  expect(rpc)%s.toHaveBeenCalled();\n});\n"
        self.write("src/access.test.ts", source % ".not")
        self.assertEqual(self.audit().returncode, 0, self.audit().stdout)
        self.write("src/access.test.ts", source % "")
        self.assertIn("block weak-assert", self.audit().stdout)

    def test_changing_an_existing_assertion_in_place_blocks_until_the_pr_body_allows_it(self):
        self.write("src/price.test.ts", "it('doubles', () => {\n  expect(price(2)).toBe(5);\n});\n"
                   "it('zero', () => {\n  expect(price(0)).toBe(0);\n});\n")
        result = self.audit()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("block test-edited: src/price.test.ts", result.stdout)
        self.assertNotIn("test-removed", result.stdout)
        allowed = self.audit("--allow", "test-edited")
        self.assertEqual(allowed.returncode, 0, allowed.stdout)
        self.assertIn("allowed test-edited", allowed.stdout)

    def test_assertions_added_moved_or_in_a_new_test_file_do_not_count_as_edited(self):
        self.write("src/price.test.ts", "it('zero', () => {\n  expect(price(0)).toBe(0);\n});\n"
                   "it('doubles', () => {\n  expect(price(2)).toBe(4);\n});\n"
                   "it('triples', () => {\n  expect(price(3)).toBe(6);\n});\n")
        self.write("src/tax.test.ts", "it('taxes', () => {\n  expect(tax(10)).toBe(1);\n});\n")
        result = self.audit()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("test-edited", result.stdout)

    def test_a_small_instruction_edit_passes(self):
        self.write("policy/AGENTS.md", "Ask before you deploy.\n")
        self.assertEqual(self.audit().returncode, 0)

    def test_an_instruction_file_that_cuts_as_much_as_it_adds_passes(self):
        self.write("CLAUDE.md", "Ask before every deploy and before every release.\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "rules")
        self.write("CLAUDE.md", "Ask before a deploy or release.\nNo comments.\n")
        result = self.audit()
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_a_console_log_blocks_in_a_ui_component(self):
        self.write("src/Price.tsx", "export function Price() {\n  console.log(1);\n  return null;\n}\n")
        result = self.audit()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("block debug-leftover: src/Price.tsx:2", result.stdout)

    def test_a_clean_change_passes_and_lists_each_addition_for_the_value_check(self):
        self.write("src/tax.ts", "export function tax(n: number) {\n  console.log(n);\n  return n / 10;\n}\n")
        self.write("src/price.ts", "// eslint-disable-next-line no-console -- logs the audit trail\n"
                   "export function price(n: number) {\n  return n * 2;\n}\n")
        self.write("src/tax.test.ts", "it('reads a fixture', () => {\n  expect(readFileSync(fixture, 'utf8')).toBe('a');\n});\n")
        result = self.audit()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("new file: src/tax.ts", result.stdout)
        self.assertIn("new symbol: tax (src/tax.ts)", result.stdout)
        self.assertIn("new test: src/tax.test.ts:1", result.stdout)
        self.assertIn("net lines: +8 -0", result.stdout)
        self.assertNotIn("block", result.stdout)


if __name__ == "__main__":
    unittest.main()
