"""Every test file in tests/ runs in CI, or says here why it does not.

CI runs hand-written lists of test names (.github/workflows/tests.yml). A
test left off a list passes nowhere and fails nowhere: on 4 Dec 2026, 31 of
110 test files had never run on a pull request, among them the check that
the site publishes the pages the map links to. This reads the workflow and
fails on any tests/test_*.py, .mjs or .js it does not run.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "tests.yml"

# Test files CI does not run, each with its reason. Keep this short.
NOT_IN_CI = {
    "test_golden.py": "compares a built synthetic region with its reference; "
                      "tests/run_all.sh builds the region first (minutes, on the VM)",
}


def run_in_ci(text: str) -> set[str]:
    """File names of the tests the workflow runs."""
    ran = set()
    for loop in re.finditer(r"for t in (.*?); do(.*?)done", text, re.S):
        names = loop.group(1).replace("\\", " ").split()
        body = loop.group(2)
        for pattern, suffix in (("tests/test_$t.py", ".py"), ("tests/test_$t.mjs", ".mjs"),
                                ("tests/test_$t.js", ".js"), ("tests.test_$t", ".py")):
            if pattern in body:
                ran |= {f"test_{n}{suffix}" for n in names}
    ran |= set(re.findall(r"tests/(test_\w+\.(?:py|mjs|js))", text))
    ran |= {f"{m}.py" for m in re.findall(r"-m unittest tests\.(test_\w+)", text)}
    return ran


def missing_from_ci() -> list[str]:
    ran = run_in_ci(WORKFLOW.read_text(encoding="utf-8"))
    return sorted(p.name for p in (ROOT / "tests").glob("test_*")
                  if p.suffix in (".py", ".mjs", ".js")
                  and p.name not in ran and p.name not in NOT_IN_CI)


class CiCoverageTest(unittest.TestCase):
    def test_every_test_file_runs_in_ci(self):
        self.assertEqual(missing_from_ci(), [],
                         "add these to .github/workflows/tests.yml, or to NOT_IN_CI with a reason")

    def test_exclusions_are_real_files(self):
        for name in NOT_IN_CI:
            self.assertTrue((ROOT / "tests" / name).is_file(), name)

    def test_the_reader_sees_each_form(self):
        text = ("for t in a b \\\n c; do\n python tests/test_$t.py\n done\n"
                "for t in d; do node tests/test_$t.mjs; done\n"
                "for t in e; do python -m unittest tests.test_$t; done\n"
                "run: node tests/test_f.js\n")
        self.assertEqual(run_in_ci(text), {"test_a.py", "test_b.py", "test_c.py", "test_d.mjs",
                                           "test_e.py", "test_f.js"})


if __name__ == "__main__":
    sys.exit(unittest.main())
