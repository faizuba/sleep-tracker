"""Checks on the colors in static/theme.css. Run: python -m unittest discover tests"""
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"
PAGES = ["index.html", "checkin.html"]


def read_colors(selector: str) -> dict:
    """The --name: value pairs in one block of theme.css."""
    css = re.sub(r"/\*.*?\*/", "", (STATIC / "theme.css").read_text(encoding="utf-8"), flags=re.S)
    block = css.split(selector + " {", 1)[1].split("}", 1)[0]
    return dict(re.findall(r"(--[\w-]+):\s*([^;]+);", block))


def luminance(hex_color: str) -> float:
    """How bright a color looks, from 0 (black) to 1 (white). Formula from WCAG 2."""
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


LIGHT = read_colors(":root")
DARK = read_colors(':root[data-theme="dark"]')


class ThemeTests(unittest.TestCase):
    def test_contrast_formula(self):
        self.assertAlmostEqual(contrast("#000000", "#ffffff"), 21)
        self.assertAlmostEqual(contrast("#777777", "#ffffff"), 4.48, places=2)

    def test_both_themes_define_the_same_colors(self):
        self.assertEqual(set(LIGHT), set(DARK))

    def test_every_color_a_page_uses_exists(self):
        for page in PAGES:
            html = (STATIC / page).read_text(encoding="utf-8")
            used = set(re.findall(r"var\((--[\w-]+)\)", html)) - {"--radius"}
            self.assertLessEqual(used, set(LIGHT), page)

    def test_dark_text_is_readable(self):
        surfaces = ["--bg", "--white", "--soft"]
        pairs = [(text, bg) for text in ("--text", "--muted", "--primary", "--green", "--red") for bg in surfaces]
        pairs += [("--on-primary", "--primary"), ("--on-primary", "--primary-d"),
                  ("--primary", "--tint"), ("--primary", "--tint-2"), ("--primary", "--tint-3"), ("--text", "--tint"),
                  ("--green", "--good-bg"), ("--red", "--bad-bg")]
        pairs += [(f"--{kind}-text", f"--{kind}-bg") for kind in ("good", "warn", "mid", "bad")]
        for text, bg in pairs:
            with self.subTest(text=text, background=bg):
                self.assertGreaterEqual(contrast(DARK[text], DARK[bg]), 4.5)

    def test_pages_load_the_theme_before_drawing(self):
        # theme.js must run in <head>, and not deferred, or a dark page flashes white first.
        for page in PAGES:
            head = (STATIC / page).read_text(encoding="utf-8").split("</head>")[0]
            self.assertIn('<link rel="stylesheet" href="/static/theme.css" />', head, page)
            self.assertIn('<script src="/static/theme.js"></script>', head, page)


if __name__ == "__main__":
    unittest.main()
