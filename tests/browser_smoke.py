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
                browser.close()
                print("Browser journey passed")
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
