"""Optional local browser smoke check. Run with Python that has Playwright and Chrome."""
import os
import tempfile
import threading
import sys
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as data:
        os.environ["PAYPROOF_DATA_DIR"] = data
        os.environ["PAYPROOF_DEMO"] = "1"
        from backend.app import app
        config = uvicorn.Config(app, host="127.0.0.1", port=8767, log_level="error")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe")
                page = browser.new_page()
                page.goto("http://127.0.0.1:8767", wait_until="networkidle", timeout=15000)
                page.get_by_role("button", name="Student", exact=True).click()
                page.get_by_role("button", name="Changed recipient").click()
                page.get_by_role("button", name="Verify request").click()
                page.get_by_role("heading", name="Payment recipient mismatch").wait_for(timeout=10000)
                assert "winter@northbrldge.demo" in page.locator("main").inner_text()
                assert page.get_by_role("link", name="Download report").count() == 1
                page.get_by_role("button", name="Sign out").click()
                page.get_by_role("button", name="Institution admin").click()
                form = page.locator("#noticeform")
                form.locator('[name="id"]').fill("TEST-26")
                form.locator('[name="category"]').fill("Winter equipment fee")
                form.locator('[name="amount"]').fill("1250")
                form.locator('[name="recipient"]').fill("equipment@northbridge.demo")
                form.locator('[name="issued"]').fill("2026-12-01")
                form.locator('[name="deadline"]').fill("2026-12-31")
                form.locator('[name="change"]').fill("Initial equipment notice")
                form.get_by_role("button", name="Register draft").click()
                page.get_by_text("TEST-26", exact=False).first.wait_for(timeout=10000)
                page.get_by_role("button", name="Sign out").click()
                page.get_by_role("button", name="Verifier", exact=True).click()
                page.locator('[data-id="TEST-26"][data-decision="approve"]').click()
                page.get_by_role("link", name="Trust Timeline").click()
                page.get_by_text("TEST-26", exact=False).first.wait_for(timeout=10000)
                assert "TEST-26" in page.locator("main").inner_text()
                browser.close()
                print("Student and administrator browser journeys passed")
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
