import pathlib
import subprocess
import sys
import tempfile
import unittest


PR_BODY = pathlib.Path(__file__).resolve().parent.parent / "bin/pr-body"


class PrBodyTests(unittest.TestCase):
    def setUp(self):
        self.repo = pathlib.Path(tempfile.mkdtemp())
        self.git("init", "-q", "-b", "main")
        self.write("src/price.ts", "export const price = 1;\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "work")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                       check=True, capture_output=True)

    def write(self, relative, text):
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_pr_body(self, *features):
        self.git("add", "-A")
        self.git("commit", "-qm", "work")
        flags = [arg for feature in features for arg in ("--feature", feature)]
        return subprocess.run([sys.executable, str(PR_BODY), "main", *flags], cwd=self.repo,
                              text=True, capture_output=True, timeout=20)

    def body(self, *features):
        result = self.run_pr_body(*features)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_each_feature_gets_one_line_with_its_size_and_no_file_is_listed(self):
        self.write("src/price.ts", "export const price = 2;\n")
        self.write("src/price.test.ts", "it('prices', () => {});\n")
        self.write("docs/price.md", "Prix\n")
        self.write("README.md", "Run it.\n")
        self.write("package-lock.json", "{}\n")
        (self.repo / "img.png").write_bytes(b"\x00\x01\x02")
        body = self.body("Pricing=src/price.ts,src/price.test.ts,docs/")
        self.assertIn(
            "## Changes\n\n"
            "`6 files · +4 -1 · 1.0 test lines per code line`\n\n"
            "- **Pricing:** <what now behaves differently> `3 files · code +1 -1 · tests +1 -0 · docs +1 -0`\n"
            "- **Other:** <what now behaves differently> `3 files · docs +1 -0`\n\n"
            "## Check these\n", body)
        self.assertNotIn("src/price.ts", body)
        self.assertNotIn("README.md", body)

    def test_a_body_without_a_feature_fails(self):
        self.write("src/price.ts", "export const price = 2;\n")
        result = self.run_pr_body()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--feature", result.stderr)

    def test_a_feature_path_that_matches_no_changed_file_fails(self):
        self.write("src/price.ts", "export const price = 2;\n")
        result = self.run_pr_body("Pricing=src/prices.ts")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("src/prices.ts", result.stderr)

    def test_a_file_in_two_features_fails(self):
        self.write("src/price.ts", "export const price = 2;\n")
        result = self.run_pr_body("Pricing=src/", "Checkout=src/price.ts")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("src/price.ts", result.stderr)

    def test_visual_proof_is_included_only_when_the_diff_touches_ui_files(self):
        self.write("src/Price.tsx", "export const Price = () => null;\n")
        body = self.body("Pricing=src/Price.tsx")
        self.assertIn(
            "## Visual proof\n\n"
            "- 390 px: <screenshot>\n"
            "- 1440 px: <screenshot>\n"
            "- Interaction: <short video, or delete this line if none>\n\n"
            "## Check these\n", body)
        self.assertLess(len(body.splitlines()), 30)

    def test_css_only_pr_gets_visual_proof(self):
        self.write("src/price.module.css", ".price { display: grid }")
        self.assertIn("## Visual proof", self.body("Pricing=src/"))

    def test_visual_proof_is_omitted_when_the_diff_has_no_ui(self):
        self.write("src/price.ts", "export const price = 2;\n")
        body = self.body("Pricing=src/price.ts")
        self.assertNotIn("## Visual proof", body)
        self.assertIn("## Check these\n", body)

    def test_the_skeleton_stays_under_1500_characters_and_has_no_cleanup_section(self):
        self.write("src/price.ts", "export const price = 2;\n")
        body = self.body("Pricing=src/price.ts")
        self.assertLessEqual(len(body), 1500)
        self.assertNotIn("## Cleanup", body)

    def test_many_files_still_fit_on_one_screen(self):
        for n in range(2_500):
            self.write(f"src/f{n:04}.ts", f"export const a{n} = 1;\n")
        body = self.body("Source=src/")
        self.assertIn("`2500 files · code +2500 -0`", body)
        self.assertLess(len(body.splitlines()), 30)


if __name__ == "__main__":
    unittest.main()
