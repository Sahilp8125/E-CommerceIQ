"""Run against the seeded local demo: python tests/browser_review.py."""

from getpass import getpass
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
URL = os.getenv("COMMERCEIQ_BROWSER_URL", "http://127.0.0.1:5000")
SCREENSHOTS = ROOT / "docs" / "screenshots"


def sign_in(page, credentials):
    page.goto(URL + "/login", wait_until="domcontentloaded")
    page.get_by_label("Email or username").fill(credentials["email"])
    page.get_by_label("Password", exact=True).fill(credentials["password"])
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Executive Dashboard", exact=True)).to_be_visible()
    expect(page.locator("#kpi-grid .kpi-card").first).to_be_visible(timeout=20000)


def save(page, filename, dimensions="1366x768"):
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(240)
    width = page.evaluate("({actual:document.documentElement.scrollWidth, expected:innerWidth})")
    assert width["actual"] <= width["expected"] + 1, (filename, width)
    directory = SCREENSHOTS / dimensions
    directory.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=directory / (filename + ".png"), animations="disabled")


def browser_review():
    admin = os.getenv("COMMERCEIQ_BROWSER_ADMIN_PASSWORD") or getpass("Demo Super Admin password: ")
    analyst_password = os.getenv("COMMERCEIQ_BROWSER_ANALYST_PASSWORD") or admin
    credentials = {
        "super_admin": {"email": "admin@commerceiq.test", "password": admin},
        "company_analyst": {"email": "analyst@commerceiq.test", "password": analyst_password},
    }
    errors = []
    requests_elsewhere = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(viewport={"width": 1366, "height": 768},
                                      device_scale_factor=1, accept_downloads=True)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: requests_elsewhere.append(urlsplit(request.url).netloc)
                if urlsplit(request.url).scheme in {"http", "https"}
                and urlsplit(request.url).netloc != urlsplit(URL).netloc else None)
        page.goto(URL + "/login", wait_until="networkidle")
        expect(page.get_by_role("heading", name="Sign in", exact=True)).to_be_visible()
        save(page, "01-login")
        sign_in(page, credentials["super_admin"])
        page.get_by_label("Active company").select_option(label="Amazon")
        expect(page.locator("#chart-grid .js-plotly-plot").first).to_be_visible(timeout=20000)
        save(page, "02-super-admin-dashboard")
        for width, height in ((1280, 720), (1440, 900), (2560, 1440)):
            page.set_viewport_size({"width": width, "height": height})
            assert page.evaluate("document.documentElement.scrollWidth") <= width
        page.set_viewport_size({"width": 1920, "height": 1080})
        save(page, "02-super-admin-dashboard", "1920x1080")
        page.get_by_role("button", name="All metrics").click()
        expect(page.locator(".kpi-card")).to_have_count(17)
        page.get_by_role("button", name="Fewer metrics").click()
        page.get_by_role("button", name="Toggle theme").click()
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
        save(page, "03-dark-mode", "1920x1080")
        page.get_by_role("button", name="Toggle theme").click()
        page.set_viewport_size({"width": 1366, "height": 768})
        page.get_by_label("From", exact=True).fill("2025-01-01")
        page.get_by_label("To", exact=True).fill("2025-01-31")
        with page.expect_response(lambda res: "/api/analytics/executive?" in res.url) as filtered:
            page.get_by_role("button", name="Apply filters").click()
        assert filtered.value.ok
        assert filtered.value.json()["metrics"]["orders"] > 0
        page.get_by_role("button", name="More filters").click()
        page.get_by_label("Region", exact=True).select_option(label="East")
        with page.expect_response(lambda res: "/api/analytics/executive?" in res.url) as regional:
            page.get_by_role("button", name="Apply filters").click()
        assert regional.value.ok
        assert 0 < regional.value.json()["metrics"]["orders"] < filtered.value.json()["metrics"]["orders"]
        page.get_by_role("button", name="Reset", exact=True).click()

        for route, heading, filename in [
            ("/admin/companies", "Company Management", "04-company-management"),
            ("/admin/users", "User Management", "05-user-management"),
            ("/data/import", "Upload Data", "06-excel-upload"),
        ]:
            page.goto(URL + route, wait_until="networkidle")
            expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
            save(page, filename)
        page.locator(".drop-zone").evaluate(r"""zone => {
            const files = new DataTransfer();
            files.items.add(new File(["Order ID,Sales\nO-1,100"], "drag-check.csv", {type:"text/csv"}));
            zone.dispatchEvent(new DragEvent("drop", {dataTransfer:files, bubbles:true, cancelable:true}));
        }""")
        expect(page.locator("[data-file-label]")).to_contain_text("drag-check.csv")
        page.locator("input[type=file]").set_input_files(ROOT / "sample_data" / "synthetic-sales.xlsx")
        page.get_by_role("button", name="Continue to mapping").click()
        expect(page.get_by_role("heading", name="Review import", exact=True)).to_be_visible(timeout=20000)
        expect(page.get_by_label("Worksheet")).to_have_value("Cleaned_data")
        page.get_by_role("button", name="Validate records").click()
        expect(page.get_by_role("heading", name="Validation summary", exact=True)).to_be_visible(timeout=20000)
        save(page, "07-import-validation")
        page.get_by_role("button", name="Confirm import").click()
        if "already imported" not in page.locator("main").inner_text():
            expect(page.get_by_role("heading", name="Import results", exact=True)).to_be_visible(timeout=20000)
            expect(page.locator("dd").get_by_text("3046", exact=True).first).to_be_visible()

        for key, filename in [
            ("sales", "08-sales-analytics"), ("purchases", "09-purchase-analytics"),
            ("profit", "10-profit-and-loss"), ("products", "11-product-analytics"),
        ]:
            page.goto(URL + "/analytics/" + key, wait_until="domcontentloaded")
            expect(page.locator("#chart-grid .js-plotly-plot").first).to_be_visible(timeout=20000)
            save(page, filename)
        page.goto(URL + "/analytics/regions", wait_until="domcontentloaded")
        map_chart = page.get_by_role("article").filter(has=page.get_by_role("heading", name="Country sales map"))
        expect(map_chart.locator(".geo .choroplethlayer path").first).to_be_visible(timeout=20000)
        page.goto(URL + "/comparison", wait_until="domcontentloaded")
        expect(page.locator("#comparison-charts .js-plotly-plot").first).to_be_visible(timeout=20000)
        save(page, "12-company-comparison")
        page.goto(URL + "/reports", wait_until="networkidle")
        save(page, "13-reports")
        for caption, suffix, signature in [("Excel", ".xlsx", b"PK"),
                                           ("CSV", ".csv", b"\xef\xbb\xbf"),
                                           ("PDF", ".pdf", b"%PDF")]:
            with page.expect_download() as received:
                page.get_by_role("button", name=caption).click()
            report = received.value
            assert report.suggested_filename.endswith(suffix)
            assert report.path().read_bytes().startswith(signature)
            if caption == "PDF":
                assert "Total sales" in PdfReader(report.path()).pages[0].extract_text()
        context.close()

        analyst_context = browser.new_context(viewport={"width": 1366, "height": 768}, device_scale_factor=1)
        analyst = analyst_context.new_page()
        analyst.on("pageerror", lambda error: errors.append(str(error)))
        sign_in(analyst, credentials["company_analyst"])
        expect(analyst.locator("#chart-grid .js-plotly-plot").first).to_be_visible(timeout=20000)
        expect(analyst.get_by_label("Active company").locator("option")).to_have_count(1)
        assert analyst_context.request.get(URL + "/api/analytics/executive?company_id=2").status == 403
        assert analyst_context.request.get(URL + "/api/comparison").status == 403
        assert analyst_context.request.get(URL + "/data/import?company_id=1").status == 403
        save(analyst, "14-company-analyst-dashboard")
        analyst.set_viewport_size({"width": 1920, "height": 1080})
        save(analyst, "14-company-analyst-dashboard", "1920x1080")
        browser.close()
    assert not errors, errors
    assert not requests_elsewhere, requests_elsewhere
    print("Browser review passed at 1366x768 and 1920x1080.")


if __name__ == "__main__":
    browser_review()
