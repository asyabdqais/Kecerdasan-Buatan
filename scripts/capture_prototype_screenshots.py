"""Capture real, high-DPI populated screenshots of Isyarat · BISINDO Vision AI.

Menjalankan server FastAPI lokal secara otomatis (fallback ke deployment Railway),
membuka aplikasi via Playwright (Chrome/Edge lokal) pada viewport 1440x900
dengan device_scale_factor=2 (2880x1800 px), memicu status AKTIF nyata pada
setiap halaman, dan menyimpan hasilnya ke `docs/screenshots/`.

Tidak pernah menimpa berkas manual pengguna (`manual_*.*`).
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Optional

from playwright.sync_api import Page, sync_playwright

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "bisindo_web"
APP_DIR = ROOT_DIR / "bisindo_app"
OUT_DIR = ROOT_DIR / "docs" / "screenshots"

LOCAL_URL = "http://127.0.0.1:8000"
FALLBACK_URL = "https://kecerdasan-buatan-production-70572a6e.up.railway.app"
STREAMLIT_URL = "http://127.0.0.1:8501"

VIEWPORT = {"width": 1440, "height": 900}
DPR = 2


def find_browser_executable() -> Optional[str]:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def wait_for_http(url: str, timeout_s: float = 25.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.5) as resp:
                if 200 <= resp.status < 500:
                    return True
        except Exception:
            time.sleep(0.4)
    return False


def ensure_fastapi_server() -> tuple[str, Optional[subprocess.Popen]]:
    """Gunakan server lokal 127.0.0.1:8000; auto-start jika belum aktif; fallback Railway."""
    if wait_for_http(f"{LOCAL_URL}/api/health", timeout_s=1.5):
        print(f"[Server] FastAPI lokal sudah aktif di {LOCAL_URL}")
        return LOCAL_URL, None

    print("[Server] Memulai FastAPI lokal (uvicorn server:app --port 8000)...")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "server:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
            "--log-level",
            "warning",
        ],
        cwd=str(WEB_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if wait_for_http(f"{LOCAL_URL}/api/health", timeout_s=25.0):
        print(f"[Server] FastAPI lokal siap di {LOCAL_URL}")
        return LOCAL_URL, proc

    print("[Server] FastAPI lokal gagal start; beralih ke fallback Railway.")
    try:
        proc.terminate()
    except Exception:
        pass
    return FALLBACK_URL, None


def settle_page(page: Page, extra_wait_ms: int = 1200) -> None:
    """Tunggu font, gambar, animasi reveal/CountUp selesai, lalu bersihkan toast & hover."""
    page.evaluate(
        """async () => {
            if (document.fonts && document.fonts.ready) {
                await document.fonts.ready;
            }
            const imgs = Array.from(document.querySelectorAll('img'));
            await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(res => {
                img.addEventListener('load', res, { once: true });
                img.addEventListener('error', res, { once: true });
                setTimeout(res, 2500);
            })));
        }"""
    )
    # Pindahkan kursor ke sudut kiri-atas agar tidak ada tooltip / hover glare tertinggal
    page.mouse.move(4, 4)
    page.wait_for_timeout(extra_wait_ms)
    # Pastikan toast mengambang dan elemen reveal sudah bersih/tampil penuh
    page.evaluate(
        """() => {
            document.querySelectorAll('.toast-stack').forEach(el => {
                el.style.display = 'none';
            });
            document.querySelectorAll('[style*="opacity"]').forEach(el => {
                if (getComputedStyle(el).opacity === '0' && el.getBoundingClientRect().top < window.innerHeight * 2) {
                    el.style.opacity = '1';
                    el.style.transform = 'none';
                }
            });
        }"""
    )
    page.wait_for_timeout(150)


def save_shot(page: Page, filename: str, scroll_y: int = 0) -> Path:
    """Simpan tangkapan layar ke docs/screenshots tanpa pernah menimpa berkas manual_*."""
    if filename.lower().startswith("manual_"):
        raise ValueError(f"Refusing to overwrite manual user file: {filename}")
    page.evaluate(f"window.scrollTo(0, {int(scroll_y)})")
    page.wait_for_timeout(350)
    page.mouse.move(4, 4)
    page.wait_for_timeout(120)
    out_path = OUT_DIR / filename
    page.screenshot(path=str(out_path), full_page=False)
    print(f"[OK] {out_path.name} ({out_path.stat().st_size:,} bytes) | scrollY={scroll_y}")
    return out_path


def nav_click(page: Page, label: str) -> None:
    """Klik tombol navigasi di navbar utama dan tunggu transisi selesai."""
    if label == "Beranda":
        page.locator('header button[aria-label="Beranda Isyarat"]').click()
    elif label == "API Docs":
        page.locator('header .desktop-actions button:has-text("API Docs")').click()
    else:
        page.locator(f'header nav.primary-nav button.nav-link:has-text("{label}")').click()
    page.wait_for_timeout(500)


def capture_web_app(base_url: str) -> list[Path]:
    saved: list[Path] = []
    browser_exe = find_browser_executable()
    print(f"[Browser] Menggunakan: {browser_exe or 'Playwright bundled Chromium'}")

    with sync_playwright() as p:
        launch_kwargs = {
            "headless": True,
            "args": [
                "--disable-gpu-sandbox",
                "--no-sandbox",
                "--force-color-profile=srgb",
            ],
        }
        if browser_exe:
            launch_kwargs["executable_path"] = browser_exe

        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(
            viewport=VIEWPORT,
            device_scale_factor=DPR,
            color_scheme="dark",
            locale="id-ID",
        )
        page = context.new_page()

        # Buka aplikasi dan tunggu /api/bootstrap selesai
        print(f"[App] Memuat {base_url} ...")
        page.goto(base_url, wait_until="networkidle", timeout=30000)
        page.wait_for_selector("header .wordmark", timeout=15000)
        page.wait_for_function(
            "() => !document.querySelector('.error-banner') && document.body.innerText.includes('96')",
            timeout=15000,
        )

        # 1. BERANDA (Hero + kartu metrik + navigasi)
        settle_page(page, extra_wait_ms=1600)
        saved.append(save_shot(page, "ss_01_beranda.png", scroll_y=0))

        # 2. PENERJEMAH — klik 'Uji Acak' sampai hasil aktif & OOD Valid (utamakan pose 2 tangan agar visual kaya)
        nav_click(page, "Penerjemah")
        page.wait_for_selector('button:has-text("Uji Acak")', timeout=10000)
        uji_btn = page.locator('button:has-text("Uji Acak")').first

        two_hand_letters = {"A", "B", "D", "F", "G", "H", "K"}
        for attempt in range(10):
            uji_btn.click()
            page.wait_for_timeout(850)
            body_txt = page.locator("main").text_content() or ""
            is_valid = ("Pose valid" in body_txt or "IN_DISTRIBUTION" in body_txt) and ("Sepakat 2/2" in body_txt)
            is_two_hand = any(f"Asli: {ch}" in body_txt for ch in two_hand_letters)
            if is_valid and (is_two_hand or attempt >= 5):
                break

        settle_page(page, extra_wait_ms=1100)
        # Scroll melewati PageHeader (~192px) agar kedua kartu Penerjemah tampil penuh tanpa potongan header
        saved.append(save_shot(page, "ss_02_penerjemah_hasil.png", scroll_y=192))

        # 3. BELAJAR & KUIS — target huruf, panduan posisi tangan/foto, uji aktif ('Contoh Benar'), dan kamus abjad
        nav_click(page, "Belajar & Kuis")
        page.wait_for_selector("main h1", timeout=10000)
        contoh_btn = page.locator('button:has-text("Contoh Benar")').first
        if contoh_btn.is_visible():
            contoh_btn.click()
            page.wait_for_timeout(900)
        settle_page(page, extra_wait_ms=1300)
        acad_top = page.evaluate(
            "() => { const el = document.querySelector('.practice-grid, .workspace-grid, .academy-grid') || document.querySelector('main section:nth-of-type(2)'); return el ? Math.max(0, Math.round(el.getBoundingClientRect().top + window.scrollY - 82)) : 165; }"
        )
        saved.append(save_shot(page, "ss_03_belajar_kuis.png", scroll_y=acad_top))

        # 4. UJI MASSAL — klik 'Simulasikan 12 Sampel' lalu tunggu tabel & KPI terisi penuh
        nav_click(page, "Uji Massal")
        sim_btn = page.locator('button:has-text("Simulasikan 12 Sampel")').first
        sim_btn.wait_for(state="visible", timeout=10000)
        sim_btn.click()
        page.wait_for_function(
            "() => document.querySelectorAll('.desktop-batch-table tbody tr').length >= 12",
            timeout=20000,
        )
        settle_page(page, extra_wait_ms=1300)
        # Scroll melewati dropzone agar KPI 4-kartu + tabel Rincian Prediksi 12 sampel penuh terlihat utuh
        kpi_top = page.evaluate(
            "() => { const el = document.querySelector('.kpi-strip'); return el ? Math.max(0, Math.round(el.getBoundingClientRect().top + window.scrollY - 82)) : 280; }"
        )
        saved.append(save_shot(page, "ss_04_uji_massal.png", scroll_y=kpi_top))

        # 5. RUANG PCA 2D — klik 'Proyeksikan Sampel Acak' lalu tunggu query + tetangga terdekat tampil
        nav_click(page, "Ruang PCA")
        pca_btn = page.locator('button:has-text("Proyeksikan Sampel Acak")').first
        pca_btn.wait_for(state="visible", timeout=10000)
        pca_btn.click()
        page.wait_for_function(
            "() => (document.body.textContent || '').includes('3 Tetangga Terdekat')",
            timeout=15000,
        )
        settle_page(page, extra_wait_ms=1100)
        pca_top = page.evaluate(
            "() => { const el = document.querySelector('.pca-split'); return el ? Math.max(0, Math.round(el.getBoundingClientRect().top + window.scrollY - 82)) : 150; }"
        )
        saved.append(save_shot(page, "ss_05_ruang_pca.png", scroll_y=pca_top))

        # 6. EVALUASI & ARSITEKTUR — kartu metrik OOF, rincian per fold, dan perbandingan model
        nav_click(page, "Evaluasi")
        page.wait_for_selector(".kpi-strip-3", timeout=10000)
        settle_page(page, extra_wait_ms=1500)
        eval_top = page.evaluate(
            "() => { const el = document.querySelector('.proto-strip') || document.querySelector('.kpi-strip-3'); return el ? Math.max(0, Math.round(el.getBoundingClientRect().top + window.scrollY - 80)) : 140; }"
        )
        saved.append(save_shot(page, "ss_06_evaluasi.png", scroll_y=eval_top))

        # 7. API DOCS — daftar 6 endpoint REST API aktif
        nav_click(page, "API Docs")
        page.wait_for_selector("main h1", timeout=10000)
        settle_page(page, extra_wait_ms=1200)
        saved.append(save_shot(page, "ss_07_api_docs.png", scroll_y=0))

        browser.close()

    return saved


def try_capture_streamlit() -> Optional[Path]:
    """Opsional: tangkap layar prototipe lokal Streamlit jika pustaka streamlit terpasang."""
    if importlib.util.find_spec("streamlit") is None:
        print("[Streamlit] Paket streamlit tidak terpasang pada venv aktif — ss_08_streamlit.png dilewati.")
        return None
    if not (APP_DIR / "app.py").exists():
        return None

    print("[Streamlit] Memulai bisindo_app/app.py pada port 8501...")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.port=8501",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ],
        cwd=str(APP_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        if not wait_for_http(STREAMLIT_URL, timeout_s=20.0):
            print("[Streamlit] Timeout menunggu server Streamlit; dilewati.")
            return None
        browser_exe = find_browser_executable()
        with sync_playwright() as p:
            launch_kwargs = {"headless": True, "args": ["--no-sandbox"]}
            if browser_exe:
                launch_kwargs["executable_path"] = browser_exe
            browser = p.chromium.launch(**launch_kwargs)
            context = browser.new_context(viewport=VIEWPORT, device_scale_factor=DPR)
            page = context.new_page()
            page.goto(STREAMLIT_URL, wait_until="networkidle", timeout=25000)
            page.wait_for_timeout(2000)
            out_path = save_shot(page, "ss_08_streamlit.png", scroll_y=0)
            browser.close()
            return out_path
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    base_url, proc = ensure_fastapi_server()
    try:
        saved = capture_web_app(base_url)
    finally:
        if proc is not None:
            print("[Server] Menghentikan FastAPI lokal...")
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                proc.kill()

    st_shot = try_capture_streamlit()
    if st_shot:
        saved.append(st_shot)

    manual_files = sorted(OUT_DIR.glob("manual_*.*"))
    print("\n=== RINGKASAN TANGKAPAN LAYAR ===")
    print(f"Total otomatis tersimpan: {len(saved)} berkas di {OUT_DIR}")
    for s in saved:
        print(f"  - {s.name} ({s.stat().st_size:,} bytes)")
    if manual_files:
        print(f"Berkas manual terdeteksi ({len(manual_files)}):")
        for m in manual_files:
            print(f"  - {m.name}")


if __name__ == "__main__":
    main()
