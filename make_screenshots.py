#!/usr/bin/env python3
"""Regenerate the report screenshots used by the docs site and README.

Opens the dogfood report (reports/spectracer-report.html) in headless
Chromium and writes docs/report-{hero,pyramid,features,unconfigured,modules}.png.
The docs quote numbers from these shots (docs/index.html mock-up, alt texts,
docs/report.html prose), so after running this, re-check those too.

Prerequisites:
    uv run playwright install chromium
    uv run python run_local.py          # builds the report being shot

Usage:
    uv run python make_screenshots.py [output_dir]    # default: docs/
"""
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).parent
REPORT = REPO_ROOT / "reports" / "spectracer-report.html"
WIDTH = 1440


class Shooter:
    """Drives the client-rendered report (#client-only) and saves PNGs."""

    @staticmethod
    def route(page, url, route):
        page.goto(f"{url}#{route}")
        page.wait_for_timeout(500)

    @staticmethod
    def viewport(page, height):
        page.set_viewport_size({"width": WIDTH, "height": height})

    @staticmethod
    def scenario(page, url, term):
        """Filter Feature Breakdown to `term` and expand every row."""
        Shooter.route(page, url, "/features")
        page.fill(".tree-filter-input", term)
        page.wait_for_timeout(400)
        page.evaluate(
            "document.querySelectorAll('#feature-tree-root details')"
            ".forEach(d => d.open = true)"
        )
        page.wait_for_timeout(300)
        page.evaluate("window.scrollTo(0, 0)")

    @staticmethod
    def run(out_dir: Path) -> None:
        from playwright.sync_api import sync_playwright

        url = REPORT.as_uri()
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": WIDTH, "height": 960})

            Shooter.route(page, url, "/")
            page.screenshot(path=str(out_dir / "report-hero.png"), full_page=True)

            Shooter.viewport(page, 700)
            Shooter.route(page, url, "/pyramid")
            page.screenshot(path=str(out_dir / "report-pyramid.png"))

            Shooter.viewport(page, 960)
            Shooter.route(page, url, "/modules")
            page.screenshot(path=str(out_dir / "report-modules.png"), full_page=True)

            # FC-002: partially covered, shows an INTEGRATION MISSING chip.
            Shooter.viewport(page, 1180)
            Shooter.scenario(page, url, "FC-002")
            page.screenshot(path=str(out_dir / "report-features.png"))

            # FC-007: requires integration:parsers, which isn't a config key,
            # so it shows the orange UNCONFIGURED chip.
            Shooter.viewport(page, 1000)
            Shooter.scenario(page, url, "FC-007")
            page.screenshot(path=str(out_dir / "report-unconfigured.png"))

            browser.close()


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "docs"
    if not REPORT.exists():
        print(f"{REPORT} not found — run `uv run python run_local.py` first.",
              file=sys.stderr)
        return 1
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("playwright missing — run `uv sync --group dev` and "
              "`uv run playwright install chromium`.", file=sys.stderr)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    Shooter.run(out_dir)
    print(f"Wrote screenshots to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
