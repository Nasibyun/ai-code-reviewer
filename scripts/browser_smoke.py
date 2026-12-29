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
    expect(score).to_have_text("0")
    expect(page.locator(".ring small")).to_have_text("flags")
    click("Export results")
    with page.expect_download() as dl:
        click("Markdown report")
    markdown = dl.value.path().read_text()
    assert "0 flags" in markdown and "100/100" not in markdown
    click("History")
    expect(page.locator(".record").first).to_contain_text("0 flags")
    page.locator(".record").first.click()
    expect(score).to_have_text("0")
    expect(page.locator(".ring small")).to_have_text("flags")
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
    # Mock the two remote responses separately. No real model or key is used.
    calls = []

    def config(route):
        data = route.fetch().json()
        data["ai"] = True
        route.fulfill(json=data)

    def review(route):
        payload = route.request.post_data_json
        if not payload["ai"]:
            return route.continue_()
        payload["ai"] = False
        local = route.fetch(post_data=payload).json()
        local.update(
            engine="hybrid",
            aiStatus="complete",
            summary="The answer counter is unused.",
            complexity="O(n) time and space.",
        )
        route.fulfill(json=local)

    def solution(route):
        payload = route.request.post_data_json
        calls.append(payload)
        route.fulfill(
            json={
                "code": cpp.replace("sum++;", "ans++;").replace(
                    "return sum;", "return ans;"
                ),
                "explanation": "Count new lights separately so the prefix sum tracks only existing coverage.",
                "time": "O(n) for two passes",
                "space": "O(n) for the difference array",
                "test": "For [0, 0, 0, 0], expect 2 extra lights.",
            }
        )

    page.route("**/api/config", config)
    page.route("**/api/review", review)
    page.route("**/api/solution", solution)
    page.set_viewport_size({"width": 1440, "height": 930})
    page.reload(wait_until="networkidle")
    click("New file")
    page.locator(".cm-content").fill(cpp)
    click("Review settings")
    page.get_by_label("Include Gemini review").check()
    click("Done")
    click("Add problem")
    page.locator(".problem").fill("Count additional lights.")
    click("Save problem")
    page.keyboard.press("Control+Enter")
    expect(page.get_by_text("Show better solution")).to_be_visible()
    assert not calls
    click("Show better solution")
    expect(page.locator(".solutionCard")).to_be_visible()
    assert len(calls) == 1 and calls[0]["problem"] == "Count additional lights."
    assert "answer counter" in calls[0]["review"] and calls[0]["language"] == "cpp"
    expect(page.locator(".solutionCode")).to_contain_text("return ans;")
    expect(page.locator(".source .cm-content")).to_contain_text("return sum;")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    click("Copy suggested code")
    expect(page.locator(".solutionCard")).to_contain_text("Copied")
    assert "return ans;" in page.evaluate("navigator.clipboard.readText()")
    click("Export results")
    with page.expect_download() as dl:
        click("Download solution")
    assert dl.value.suggested_filename.endswith(".cpp")
    assert dl.value.path().read_text() == page.evaluate(
        "navigator.clipboard.readText()"
    )
    click("Metrics")
    page.get_by_role("button", name="Findings").first.click()
    expect(page.locator(".solutionCard")).to_be_visible()
    assert len(calls) == 1
    for width in (1440, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        expect(page.locator(".solutionCard")).to_be_visible()
        assert page.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        )
        if os.getenv("SCREEN_DIR"):
            page.locator(".solutionCard").screenshot(
                path=os.environ["SCREEN_DIR"] + "/solution" + str(width) + ".png"
            )
    click("Open in new tab")
    expect(page.locator(".source .cm-content")).to_contain_text("return ans;")
    expect(page.locator(".originCard")).to_contain_text("Test to try")
    click("Compare changes")
    expect(page.locator(".patch")).to_contain_text("return ans;")
    page.get_by_role("button", name="Findings").first.click()
    click("Back to original")
    expect(page.locator(".source .cm-content")).to_contain_text("return sum;")
    page.locator(".source .cm-content").fill("int answer = 1;")
    expect(page.locator(".solutionCard")).to_have_count(0)
    # Format the actual compact reply, then verify editor, copy and source separation.
    compact = (
        (Path(__file__).resolve().parents[1] / "tests/fixtures/compact_product.txt")
        .read_text()
        .strip()
    )
    click("New file")
    page.locator(".source .cm-content").fill(compact)
    page.locator("select").select_option("cpp")
    click("Format code")
    expect(page.locator(".originCard")).to_contain_text("Formatted copy")
    click("Copy code")
    expect(page.get_by_text("Copied source to clipboard.")).to_be_visible()
    formatted = page.evaluate("navigator.clipboard.readText()")
    assert len(formatted.splitlines()) >= 20
    assert "return max(max1 * max2, min1 * min2);" in formatted
    click("Back to original")
    expect(page.locator(".source .foot")).to_contain_text("1 line")
    page.keyboard.press("Control+Enter")
    click("Show better solution")
    expect(page.locator("#goal")).to_be_visible()
    expect(page.get_by_role("button", name="Generate solution")).to_be_disabled()
    assert len(calls) == 1
    click("Cancel")
    # The cloud review may time out while local checks have no findings.
    # An explicit solution request must remain possible and survive navigation.
    page.set_viewport_size({"width": 1440, "height": 920})
    held = []

    def fallback(route):
        payload = route.request.post_data_json
        if not payload["ai"]:
            return route.continue_()
        payload["ai"] = False
        local = route.fetch(post_data=payload).json()
        route.fulfill(
            json={**local, "aiStatus": "timeout", "notice": "Gemini timed out."}
        )

    def hold(route):
        held.append(route)

    page.route("**/api/review", fallback)
    page.route("**/api/solution", hold)
    page.locator("input[type=file]").set_input_files(
        {
            "name": "twice.py",
            "mimeType": "text/plain",
            "buffer": b"def twice(x): return x+1",
        }
    )
    expect(page.locator(".file.active")).to_contain_text("twice.py")
    page.keyboard.press("Control+Enter")
    expect(page.get_by_text("Retry review")).to_be_visible()
    expect(page.get_by_text("Show better solution")).to_be_visible()
    assert not held
    click("Show better solution")
    page.locator("#goal").fill("Double x.")
    click("Generate solution")
    expect(page.get_by_text("Generating solution…")).to_be_visible()
    click("Metrics")
    assert len(held) == 1
    body = held[0].request.post_data_json
    assert body["problem"] == "Double x." and "local checks" in body["review"]
    answer = {
        "code": "def twice(x): return 2*x",
        "time": "O(1)",
        "space": "O(1)",
        "test": "Input 4 should give 8.",
        "explanation": "Multiply by two.",
    }
    held[0].fulfill(
        json={**answer, "code": "", "explanation": "Please supply an example."}
    )
    page.get_by_role("button", name="Findings").first.click()
    expect(page.locator(".askSolution [role=alert]")).to_contain_text(
        "Please supply an example."
    )
    click("Edit goal")
    expect(page.locator("#goal")).to_have_value("Double x.")
    page.locator("#goal").fill("Double x. For 4, expect 8.")
    click("Generate solution")
    click("Changes")
    held[1].fulfill(json={**answer, "code": body["code"]})
    page.get_by_role("button", name="Findings").first.click()
    click("Retry solution")
    expect(page.get_by_text("Generating solution…")).to_be_visible()
    click("orders.py")
    assert held[2].request.post_data_json["problem"] == "Double x. For 4, expect 8."
    held[2].fulfill(json=answer)
    expect(page.locator(".solutionCard")).to_have_count(0)
    click("twice.py")
    expect(page.locator(".solutionCode")).to_contain_text("return 2*x")
    expect(page.locator(".source .cm-content")).to_contain_text("return x+1")
    assert len(held) == 3
    page.keyboard.press("Control+Enter")
    expect(page.get_by_text("Retry review")).to_be_visible()
    expect(page.locator(".solutionCode")).to_contain_text("return 2*x")
    assert len(held) == 3
    # A stale result must never apply to a new edit.
    page.locator(".source .cm-content").fill("def twice(x): return x+2")
    page.keyboard.press("Control+Enter")
    expect(page.get_by_text("Retry review")).to_be_visible()
    click("Show better solution")
    expect(page.get_by_text("Generating solution…")).to_be_visible()
    click("Cancel")
    held[3].fulfill(json=answer)
    expect(page.get_by_text("Show better solution")).to_be_visible()
    click("Show better solution")
    expect(page.get_by_text("Generating solution…")).to_be_visible()
    page.locator(".source .cm-content").fill("def twice(x): return x+3")
    expect(page.get_by_text("Review your changes")).to_be_visible()
    held[4].fulfill(json=answer)
    expect(page.locator(".solutionCard")).to_have_count(0)
    click("Review settings")
    page.get_by_label("Include Gemini review").uncheck()
    click("Done")
    page.keyboard.press("Control+Enter")
    expect(page.get_by_text("Enable Gemini for solutions")).to_be_visible()
    assert len(held) == 5
    assert not errors, errors
    browser.close()
    print("Browser workflow passed.")
