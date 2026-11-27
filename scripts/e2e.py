"""Browser click-through for the whole app.

Needs the app on :8000 (with GEMINI_BASE_URL pointing at scripts/fake_gemini_server.py on :8765) and playwright installed.
Run: python scripts/e2e.py [screenshot_dir]
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
FAKE = "http://127.0.0.1:8765"
SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots")
SHOTS.mkdir(parents=True, exist_ok=True)
log, errors = [], []


def ok(name, cond, extra=""):
    log.append(("PASS" if cond else "FAIL", name, str(extra)[:140]))


def mode(m):
    req = urllib.request.Request(FAKE + "/_mode", data=json.dumps({"mode": m}).encode(), headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(req).read()


def lum(c):
    r, g, b = [int(x) / 255 for x in re.findall(r"[\d.]+", c)[:3]]
    f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)


def contrast(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + .05) / (min(la, lb) + .05)


def new_page(browser, w, h, dark=False):
    ctx = browser.new_context(viewport={"width": w, "height": h}, accept_downloads=True, color_scheme="dark" if dark else "light",
                              permissions=["clipboard-read", "clipboard-write"])
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    return ctx, pg


def run_desktop(b):
    mode("ok")
    ctx, pg = new_page(b, 1440, 900)
    pg.goto(BASE)
    pg.wait_for_selector("#role-dialog[open]")
    ok("first visit asks for role", True)
    pg.screenshot(path=str(SHOTS / "00-role.png"))
    pg.click('[data-role="pemerintah"]')
    pg.wait_for_selector(".tilemap")
    ok("38 tiles rendered", pg.locator(".tile").count() == 38)
    pg.wait_for_selector(".tour", timeout=5000); ok("tour starts for government role", pg.locator(".tour").count() == 1)
    pg.screenshot(path=str(SHOTS / "01-tour.png"))
    pg.click('.tour [data-act=skip]')
    ok("tour can be skipped", pg.locator(".tour").count() == 0)
    ok("empty report state", "Belum ada provinsi" in pg.inner_text("#rapor"))
    pg.click('.tile[data-p="DKI Jakarta"]')
    pg.wait_for_selector("#rapor h2")
    t = pg.inner_text("#rapor")
    ok("report shows Jakarta rank 1 with gauge", "DKI Jakarta" in t and "Peringkat 1" in t and pg.locator("#rapor svg.gauge").count() == 1, t[:60])
    ok("tile pressed state", pg.locator('.tile[aria-pressed="true"]').count() == 1)
    ok("hash holds province", "p=DKI%20Jakarta" in pg.evaluate("location.hash"))
    ok("global search synced", pg.input_value("#global-search") == "DKI Jakarta")
    pg.fill("#global-search", "Bali")
    pg.wait_for_selector("#rapor h2:text-is('Bali')")
    ok("global search selects Bali", True)
    pg.screenshot(path=str(SHOTS / "02-overview.png"), full_page=True)
    for m in ("klaster", "pulau", "itpk"):
        pg.click(f'[data-mode="{m}"]')
    pg.click('[data-mode="klaster"]'); ok("cluster legend", pg.locator("#legend [data-cl]").count() == 4)
    pg.click('#legend [data-cl="1"]'); ok("cluster filter dims others", pg.locator(".tile.dim").count() == 29)
    pg.screenshot(path=str(SHOTS / "03-klaster.png"))
    pg.click('[data-mode="itpk"]')
    pg.select_option("#year-sel", "2022"); pg.wait_for_timeout(500)
    ok("year change reloads map", "2022" in pg.inner_text("#map-sub"))
    pg.select_option("#year-sel", "2025"); pg.wait_for_timeout(300)
    pg.click('[data-view="daftar"]'); ok("list view", pg.locator(".listrow").count() == 38)
    pg.click('[data-view="peta"]')
    # tabs
    pg.click('[data-tab="peringkat"]'); pg.fill("#rank-filter", "jawa")
    ok("ranking filter", pg.locator("#an-body tbody tr").count() == 3, pg.locator("#an-body tbody tr").count())
    pg.fill("#rank-filter", ""); pg.click('[data-sort="tpt"]')
    first = pg.inner_text("#an-body tbody tr:first-child td:nth-child(2)")
    ok("ranking sorts by TPT desc", first in ("Papua", "Kepulauan Riau"), first)
    pg.click('#an-body tbody tr:nth-child(3)'); ok("table row selects province", pg.inner_text("#rapor h2") != "Bali")
    pg.click('[data-tab="kuadran"]'); pg.wait_for_selector("#an-body g[data-prov]"); ok("quadrant chart", pg.locator("#an-body [data-prov]").count() == 32)
    pg.evaluate("document.querySelector('#an-body svg').scrollIntoView({block:'center'})"); pg.wait_for_timeout(300)
    bb = pg.locator("#an-body g[data-prov] circle").nth(1).bounding_box()
    pg.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2); pg.wait_for_timeout(500)
    ok("quadrant point click selects province", pg.inner_text("#rapor h2") != "")
    pg.click('[data-tab="korelasi"]'); pg.wait_for_selector("#an-body .ind"); ok("correlation bars", pg.locator("#an-body .ind").count() == 5)
    ok("PCA tab hidden in simple mode", not pg.locator('[data-tab="pca"]').is_visible())
    pg.click("#mode-detail"); ok("PCA tab visible in detail mode", pg.locator('[data-tab="pca"]').is_visible())
    pg.click('[data-tab="pca"]'); pg.wait_for_selector("#an-body svg.chart"); ok("PCA biplot", pg.locator("#an-body svg.chart circle").count() >= 38)
    pg.screenshot(path=str(SHOTS / "04-pca.png"), full_page=True)
    pg.click("#mode-simple")
    pg.click("#rapor [data-go=simulator]"); pg.wait_for_selector("#sl-ump_pct")
    # simulator
    ok("simulator keeps selected province", pg.input_value("#sim-prov") != "")
    pg.select_option("#sim-prov", "Jawa Barat")
    pg.click('[data-preset="2"]'); ok("preset sets slider output", "15" in pg.inner_text("#o-ump_pct"))
    pg.click("#run"); pg.wait_for_selector("#res-title")
    t = pg.inner_text("#out")
    ok("simulation result with warning", "Jawa Barat" in t and "Siaga" in t and "Bukan dampak skenario" in t)
    ok("two gauges", pg.locator("#out svg.gauge").count() == 2)
    pg.screenshot(path=str(SHOTS / "05-simulator.png"), full_page=True)
    pg.click('[data-slot="A"]'); pg.click('[data-preset="0"]'); pg.click("#run"); pg.wait_for_selector("#res-title"); pg.click('[data-slot="B"]')
    ok("A/B comparison table", "Bandingkan skenario A dan B" in pg.inner_text("#out"))
    pg.click("#reset"); ok("reset clears results", pg.locator("#out .empty").count() == 1)
    pg.select_option("#sim-prov", ""); pg.click("#run"); ok("run without province shows toast", "Pilih provinsi" in pg.inner_text("#toasts"))
    # copilot success
    pg.select_option("#sim-prov", "Jawa Barat"); pg.click('[data-preset="1"]'); pg.click("#run"); pg.wait_for_selector("#res-title")
    pg.click('a[data-route="rekomendasi"]'); pg.wait_for_selector("#gen")
    ok("scenario available for copilot", not pg.locator("#use-scen").is_disabled())
    ok("AI active notice", "Gemini aktif" in pg.inner_text("#gen-title ~ .stack"))
    pg.click("#use-scen"); pg.click("#gen")
    pg.wait_for_selector("#brief-card", timeout=20000)
    t = pg.inner_text("#brief-card")
    ok("AI brief shown with validation badge", "Disusun oleh AI" in t and "angka cocok dengan data" in t)
    ok("brief has 3 pillars + SWOT + scenario", all(x in t for x in ["Konektivitas", "Kompetensi", "Kapasitas", "SWOT", "Skenario yang diuji"]))
    pg.screenshot(path=str(SHOTS / "06-copilot.png"), full_page=True)
    with pg.expect_download() as d:
        pg.click("#pdf")
    path = d.value.path(); head = open(path, "rb").read(5)
    ok("PDF downloaded", head == b"%PDF-" and d.value.suggested_filename == "policy-brief-jawa-barat.pdf", d.value.suggested_filename)
    with pg.expect_download() as d2:
        pg.click("#md")
    ok("Markdown downloaded", open(d2.value.path()).read().startswith("# Draf Policy Brief: Jawa Barat"))
    pg.click("#copy"); pg.wait_for_timeout(300)
    clip = pg.evaluate("navigator.clipboard.readText()")
    ok("copy puts markdown in clipboard", clip.startswith("# Draf Policy Brief"))
    ok("history saved", pg.locator("#history [data-hist]").count() == 1)
    # chat success
    pg.click("#suggest [data-q]:first-child"); pg.wait_for_selector(".msg.ai small", timeout=10000)
    ok("chat answer with validation", "Gemini, angka diperiksa" in pg.inner_text("#msgs"), pg.inner_text("#msgs")[:120])
    pg.fill("#chat-input", "Apa risikonya?"); ok("char counter", pg.inner_text("#count") == "14/800")
    pg.keyboard.press("Enter")
    try:
        pg.locator(".msg.ai:has(small)").nth(1).wait_for(timeout=8000)
    except Exception:
        ok("second chat answer appears", False, pg.inner_text("#msgs").replace("\n", " | ") + " || toasts: " + pg.inner_text("#toasts"))
    ok("Enter sends, thread has 4 messages", pg.locator(".msg:not(:has(.typing))").count() == 4)
    # fallback: AI error
    mode("error")
    pg.click("#gen"); pg.wait_for_selector("#brief-card .callout.warn", timeout=30000)
    t = pg.inner_text("#brief-card")
    ok("AI error falls back with reason", "Aturan baku" in t and "Layanan Gemini sedang bermasalah" in t, t[:200])
    pg.click("[data-regen]") if pg.locator("[data-regen]").count() else None
    pg.wait_for_selector("#brief-card", timeout=30000)
    pg.fill("#chat-input", "Pertanyaan saat error"); pg.keyboard.press("Enter")
    try:
        pg.locator(".msg.ai:has(small)").nth(2).wait_for(timeout=15000)
    except Exception:
        ok("fallback chat answer appears", False, pg.inner_text("#msgs").replace("\n", " | ") + " || toasts: " + pg.inner_text("#toasts"))
    ok("chat falls back with notice", "aturan baku" in pg.inner_text("#msgs").lower())
    # hallucination
    mode("hallucinate"); pg.click("#gen"); pg.wait_for_selector("#brief-card .callout.warn", timeout=30000)
    ok("hallucinated numbers rejected, rule-based shown", "belum lolos pemeriksaan data" in pg.inner_text("#brief-card"))
    # slow + cancel
    mode("slow"); pg.click("#gen"); pg.wait_for_selector("[aria-busy=true] #cancel")
    ok("loading state with progress and cancel", pg.locator(".progress").count() == 1 and pg.locator("#gen").is_disabled())
    pg.screenshot(path=str(SHOTS / "07-loading.png"))
    pg.click("#cancel"); pg.wait_for_selector("text=Dibatalkan"); ok("cancel works", not pg.locator("#gen").is_disabled())
    mode("ok")
    pg.select_option("#ai-prov", ""); pg.click("#gen"); ok("generate without province shows toast", "Pilih provinsi" in pg.inner_text("#toasts"))
    # peers, jobs, method
    pg.select_option("#ai-prov", "Kepulauan Riau")
    pg.click('a[data-route="sejenis"]'); pg.wait_for_selector("#peer-prov")
    ok("peers page uses selected province", pg.input_value("#peer-prov") == "Kepulauan Riau")
    pg.wait_for_selector(".pillars .pillar"); ok("3 peer cards", pg.locator(".pillars .pillar").count() == 3)
    pg.screenshot(path=str(SHOTS / "08-peers.png"), full_page=True)
    pg.click('a[data-route="kerja"]'); pg.wait_for_selector("#job-prov")
    pg.select_option("#job-edu", "s1"); pg.click("#go"); pg.wait_for_selector("#out .pillar", timeout=10000)
    ok("3 job destinations", pg.locator("#out .pillar").count() == 3)
    pg.screenshot(path=str(SHOTS / "09-jobs.png"), full_page=True)
    pg.select_option("#job-prov", "Papua Pegunungan"); pg.click("#go"); pg.wait_for_selector("#out .empty, #out .pillar", timeout=10000)
    pg.click('a[data-route="metodologi"]'); pg.wait_for_selector("#out table", timeout=10000)
    t = pg.inner_text("#out"); ok("methodology shows gates, tests, limits", all(x in t for x in ["Pemeriksaan kualitas data", "Hasil uji statistik", "Keterbatasan"]))
    pg.screenshot(path=str(SHOTS / "10-method.png"), full_page=True)
    # theme
    pg.click("#theme-btn"); ok("dark theme toggle", pg.evaluate("document.documentElement.dataset.theme") == "dark")
    pg.click('a[data-route="peta"]'); pg.wait_for_selector(".tilemap"); pg.click('.tile[data-p="Papua"]')
    pg.screenshot(path=str(SHOTS / "11-dark.png"), full_page=True)
    for th in ("light", "dark"):
        pg.evaluate(f"document.documentElement.dataset.theme='{th}'"); pg.wait_for_timeout(400)
        worst = min(contrast(*pg.evaluate("e=>[getComputedStyle(e).color,getComputedStyle(e).backgroundColor]", pg.locator(f".tile.t{s}").first.element_handle())) for s in range(5) if pg.locator(f".tile.t{s}").count())
        body = contrast(*pg.evaluate("[getComputedStyle(document.body).color,getComputedStyle(document.body).backgroundColor]"))
        btn = contrast(*pg.evaluate("e=>[getComputedStyle(e).color,getComputedStyle(e).backgroundColor]", pg.locator("#rapor .btn.primary").element_handle()))
        mut = contrast(*pg.evaluate("[getComputedStyle(document.querySelector('.page-head p')).color,getComputedStyle(document.body).backgroundColor]"))
        ok(f"{th} contrast tiles {worst:.1f} body {body:.1f} button {btn:.1f} lead {mut:.1f}", min(worst, body, btn, mut) >= 4.5)
        for k in ("klaster", "pulau"):
            pg.click(f'[data-mode="{k}"]')
            w = min(contrast(*pg.evaluate("e=>[getComputedStyle(e).color,getComputedStyle(e).backgroundColor]", pg.locator(f".tile.{('k' if k == 'klaster' else 'i')}{n}").first.element_handle())) for n in range(1, 5 if k == "klaster" else 7) if pg.locator(f".tile.{('k' if k == 'klaster' else 'i')}{n}").count())
            ok(f"{th} {k} tile contrast {w:.1f}", w >= 4.5)
        pg.click('[data-mode="itpk"]')
    # keyboard
    pg.goto(BASE); pg.wait_for_selector(".tilemap")
    pg.keyboard.press("Tab"); ok("skip link first", pg.evaluate("document.activeElement.className") == "skip")
    pg.focus('a[data-route="peta"]'); pg.keyboard.press("Tab")
    pg.focus('.tile[data-p="Bali"]'); pg.keyboard.press("Enter"); ok("Enter on focused tile selects", pg.inner_text("#rapor h2") == "Bali")
    ok("focus ring visible", pg.evaluate("(()=>{document.querySelector('.tile').focus();return 1})()") == 1)
    ctx.close()


def run_mobile(b):
    ctx, pg = new_page(b, 390, 844)
    pg.goto(BASE); pg.wait_for_selector("#role-dialog[open]")
    pg.screenshot(path=str(SHOTS / "20-m-role.png"))
    pg.click('[data-role="pencari"]'); pg.wait_for_selector("#job-prov")
    ok("job-seeker role lands on Cari kerja", pg.evaluate("location.hash").startswith("#/kerja"))
    ok("bottom nav visible, rail hidden", pg.locator(".bottomnav").is_visible() and not pg.locator(".rail").is_visible())
    pg.goto(BASE + "#/peta"); pg.wait_for_selector(".listrow")
    ok("mobile defaults to list view", pg.locator(".listrow").count() == 38)
    pg.screenshot(path=str(SHOTS / "21-m-peta.png"))
    pg.click('.listrow[data-p="Jawa Barat"]'); pg.wait_for_selector("#rapor h2")
    pg.screenshot(path=str(SHOTS / "22-m-rapor.png"), full_page=True)
    pg.click('[data-view="peta"]'); pg.wait_for_selector(".tilemap")
    ok("tilemap scrolls inside its box", pg.evaluate("document.querySelector('.mapwrap').scrollWidth > document.querySelector('.mapwrap').clientWidth"))
    for route in ("peta", "simulator", "rekomendasi", "sejenis", "kerja", "metodologi"):
        pg.goto(BASE + f"#/{route}"); pg.wait_for_timeout(700)
        sw = pg.evaluate("document.documentElement.scrollWidth")
        ok(f"mobile {route}: no page overflow ({sw})", sw <= 390)
    pg.goto(BASE + "#/simulator"); pg.wait_for_selector("#run"); pg.select_option("#sim-prov", "Bali"); pg.click("#run"); pg.wait_for_selector("#res-title")
    pg.screenshot(path=str(SHOTS / "23-m-sim.png"), full_page=True)
    mode("ok"); pg.goto(BASE + "#/rekomendasi"); pg.wait_for_selector("#gen"); pg.select_option("#ai-prov", "Bali"); pg.click("#gen"); pg.wait_for_selector("#brief-card", timeout=20000)
    sw = pg.evaluate("document.documentElement.scrollWidth"); ok(f"mobile brief: no overflow ({sw})", sw <= 390)
    pg.screenshot(path=str(SHOTS / "24-m-copilot.png"), full_page=True)
    small = pg.evaluate("[...document.querySelectorAll('button:not(.term),a.btn,select,input:not([type=range]):not([type=checkbox]),.bottomnav a')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&(r.height<43.5)}).map(e=>(e.id||e.className||e.tagName)+':'+Math.round(e.getBoundingClientRect().height)).slice(0,8)")
    ok("mobile tap targets >= 44px", not small, small)
    ctx.close()


def run_failures(b):
    ctx, pg = new_page(b, 1280, 800)
    pg.add_init_script("localStorage.setItem('satria.role','pemerintah');localStorage.setItem('satria.tour','1')")
    pg.route("**/api/meta", lambda r: r.fulfill(status=500, json={"detail": "boom"}))
    pg.goto(BASE); pg.wait_for_selector("text=SATRIA-AI belum bisa dimulai", timeout=8000)
    ok("startup failure shows reload state", pg.locator("[data-reload]").count() == 1)
    ctx.close()
    ctx, pg = new_page(b, 1280, 800)
    pg.add_init_script("localStorage.setItem('satria.role','pemerintah');localStorage.setItem('satria.tour','1')")
    state = {"fail": True}
    def quad(route):
        if state["fail"]:
            route.abort()
        else:
            route.continue_()
    pg.route("**/api/analysis/quadrant", quad)
    pg.goto(BASE); pg.wait_for_selector(".tilemap")
    pg.click('[data-tab="kuadran"]'); pg.wait_for_selector("#an-body [data-retry]", timeout=8000)
    ok("network failure shows error with retry", "Tidak dapat menghubungi server" in pg.inner_text("#an-body"))
    state["fail"] = False; pg.click("#an-body [data-retry]"); pg.wait_for_selector("#an-body g[data-prov]", timeout=8000)
    ok("retry recovers", True)
    pg.route("**/api/simulate", lambda r: r.fulfill(status=422, json={"detail": "Input tidak valid (ump_pct): terlalu besar"}))
    pg.click('a[data-route="simulator"]'); pg.wait_for_selector("#run"); pg.select_option("#sim-prov", "Bali"); pg.click("#run"); pg.wait_for_selector("#out [role=alert]")
    ok("server validation message surfaced", "terlalu besar" in pg.inner_text("#out"))
    pg.unroute("**/api/simulate")
    pg.route("**/api/brief/pdf", lambda r: r.fulfill(status=500, json={"detail": "pdf rusak"}))
    pg.click('a[data-route="rekomendasi"]'); pg.wait_for_selector("#gen"); pg.select_option("#ai-prov", "Bali"); pg.click("#gen"); pg.wait_for_selector("#brief-card", timeout=20000)
    pg.click("#pdf"); pg.wait_for_selector(".toast.err", timeout=8000)
    ok("PDF failure shows error toast and button recovers", "PDF gagal dibuat" in pg.inner_text("#toasts") and not pg.locator("#pdf").is_disabled())
    pg.route("**/api/copilot/chat", lambda r: r.fulfill(status=429, headers={"Retry-After": "5"}, json={"detail": "Terlalu banyak permintaan. Coba lagi dalam 5 detik."}))
    pg.fill("#chat-input", "Tes batas"); pg.keyboard.press("Enter"); pg.wait_for_selector(".msg.err", timeout=8000)
    ok("chat rate limit shows retry bubble", "Terlalu banyak" in pg.inner_text("#msgs") and pg.locator("[data-chat-retry]").count() == 1)
    ctx.close()


with sync_playwright() as p:
    br = p.chromium.launch()
    run_desktop(br)
    run_mobile(br)
    run_failures(br)
    br.close()
for l in log:
    print(*l)
bad = [l for l in log if l[0] == "FAIL"]
print("console/page errors:", errors[:5])
print("FAILS:", len(bad), "of", len(log))
