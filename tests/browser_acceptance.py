"""Browser acceptance for the React/Vite client only."""
import json, os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
URL = os.environ.get("HARNESS_TEST_URL", "http://127.0.0.1:8770")
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=str(ROOT / ".venv/browser/chrome-win64/chrome.exe"), headless=True
    )
    try:
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL)
        expect(page.get_by_role("heading", name="智能问数")).to_be_visible()
        expect(page.get_by_role("tab", name="智能问数")).to_be_visible()
        expect(page.locator("#nl-question")).to_be_visible()
        expect(page.locator("#sql-editor")).not_to_be_visible()
        page.locator("#nl-question").fill("韩国 蜡笔小新 12月的收入")
        page.locator("#chat-send").click()
        expect(page.get_by_text("crayon_shinchan · kr · payment · thinkingdata", exact=True)).to_be_visible(timeout=30000)
        page.get_by_role("tab", name="SQL 工作台", exact=True).click()
        expect(page.locator("#sql-editor")).to_be_visible()
        expect(page.locator("#nl-question")).not_to_be_visible()
        page.get_by_role("tab", name="智能问数", exact=True).click()
        expect(page.locator("#nl-question")).to_be_visible()
        expect(page.locator("#sql-editor")).not_to_be_visible()
        assert not errors, errors
        report = {"ok": True, "react_only": True, "nl_default": True,
                  "nl_route_visible": True, "sql_mode_isolated": True,
                  "javascript_errors": errors}
        report_path = ROOT / "verification/ui-acceptance.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, ensure_ascii=False))
    finally:
        browser.close()
