"""Local Chromium exercise for the public directory and Master Admin controls."""

import sqlite3
import os, time, sys, subprocess, shutil, urllib.request, tempfile, socket, json, secrets
from playwright.sync_api import sync_playwright, expect
from pathlib import Path

project = Path(__file__).resolve().parents[1]
temp = Path(tempfile.mkdtemp(prefix="q-services-"))
sock = socket.socket()
sock.bind(("127.0.0.1", 0))
port = sock.getsockname()[1]
sock.close()
base = "http://127.0.0.1:" + str(port)
env = {
    **os.environ,
    "Q6_APPROVED": "",
    "LEMMIQ_PREDICT_SCHEDULER_ENABLED": "false",
    "DATABASE_URL": "sqlite:///" + str(temp / "session.db"),
    "LEMMIQ_JWT_SECRET": secrets.token_hex(48),
    "LEMMIQ_LOCAL_MEDIA": "true",
    "ANTHROPIC_API_KEY": "",
    "OPENAI_API_KEY": "",
    "LIVEKIT_API_SECRET": "",
    "LIVEKIT_URL": "",
    "LIVEKIT_API_KEY": "",
    "FIREBASE_SERVICE_ACCOUNT_JSON": "",
    "FIREBASE_SERVICE_ACCOUNT_B64": "",
}
chrome_args = [
    "--no-sandbox",
    "--use-fake-device-for-media-stream",
    "--use-fake-ui-for-media-stream",
]
app = subprocess.Popen(
    [
        sys.executable,
        "-c",
        'import uvicorn;from app.main import app;app.router.on_startup[:] = [f for f in app.router.on_startup if f.__name__ != "_start_predict_scheduler"];uvicorn.run(app,host="127.0.0.1",port='
        + str(port)
        + ',log_level="warning")',
    ],
    cwd=project / "backend",
    env=env,
)
try:
    for _ in range(120):
        try:
            if urllib.request.urlopen(base + "/health", timeout=1).status == 200:
                break
        except OSError:
            time.sleep(0.15)
    else:
        raise RuntimeError("Local backend did not start")
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            executable_path=os.getenv("QA_CHROME") or None,
            args=chrome_args,
        )
        errors = []
        sent = []

        def click(page, id):
            page.locator("#" + id).click(timeout=5000)

        def fill(page, id, value):
            page.locator("#" + id).fill(value, timeout=5000)

        def screen(page, name):
            if os.environ.get("QA_SCREENS"):
                page.screenshot(
                    path=os.environ["QA_SCREENS"] + "/" + name + ".png", full_page=True
                )

        def agent(name, account=None, width=390):
            page = browser.new_page(
                viewport={"width": width, "height": 850}, service_workers="block"
            )
            page.set_default_timeout(6000)

            def route(req):
                url = req.request.url
                if url.startswith("https://127.0.0.1:17880/"):
                    return req.continue_()
                if url.startswith(base + "/"):
                    if req.request.post_data:
                        sent.append(req.request.post_data)
                    return req.continue_()
                if url.startswith("https://app.addy.io/"):
                    return req.fulfill(
                        status=200,
                        content_type="application/json",
                        headers={"Access-Control-Allow-Origin": base},
                        body=json.dumps(
                            {"data": {"id": "test", "email": "sample@relay.example"}}
                        ),
                    )
                return req.abort()

            page.route("**/*", route)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "console",
                lambda m: (
                    print("console", m.text[:215], flush=True)
                    if m.type == "error" and "Failed to load resource" not in m.text
                    else None
                ),
            )
            page.on("dialog", lambda d: d.accept())
            if not account:
                r = page.request.post(
                    base + "/register",
                    data={
                        "username": name,
                        "password": secrets.token_urlsafe(24),
                        "display_name": name,
                    },
                )
                assert r.ok, r.text()
                account = r.json()
            page.goto(base + "/health")
            page.evaluate(
                "x=>{localStorage.lemmiq_token=x.token;localStorage.lemmiq_user=JSON.stringify(x.user)}",
                account,
            )
            page.goto(base + "/web/shield/index.html")
            expect(page.locator("#key")).to_be_visible()
            return page, account

        path = base + "/web/life/index.html"
        public = browser.new_page(viewport={"width": 390, "height": 855})
        public.on("pageerror", lambda e: errors.append(str(e)))
        public.set_default_timeout(4500)
        public.goto(path)
        expect(public.locator(".hero")).to_contain_text("Coming soon")
        screen(public, "public")

        def action(page, key):
            page.locator('[data-do="' + key + '"]').first.click()

        seen = set()
        for i in range(4):
            action(public, "tab:" + str(i))
            rows = public.locator(".service")
            for n in range(rows.count()):
                row = rows.nth(n)
                seen.add(row.get_attribute("data-do"))
                expect(row).to_contain_text("Coming soon")
                row.click()
                expect(public.locator("#sheet")).to_contain_text("Coming soon")
                assert not public.locator("dialog input,dialog a").count()
                public.locator("#close").click()
        assert len(seen) == 15 and not public.locator("#menu [data-do=admin]").count()
        action(public, "tab:0")
        for width in (320, 360, 412, 762, 815, 1120):
            public.set_viewport_size(dict(width=width, height=878))
            assert public.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), width
        screen(public, "desktop")
        public.evaluate("localStorage.lemmiq_theme='dark'")
        public.reload()
        expect(public.locator(".hero")).to_be_visible()
        screen(public, "dark")
        print(
            "Public catalogue, all services, detail sheets, light and dark layouts passed.",
            flush=True,
        )
        member, m = agent("servicestest")
        owner, a = agent("adminservicestest")
        with sqlite3.connect(temp / "session.db") as conn:
            conn.execute(
                "insert into q_admin_roles(user_id,role,active,created_at) values(?,'MASTER_ADMIN',1,CURRENT_TIMESTAMP) on conflict(user_id) do update set role='MASTER_ADMIN',active=1",
                (a["user"]["id"],),
            )
        member.goto(base + "/web/")
        member.wait_for_timeout(980)
        member.evaluate("setView('more')")
        expect(member.locator("#lifeMore6")).to_be_visible()
        screen(member, "more6")
        click(member, "lifeMore6")
        expect(member.locator(".hero")).to_contain_text("Coming soon")
        assert not member.locator("#menu [data-do=admin]").count()
        owner.goto(base + "/web/")
        owner.wait_for_timeout(950)
        owner.evaluate("setView('q-admin')")
        menu = owner.locator("#v2124AdminMobileMenu")
        expect(menu).to_be_visible(timeout=9000)
        menu.select_option("settings")
        disclosure = owner.locator(
            '[data-v2124-admin-panel="settings"] details:has(#vaultAdmin501)'
        )
        expect(disclosure.locator(":scope > summary")).to_be_visible(timeout=10000)
        if disclosure.get_attribute("open") is None:
            disclosure.locator(":scope > summary").click()
        expect(owner.locator("#lifeAdmin6")).to_be_visible()
        click(owner, "lifeAdmin6")
        expect(owner.locator("[name=planner]")).to_be_visible()
        assert owner.locator("input[role=switch]:disabled").count() == 14
        assert owner.locator("input[role=switch]:checked").count() == 0
        owner.set_viewport_size(dict(width=980, height=965))
        screen(owner, "admin")

        def switch(on):
            owner.locator("[name=planner]").set_checked(on)
            owner.locator("[name=reason]").fill("Synthetic preview change")
            owner.locator("form[data-form=admin] [type=submit]").click()
            expect(owner.locator("#sheet")).to_contain_text("Trip planner")
            action(owner, "save")
            expect(owner.locator("#sheet")).not_to_be_visible()
            expect(owner.locator("#notice")).to_contain_text("V6 settings saved")

        switch(True)
        member.reload()
        expect(member.locator(".hero")).to_contain_text("Plan a trip")
        action(member, "travel")
        for k, v in dict(
            origin="Sydney",
            destination="Tokyo",
            depart="2027-06-06",
            back="2027-06-09",
            budget="4000",
        ).items():
            member.locator('[name="' + k + '"]').fill(v)
        screen(member, "planner")
        member.locator("form [type=submit]").click()
        expect(member.locator("#main")).to_contain_text("Culture itinerary")
        expect(member.locator("#main")).to_contain_text("$4,000.00 AUD")
        screen(member, "trip")
        switch(False)
        member.reload()
        expect(member.locator(".hero")).to_contain_text("Coming soon")
        action(member, "activity")
        member.locator(".cards button").first.click()
        action(member, "delete")
        action(member, "remove")
        expect(member.locator("h1")).to_contain_text("My activity")
        assert not member.locator(".cards button").count()
        # Exercise native message handoff using a synthetic browser MessageEvent.
        member.goto(path + "?native=1")
        member.evaluate(
            "t=>window.dispatchEvent(new MessageEvent('message',{data:'LEMMIQ6:'+t,source:null}))",
            m["token"],
        )
        expect(member.locator("[data-do=activity]")).to_be_visible()
        assert not errors, errors
        print(
            "Master Admin menu, switch on/off, trip planner, save/delete and native message handoff passed.",
            flush=True,
        )
        browser.close()
finally:
    app.terminate()
    app.wait(timeout=8)
    shutil.rmtree(temp, ignore_errors=True)
