"""Offline tests for the fragile bits: rate scraping heuristics and news tagging.

Run:  python -m unittest discover -s collector/tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collect as c  # noqa: E402

# Shaped like typical Indian rate pages: headings, per-gram tables, 8g/10g rows,
# change columns, and unrelated ₹ amounts that must be ignored.
GOODRETURNS_LIKE = """
<html><head><script>var x = "₹ 99,999";</script></head><body>
<h1>Gold Rate in Chennai Today</h1>
<p>The price of gold in Chennai has risen by ₹ 40 today.</p>
<h2>Today 24 Carat Gold Rate Per Gram in Chennai (INR)</h2>
<table><tr><th>Gram</th><th>Today</th><th>Yesterday</th><th>Change</th></tr>
<tr><td>1</td><td>₹ 13,092</td><td>₹ 13,048</td><td>+ ₹ 44</td></tr>
<tr><td>8</td><td>₹ 1,04,736</td><td>₹ 1,04,384</td><td>+ ₹ 352</td></tr>
<tr><td>10</td><td>₹ 1,30,920</td><td>₹ 1,30,480</td><td>+ ₹ 440</td></tr></table>
<h2>Today 22 Carat Gold Rate Per Gram in Chennai (INR)</h2>
<table><tr><td>1</td><td>₹ 12,000</td><td>₹ 11,960</td><td>+ ₹ 40</td></tr>
<tr><td>8</td><td>₹ 96,000</td><td>₹ 95,680</td><td>+ ₹ 320</td></tr></table>
<h3>Silver Rate in Chennai</h3><p>1 gram ₹ 182.00, 1 kg ₹ 1,82,000</p>
</body></html>
"""

LIVECHENNAI_LIKE = """
<table><tr><th>Date</th><th>Pure Gold (24 k) 1 gram</th><th>Standard Gold (22 K) 1 gram</th><th>Silver 1 kg</th></tr>
<tr><td>30/Nov/2026</td><td>Rs. 13092.00</td><td>Rs. 12000.00</td><td>Rs. 182000.00</td></tr>
<tr><td>29/Nov/2026</td><td>Rs. 13048.00</td><td>Rs. 11960.00</td><td>Rs. 181000.00</td></tr></table>
"""


class GoldParser(unittest.TestCase):
    def test_goodreturns_layout(self):
        t = c.html_to_text(GOODRETURNS_LIKE)
        self.assertEqual(c.parse_gold(t, expected_24k=12500), (12000.0, 13092.0))

    def test_goodreturns_without_spot_anchor(self):
        t = c.html_to_text(GOODRETURNS_LIKE)
        self.assertEqual(c.parse_gold(t, expected_24k=None), (12000.0, 13092.0))

    def test_livechennai_table_layout(self):
        # Column headers precede both values, so the 24/22 ratio check picks the pair.
        t = c.html_to_text(LIVECHENNAI_LIKE)
        self.assertEqual(c.parse_gold(t, expected_24k=12500), (12000.0, 13092.0))

    def test_garbage_page_returns_none(self):
        self.assertIsNone(c.parse_gold("Access denied. ₹ 500 offer on 22 carat coins", 12500))

    def test_script_contents_ignored(self):
        self.assertNotIn("99,999", c.html_to_text(GOODRETURNS_LIKE))


class SilverParser(unittest.TestCase):
    def test_per_gram(self):
        t = c.html_to_text(GOODRETURNS_LIKE)
        self.assertEqual(c.parse_silver(t, expected_g=170), 182.0)

    def test_per_kg_converted(self):
        t = c.html_to_text(LIVECHENNAI_LIKE)
        self.assertEqual(c.parse_silver(t, expected_g=170), 182.0)


class Tagging(unittest.TestCase):
    def test_metro_area(self):
        cats, areas = c.tag_development("CMRL Phase 2: Porur–Vadapalani metro stretch trial run next month")
        self.assertIn("Metro & rail", cats)
        self.assertEqual(areas, ["Porur", "Vadapalani"])

    def test_mall_and_housing(self):
        cats, areas = c.tag_development("New mall and 600-unit apartment project announced on OMR near Sholinganallur")
        self.assertIn("Malls & retail", cats)
        self.assertIn("Housing & real estate", cats)
        self.assertEqual(areas, ["OMR", "Sholinganallur"])

    def test_other(self):
        self.assertEqual(c.tag_development("Chennai weather update")[0], ["Other"])


class Maths(unittest.TestCase):
    def test_yoy(self):
        s = [{"date": "2025-01-01", "value": 100.0}, {"date": "2026-01-01", "value": 103.0}]
        self.assertEqual(c.yoy(s), [{"date": "2026-01-01", "value": 3.0}])

    def test_dedupe(self):
        seen = set()
        items = [{"title": "Gold hits record!"}, {"title": "Gold hits record"}, {"title": "Other"}]
        self.assertEqual(len(c.dedupe(items, seen, 10)), 2)


if __name__ == "__main__":
    unittest.main()
