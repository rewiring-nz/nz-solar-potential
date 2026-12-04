"""The shared-password gate goes first in <head> and checks the set hash."""

import unittest

from tools import site_gate


class SiteGateTest(unittest.TestCase):
    def test_gate_is_first_in_head(self):
        html = '<!DOCTYPE html><html><head lang="en"><title>x</title><script src="a.js"></script></head></html>'
        out = site_gate.gate_html(html, "abc")
        head_end = out.index("<head lang=\"en\">") + len('<head lang="en">')
        self.assertTrue(out[head_end:].startswith(site_gate.NOINDEX + "<script>"))
        self.assertLess(out.index('var H="abc"'), out.index('src="a.js"'))

    def test_page_without_head_is_gated(self):
        self.assertIn('var H="abc"', site_gate.gate_html("<p>hi</p>", "abc"))

    def test_empty_hash_adds_only_noindex(self):
        out = site_gate.gate_html("<html><head></head></html>", "")
        self.assertIn(site_gate.NOINDEX, out)
        self.assertNotIn("<script>", out)

    def test_set_hash_is_sha256_hex(self):
        self.assertRegex(site_gate.PASSWORD_SHA256, r"^([0-9a-f]{64})?$")


if __name__ == "__main__":
    unittest.main()
