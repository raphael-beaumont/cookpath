"""Browser smoke test. Install Playwright + Chromium first. Run from project root."""

import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tempfile import TemporaryDirectory

import uvicorn
from playwright.sync_api import sync_playwright

from app import app
from tools.portable import build


def check(page, url):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(90000)
    page.goto(url)
    page.wait_for_selector("#next")
    assert page.evaluate('document.querySelector("#photo").naturalWidth') > 0
    page.click("#openlab")
    count = page.evaluate("window.benchmark.search.length")
    assert page.locator(".inspect details").count() == count == 75
    if page.locator(".live button").count():
        page.click(".live button")
        page.wait_for_selector(".live .evidence")
        assert "Butter" in page.inner_text(".live .evidence")
    page.select_option('[aria-label="Search success threshold"]', "3")
    assert page.locator(".rankrow").count() == 3
    page.select_option('[aria-label="Search success threshold"]', "1")
    page.click(".smallbtn")
    assert page.locator(".inspect details").count() == page.evaluate(
        "window.benchmark.search.filter(x=>x.ranks.hybrid.titles[0]!==x.topic).length"
    )
    page.locator(".inspect summary").first.click()
    page.locator(".inspect .comparison").first.wait_for()
    page.click("[data-tab=assistant]")
    assert page.locator(".inspect details").count() == 72
    page.click("[data-tab=pipeline]")
    assert page.locator("details.sourceitem").count() == 26
    with page.expect_download() as download:
        page.click("#export")
    assert download.value.suggested_filename == "cookpath-results.json"
    page.click("#leave")
    page.click("#next")
    original = page.inner_text("#instruction")

    def send(q):
        page.fill("#question", q)
        page.press("#question", "Enter")

    send("I added 100 ml of water to the sauce instead of 30 ml")
    page.get_by_text("No", exact=True).click()
    page.wait_for_selector(".chips .primary")
    assert "70 ml extra" in page.inner_text("#messages")
    assert original == page.inner_text("#instruction")
    page.click(".chips .primary")
    assert "Spoon some" in page.inner_text("#instruction")
    page.reload()
    page.wait_for_selector("#undo")
    assert "Spoon some" in page.inner_text("#instruction")
    page.click("#undo")
    assert page.inner_text("#instruction") == original
    page.click("#clear")
    send("I poured in twice as much pasta water")
    page.get_by_text("Pasta pot", exact=True).click()
    page.wait_for_function(
        'document.querySelector("#messages").innerText.includes("30 ml")'
    )
    page.click("#ingredients")
    page.get_by_label("More servings").click()
    page.click("#detail .primary")
    page.wait_for_function(
        'document.querySelector("#facts").innerText.includes("2 servings")'
    )
    page.click("#next")
    assert "60 ml" in page.inner_text("#instruction")
    page.click("#recipes")
    page.locator("#detail .choice").filter(has_text="Banana porridge").click()
    page.wait_for_function(
        'document.querySelector("#name").textContent.includes("Banana")'
    )
    page.set_viewport_size({"width": 375, "height": 810})
    page.click("#next")
    send("My porridge is too thick")
    page.click(".chips .primary")
    assert "Loosen" in page.inner_text("#title")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.click("#next")
    page.click("#next")
    page.click("#next")
    assert page.inner_text("#title") == "Ready to eat"
    page.click("#reset")
    page.click("#detail .primary")
    page.wait_for_selector("text=Measure the oats")
    assert not errors, errors
    print("PASS", url)
    page.close()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        server = uvicorn.Server(uvicorn.Config(app, port=8767, log_level="warning"))
        threading.Thread(target=server.run, daemon=True).start()
        while not server.started:
            time.sleep(0.05)
        b = p.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        preview = Path(tmp) / "preview.html"
        build(preview)
        for url in ["http://127.0.0.1:8767", preview.as_uri()]:
            check(b.new_page(), url)
        b.close()
