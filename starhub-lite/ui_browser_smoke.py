#!/usr/bin/env python3
"""Isolated desktop/mobile browser smoke test for the Mobicus frontend."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
TEST_PASSWORD = "Mobicus-CI-Only-Password-2026!"
TEST_SESSION_SECRET = "mobicus-ci-session-secret-only-0123456789abcdef0123456789abcdef"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_server(base: str, process: subprocess.Popen, log_path: Path) -> None:
    deadline = time.time() + 45
    last_error = None
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"Mob icus test server exited ({process.returncode}):\n"
                + log_path.read_text(encoding="utf-8", errors="replace")[-6000:]
            )
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=2) as response:
                if response.status == 200:
                    return
        except Exception as exc:
            last_error = exc
            time.sleep(0.4)
    raise RuntimeError(f"Mob icus test server did not become healthy: {last_error}")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mobicus-ui-browser-") as tmp:
        tmp_path = Path(tmp)
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        log_path = tmp_path / "server.log"
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.update({
            "DATA_DIR": str(data_dir),
            "APP_ENV": "development",
            "ADMIN_PASSWORD": TEST_PASSWORD,
            "SESSION_SECRET": TEST_SESSION_SECRET,
            "PYTHONUNBUFFERED": "1",
        })
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                [sys.executable, "app.py", "--port", str(port)],
                cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
            )
        try:
            wait_for_server(base, process, log_path)
            results = []
            errors = []
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    headless=True,
                    args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
                )
                page = browser.new_page(viewport={"width": 1440, "height": 960})
                page.context.grant_permissions(["microphone"], origin=base)
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(base + "/", wait_until="domcontentloaded", timeout=20000)
                page.locator("#adminPassword").fill(TEST_PASSWORD)
                page.locator("#adminLoginSubmit").click()
                page.locator("#home").wait_for(state="visible", timeout=15000)
                page.wait_for_timeout(700)

                css_response = page.request.get(base + "/mio-ios.css?v=3")
                assert css_response.status == 200, f"Mio CSS HTTP {css_response.status}"
                assert css_response.headers.get("content-type", "").lower().startswith("text/css"), (
                    "Mio CSS returned an incorrect Content-Type"
                )
                assert page.locator("#appGrid .app-group").count() == 4
                assert page.locator("#appGrid .appicon").count() >= 16
                assert page.locator(".home-quick-chat").count() == 1
                assert page.locator(".home-dock button").count() == 4
                assert page.locator("#visualEditorSheet").evaluate(
                    "(e) => getComputedStyle(e).visibility"
                ) == "hidden", "Closed visual editor sheet should not peek into the viewport"
                desktop_labels = page.locator("#home .app-group .appicon span").evaluate_all(
                    "(els) => els.filter(e => e.scrollWidth > e.clientWidth + 2).length"
                )
                assert desktop_labels == 0, f"Desktop app labels overflow: {desktop_labels}"
                desktop_dock = page.locator(".home-dock").evaluate(
                    "(e) => ({width:e.getBoundingClientRect().width,background:getComputedStyle(e).backgroundColor,appWidth:document.querySelector('#appGrid').getBoundingClientRect().width})"
                )
                assert desktop_dock["width"] >= desktop_dock["appWidth"] * .85, (
                    f"Desktop dock should cover the launcher width: {desktop_dock}"
                )
                assert "0.94" in desktop_dock["background"], f"Desktop dock should be opaque: {desktop_dock}"
                assert page.evaluate(
                    "[...document.styleSheets].some(s => (s.href || '').includes('mio-ios.css'))"
                )
                preview_dir = ROOT.parent / "dist" / "ui-preview"
                preview_dir.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(preview_dir / "mobicus-desktop.png"), full_page=False)
                results.append({
                    "viewport": "desktop",
                    "app_groups": page.locator("#appGrid .app-group").count(),
                    "app_icons": page.locator("#appGrid .appicon").count(),
                    "dock_buttons": page.locator(".home-dock button").count(),
                    "css_mime": css_response.headers.get("content-type"),
                    "label_overflow": desktop_labels,
                    "dock": desktop_dock,
                })

                # Verify the existing navigation handler still opens real feature sheets.
                for destination, sheet_id in (
                    ("roles", "rolesSheet"),
                    ("podcast", "podcastSheet"),
                    ("memory", "memoryCenterSheet"),
                    ("daily", "dailyEnglishSheet"),
                    ("groups", "mobicusGroupsSheet"),
                    ("clock", "clockSheet"),
                    ("knock", "mobicusKnockSheet"),
                    ("meals", "mobicusMealsSheet"),
                    ("companion", "companionStudioSheet"),
                    ("lore", "loreSheet"),
                    ("moments", "momentsSheet"),
                    ("mcp", "mcpSheet"),
                    ("cfg", "cfgSheet"),
                    ("archive", "archiveSheet"),
                    ("training", "trainingSheet"),
                    ("hub", "hubSheet"),
                ):
                    source_selector = ".home-feature-grid" if destination in ("archive", "training", "hub") else "#appGrid"
                    page.locator(f'{source_selector} [data-go="{destination}"]').click()
                    page.locator(f"#{sheet_id}").wait_for(state="visible", timeout=8000)
                    page.locator(f'#{sheet_id} [data-close="{sheet_id}"]').click()
                    page.wait_for_function(
                        "(id) => getComputedStyle(document.getElementById(id)).visibility === 'hidden'",
                        arg=sheet_id, timeout=3000
                    )
                results.append({"feature_sheets": "16 dashboard sheets: PASS"})

                page.locator('#appGrid [data-go="voice"]').click()
                page.locator("#callScreen").wait_for(state="visible", timeout=8000)
                page.locator("#callClose").click()
                page.wait_for_function("document.querySelector('#callScreen').hidden", timeout=3000)
                page.locator('#appGrid [data-go="focus"]').click()
                page.locator("#focusScreen").wait_for(state="visible", timeout=8000)
                page.locator("#focusClose").click()
                page.wait_for_function("document.querySelector('#focusScreen').hidden", timeout=3000)
                results.append({"voice_and_focus_screens": "PASS"})

                page.locator(".home-quick-chat").click()
                page.locator("#feed").wait_for(state="visible", timeout=8000)
                results.append({
                    "chat_workspace": "PASS",
                    "desktop_sidebar_visible": page.locator("#imessageSidebar").is_visible(),
                })

                page.set_viewport_size({"width": 390, "height": 844})
                page.locator("#homeBtn").click()
                page.locator("#home").wait_for(state="visible", timeout=8000)
                page.locator('#appGrid [data-go="roles"]').click()
                page.locator("#rolesSheet").wait_for(state="visible", timeout=8000)
                layer_order = page.evaluate("""() => ({
                    sheet: Number(getComputedStyle(document.querySelector('#rolesSheet')).zIndex),
                    safeArea: Number(getComputedStyle(document.querySelector('.phone'), '::after').zIndex)
                })""")
                assert layer_order["sheet"] > layer_order["safeArea"], f"Feature sheet must stay above mobile safe-area layer: {layer_order}"
                page.locator('#rolesSheet [data-close="rolesSheet"]').click()
                page.wait_for_function(
                    "() => getComputedStyle(document.querySelector('#rolesSheet')).visibility === 'hidden'",
                    timeout=3000
                )
                page.locator("#home").evaluate("(e) => { e.scrollTop = e.scrollHeight; }")
                page.wait_for_timeout(120)
                mobile = page.evaluate("""() => ({
                    viewport: window.innerWidth,
                    viewportHeight: window.innerHeight,
                    documentWidth: document.documentElement.scrollWidth,
                    homeScrollTop: document.querySelector('#home').scrollTop,
                    homeRect: (()=>{const r=document.querySelector('#home').getBoundingClientRect();return {top:r.top,bottom:r.bottom,height:r.height}})(),
                    homeClientHeight: document.querySelector('#home').clientHeight,
                    homeScrollHeight: document.querySelector('#home').scrollHeight,
                    appGridHeight: document.querySelector('#appGrid').getBoundingClientRect().height,
                    appGridRect: (()=>{const r=document.querySelector('#appGrid').getBoundingClientRect();return {top:r.top,bottom:r.bottom,height:r.height}})(),
                    appGridClientHeight: document.querySelector('#appGrid').clientHeight,
                    appGridScrollHeight: document.querySelector('#appGrid').scrollHeight,
                    appGridScrollTop: document.querySelector('#appGrid').scrollTop,
                    appGridOverflow: getComputedStyle(document.querySelector('#appGrid')).overflowY,
                    groups: [...document.querySelectorAll('#appGrid .app-group')].map(g=>({title:g.querySelector('.app-group-title').innerText,rect:(()=>{const r=g.getBoundingClientRect();return {top:r.top,bottom:r.bottom,height:r.height}})(),gridClientHeight:g.querySelector('.app-group-grid').clientHeight,gridScrollHeight:g.querySelector('.app-group-grid').scrollHeight,gridOverflow:getComputedStyle(g.querySelector('.app-group-grid')).overflowY})),
                    featureTitleRect: (()=>{const r=document.querySelector('.home-section-title').getBoundingClientRect();return {top:r.top,bottom:r.bottom,height:r.height}})(),
                    featureGridRect: (()=>{const r=document.querySelector('.home-feature-grid').getBoundingClientRect();return {top:r.top,bottom:r.bottom,height:r.height}})(),
                    homeSpacerRect: (()=>{const r=document.querySelector('.home-spacer').getBoundingClientRect();return {top:r.top,bottom:r.bottom,height:r.height}})(),
                    featureTitleHeight: document.querySelector('.home-section-title').getBoundingClientRect().height,
                    featureGridHeight: document.querySelector('.home-feature-grid').getBoundingClientRect().height,
                    phoneHeight: document.querySelector('.phone').getBoundingClientRect().height,
                    homeDock: !!document.querySelector('.home-dock'),
                    dockPosition: getComputedStyle(document.querySelector('.home-dock')).position,
                    appGroups: document.querySelectorAll('#appGrid .app-group').length,
                    dockBottom: document.querySelector('.home-dock').getBoundingClientRect().bottom,
                    dockBackground: getComputedStyle(document.querySelector('.home-dock')).backgroundColor,
                    safeAreaHeight: parseFloat(getComputedStyle(document.querySelector('.phone'), '::after').height),
                    safeAreaBackground: getComputedStyle(document.querySelector('.phone'), '::after').backgroundColor
                })""")
                assert mobile["documentWidth"] <= mobile["viewport"] + 1, (
                    f"Mobile horizontal overflow: {mobile}"
                )
                assert mobile["homeDock"] and mobile["appGroups"] == 4
                assert mobile["homeScrollTop"] > 0, f"Mobile dashboard should be scrollable: {mobile}"
                assert mobile["homeRect"]["height"] >= mobile["viewportHeight"] - 60, (
                    f"Home dashboard should fill the phone viewport: {mobile}"
                )
                assert mobile["featureGridHeight"] > 0, f"Home feature cards should remain in layout: {mobile}"
                assert mobile["dockPosition"] == "fixed", f"Mobile dock should stay fixed while scrolling: {mobile}"
                assert mobile["viewportHeight"] - 60 <= mobile["dockBottom"] <= mobile["viewportHeight"] + 1, (
                    f"Mobile dock should remain at the viewport bottom: {mobile}"
                )
                assert "0.94" in mobile["dockBackground"], f"Mobile dock should obscure scrolling content: {mobile['dockBackground']}"
                assert mobile["safeAreaHeight"] >= 32 and "0.96" in mobile["safeAreaBackground"], (
                    f"Mobile safe area should hide content below the dock: {mobile}"
                )
                page.locator("#home").evaluate(
                    "(e) => { const old=e.style.scrollBehavior; e.style.scrollBehavior='auto'; e.scrollTop=0; e.style.scrollBehavior=old; }"
                )
                page.wait_for_function("document.querySelector('#home').scrollTop === 0", timeout=3000)
                page.wait_for_timeout(120)
                page.screenshot(path=str(preview_dir / "mobicus-mobile-390px.png"), full_page=False)
                results.append({"viewport": "mobile-390px", "sheet_layer_order": layer_order, **mobile})
                browser.close()

            if errors:
                raise AssertionError("Browser JavaScript errors: " + " | ".join(errors[:10]))
            print(json.dumps({"status": "PASS", "results": results, "page_errors": errors}, ensure_ascii=False))
            return 0
        finally:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
