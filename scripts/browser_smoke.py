"""Run against an already started CodeLens server with Playwright installed."""

import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console", lambda m: errors.append(m.text[:150]) if m.type == "error" else None
    )
    page.set_default_timeout(4000)
    page.goto(
        os.getenv("CODELENS_URL", "http://127.0.0.1:8000"), wait_until="networkidle"
    )

    def click(text):
        page.get_by_role("button", name=text, exact=True).first.click()

    score = page.locator(".ring strong")
    expect(score).to_have_text("78")
    click("Apply fix")
    expect(score).to_have_text("88")
    click("Changes")
    expect(page.locator(".inner h3")).to_have_text("1 resolved · 0 new")
    click("Export results")
    with page.expect_download() as dl:
        click("Unified diff")
    assert "+    if discounts is None:" in dl.value.path().read_text()
    click("Undo")
    expect(score).to_have_text("78")
    page.get_by_text("Bare except clause").first.click()
    assert "Ln 26" in page.locator(".source .foot").inner_text()
    click("Metrics")
    assert len(page.locator(".metric").all()) == 5
    click("validate.js")
    expect(page.locator(".finding")).to_have_count(4)
    click("inventory.cpp")
    expect(page.locator(".finding")).to_have_count(3)
    click("New file")
    page.locator("select").select_option("python")
    page.locator(".cm-content").fill("x = 1 / 0")
    page.keyboard.press("Control+Enter")
    expect(score).to_have_text("90")
    click("Export results")
    with page.expect_download() as dl:
        click("JSON report")
    assert json.loads(dl.value.path().read_text())["issues"][0]["rule"] == "GEN001"
    page.locator("input[type=file]").set_input_files(
        {"name": "test.ts", "mimeType": "text/plain", "buffer": b"const x = a == b;"}
    )
    page.get_by_text("Review code", exact=False).first.click()
    expect(score).to_have_text("95")
    click("Apply fix")
    expect(score).to_have_text("100")
    click("History")
    page.locator(".record").first.click()
    expect(score).to_have_text("100")
    click("Rule library")
    page.locator(".search input").fill("PY001")
    expect(page.locator("details")).to_have_count(1)
    click("Workspace")
    click("Switch theme")
    for width in (320, 390, 768, 1024, 1366):
        page.set_viewport_size({"width": width, "height": 800})
        page.wait_for_timeout(120)
        assert page.evaluate(
            "document.documentElement.scrollWidth<=window.innerWidth"
        ), width
    page.reload(wait_until="networkidle")
    expect(score).to_have_text("78")
    click("New file")
    cpp = (
        Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "coverage.cpp"
    ).read_text()
    page.locator(".cm-content").fill(cpp)
    expect(page.locator("select")).to_have_value("cpp")
    click("Add problem")
    page.locator("textarea.problem").fill(
        "Count the minimum additional lights. [0,0,0,0] should return 2."
    )
    click("Save problem")
    page.get_by_text("Review code", exact=False).first.click()
    expect(score).to_have_text("85")
    expect(page.locator(".finding")).to_have_count(2)
    expect(page.locator(".patch .plus")).to_have_count(2)
    click("Apply fix")
    expect(page.locator(".finding")).to_have_count(0)
    expect(page.locator(".cm-content")).to_contain_text("return ans;")
    click("Undo")
    expect(score).to_have_text("85")
    page.locator("select").select_option("python")
    page.get_by_text("Review code", exact=False).first.click()
    expect(page.locator(".ring small")).to_have_text("unscored")
    assert not errors, errors
    browser.close()
    print("Browser workflow passed.")
