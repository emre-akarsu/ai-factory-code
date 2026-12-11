#!/usr/bin/env python3
"""Check the app's UI in a real phone-sized browser window, and walk its main flows.

  check_ui.py --url http://127.0.0.1:8200/ --scheme light --flows --shot /tmp/pack.png
  check_ui.py --static apps/pack-review/dist/index.html

Needs Playwright and Chrome for the browser checks. The static checks need neither.
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lib import uiux  # noqa: E402

RULES = json.loads((ROOT / "catalog" / "uiux.json").read_text())


def report(scope, results):
    bad = 0
    for rule, r in results.items():
        bad += not r["ok"]
        print(f"ui={scope} rule={rule} status={'pass' if r['ok'] else 'fail'} {r.get('detail', '')}".rstrip())
    return bad


def flows(page, check):
    page.goto(page.url.split("#")[0] + "#pack")
    page.evaluate("localStorage.clear()")
    page.reload()
    first = page.locator(".step >> nth=0")
    first.locator("button >> nth=0").click()
    check("step_opens", first.locator(".detail").is_visible())
    first.get_by_role("button", name="Approve", exact=True).click()
    check("approve_updates_ring", page.locator("#ring-n").text_content() == "1" and page.locator("#tab-pack").text_content().startswith("1/"))
    check("approved_pill_shown", page.locator(".step >> nth=0").locator(".pill").first.text_content() == "Approved")
    second = page.locator(".step >> nth=1")
    second.locator("button >> nth=0").click()
    second.get_by_role("button", name="Raise a query").click()
    second.get_by_role("button", name="Save query").click()
    check("empty_query_refused", "first" in (second.locator(".err").text_content() or ""))
    page.locator(".step >> nth=1").locator("textarea").fill("Which invoice is the right one?")
    page.locator(".step >> nth=1").get_by_role("button", name="Save query").click()
    check("query_saved", page.locator("#n-queried").text_content() == "1" and page.locator("#pack-status").text_content() == "Queries open")
    page.reload()
    check("decisions_survive_reload", page.locator("#ring-n").text_content() == "1" and page.locator("#n-queried").text_content() == "1")
    model = page.locator(".step.model >> nth=0")
    model.locator("button >> nth=0").click()
    check("nothing_to_approve_without_a_model", model.get_by_role("button", name="Nothing to approve yet").is_disabled())
    page.locator(".step >> nth=1").locator("button >> nth=0").click()
    page.locator(".step >> nth=1").get_by_role("button", name="Undo").click()
    check("undo_clears_query", page.locator("#n-queried").text_content() == "0")
    page.locator(".tabs a[data-view=evidence]").click()
    page.locator("#view-evidence").wait_for(state="visible")
    check("evidence_view_shows", page.locator("#view-evidence").is_visible() and not page.locator("#view-pack").is_visible())
    check("evidence_cards_listed", page.locator("#found .card").count() == page.evaluate("JSON.parse(document.getElementById('pack-data').textContent).found.length"))
    page.locator(".tabs a[data-view=limits]").click()
    page.locator("#view-limits").wait_for(state="visible")
    check("limits_view_shows", page.locator("#view-limits").is_visible() and page.locator("#refusals .card").count() == 5)
    page.go_back()
    page.locator("#view-evidence").wait_for(state="visible")
    check("back_button_returns", page.locator("#view-evidence").is_visible())
    page.locator(".tabs a[data-view=pack]").click()
    page.locator("#view-pack").wait_for(state="visible")
    page.locator("#stages button >> nth=3").click()
    page.wait_for_timeout(700)
    check("stage_chip_scrolls", page.evaluate("document.getElementById('stage-3').getBoundingClientRect().top < window.innerHeight"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--static")
    parser.add_argument("--url")
    parser.add_argument("--scheme", default="light", choices=["light", "dark"])
    parser.add_argument("--flows", action="store_true")
    parser.add_argument("--shot")
    args = parser.parse_args()
    bad = 0
    if args.static:
        found = uiux.static(pathlib.Path(args.static).read_text(), RULES)
        bad += report("static", {f["rule"]: f for f in found})
    if args.url:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            context = browser.new_context(viewport=RULES["viewport"], color_scheme=args.scheme, device_scale_factor=2,
                                          is_mobile=True, has_touch=True)
            page = context.new_page()
            errors = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            for route in ("pack", "evidence", "limits"):
                page.goto(args.url.split("#")[0] + "#" + route)
                page.wait_for_load_state("networkidle")
                if route == "pack":
                    page.locator(".step >> nth=0").locator("button >> nth=0").click()
                    page.locator(".step >> nth=0").get_by_role("button", name="Raise a query").click()
                results = page.evaluate(uiux.BROWSER_JS, RULES)
                bad += report(f"{args.scheme}/{route}", {k: v for k, v in results.items() if k in RULES["browser_rules"]})
                if args.shot and route == "pack":
                    page.goto(args.url.split("#")[0] + "#pack")
                    page.reload()
                    page.screenshot(path=args.shot, full_page=False)
            if args.flows:
                results = {}
                flows(page, lambda rule, ok: results.__setitem__(rule, {"ok": bool(ok)}))
                bad += report(f"{args.scheme}/flows", results)
            real = [e for e in errors if "fonts.g" not in e and "ERR_" not in e]
            bad += report(f"{args.scheme}/console", {"no_console_errors": {"ok": not real, "detail": f"errors={len(real)}" + (f" first={real[0][:80]}" if real else "")}})
            browser.close()
    print(f"ui_checks status={'pass' if not bad else 'fail'} failed={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
