# -*- coding: utf-8 -*-
"""اسکرین‌شات صفحهٔ ورود v1.13.0 — دسکتاپ + موبایل + جریان rose1234."""
import sys

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3010/app"
OUT = "/home/z/my-project/download"


def shot(page, path):
    page.screenshot(path=path, full_page=False)
    print("saved:", path)


def main() -> int:
    import os

    exe = "/home/z/.cache/ms-playwright/chromium-1200/chrome-linux64/chrome"
    with sync_playwright() as p:
        launch_kwargs = {"args": ["--no-sandbox"]}
        if os.path.exists(exe):
            launch_kwargs["executable_path"] = exe
        browser = p.chromium.launch(**launch_kwargs)

        # ── دسکتاپ ──
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        page.goto(BASE + "/login")
        page.wait_for_load_state("networkidle")
        shot(page, f"{OUT}/v1130-login-desktop.png")

        # ورود با کد ملی و rose1234 → باید به تغییر رمز برود
        page.fill("input[name='username']", "2755629169")
        page.fill("input[name='password']", "rose1234")
        page.click("button[type=submit]")
        page.wait_for_load_state("networkidle")
        print("url after login:", page.url)
        shot(page, f"{OUT}/v1130-change-password.png")

        # تغییر رمز → ورود به سامانه
        if "change-password" in page.url:
            page.fill("input[name='current_password']", "rose1234")
            page.fill("input[name='new_password']", "Rose#2026x")
            page.fill("input[name='new_password2']", "Rose#2026x")
            page.click("button[type=submit]")
            page.wait_for_load_state("networkidle")
            print("url after change:", page.url)
            shot(page, f"{OUT}/v1130-after-login-desktop.png")
            ctx.close()

        # ── موبایل ──
        ctx2 = browser.new_context(viewport={"width": 390, "height": 844})
        page2 = ctx2.new_page()
        page2.goto(BASE + "/login")
        page2.wait_for_load_state("networkidle")
        shot(page2, f"{OUT}/v1130-login-mobile.png")

        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
