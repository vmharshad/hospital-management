"""Playwright fixtures: a real HTTP server on a random port plus headless Chromium."""

import threading

import pytest
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from hms import create_app


@pytest.fixture(scope="session")
def app_url(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("e2e") / "e2e.db"
    app = create_app({"TESTING": True, "DATABASE": str(db_file)})
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="session")
def chromium_browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(chromium_browser):
    context = chromium_browser.new_context()
    page = context.new_page()
    page.set_default_timeout(10_000)
    yield page
    context.close()
