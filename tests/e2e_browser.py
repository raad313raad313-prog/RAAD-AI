"""Real Chromium against a local server with the AI mocked. Run: python tests/e2e_browser.py"""
import os, sys, tempfile, threading, time
sys.path.insert(0, ".")
os.environ.update(DATABASE_URL="sqlite:///" + tempfile.mktemp(), JWT_SECRET_KEY="e2e-only-" + "x" * 40,
                  ADMIN_USER_IDS="1")
import uvicorn
from playwright.sync_api import sync_playwright
import app.main as main
from app import jobs


async def stream(messages, model):
    yield "mock reply"


async def answer(messages, model):
    return "mock result"

main.ask_ai_stream, jobs.ask_ai = stream, answer
server = uvicorn.Server(uvicorn.Config(main.app, port=8799, log_level="error"))
threading.Thread(target=server.run, daemon=True).start()
time.sleep(2)
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 380, "height": 800}, service_workers="block")
    errors, failed = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())

    def step(name, fn):
        try:
            fn()
            print("PASS", name)
        except Exception as exc:
            failed.append(name)
            print("FAIL", name, str(exc).split("\n")[0][:150])

    def register():
        page.goto("http://127.0.0.1:8799/")
        page.click("#switchAuth", timeout=4000)
        page.fill("#nameInput", "Test User")
        page.fill("#emailInput", "e2e@x.io")
        page.fill("#passwordInput", "password123")
        page.click("#authSubmit")
        page.locator("#input").wait_for(timeout=5000)

    def chat():
        page.fill("#input", "hello")
        page.click("#sendBtn", timeout=4000)
        page.get_by_text("mock reply").wait_for(timeout=5000)

    def agent_job():
        page.click("#raadTools", timeout=3000)
        page.fill("#tTask", "do it")
        page.click("[data-t=job]", timeout=3000)
        page.get_by_text("mock result").wait_for(timeout=8000)

    def language():
        page.reload()
        page.select_option("#raadLang", "en")
        page.wait_for_load_state()
        page.wait_for_function("document.documentElement.lang==='en'", timeout=5000)
        page.get_by_text("New chat").first.wait_for(state="attached", timeout=5000)
        print("placeholder:", page.get_attribute("#input", "placeholder"))
        assert page.evaluate("document.documentElement.dir") == "ltr"

    def theme():
        page.click("#raadTheme")
        assert page.evaluate("document.documentElement.dataset.theme") == "light"

    def no_overflow():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def admin():
        page.goto("http://127.0.0.1:8799/admin-panel")
        page.get_by_text("e2e@x.io").wait_for(timeout=5000)

    for name, fn in [("register", register), ("chat", chat), ("agent job", agent_job), ("language", language),
                     ("theme", theme), ("mobile width", no_overflow), ("admin panel", admin)]:
        step(name, fn)
    page.goto("http://127.0.0.1:8799/")
    page.screenshot(path="/tmp/ui.png")
    print("page errors:", errors[:5])
    browser.close()
server.should_exit = True
sys.exit(1 if failed or errors else 0)
