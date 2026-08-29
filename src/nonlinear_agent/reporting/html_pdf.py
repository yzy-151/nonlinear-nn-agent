"""Cross-platform HTML -> PDF rendering through a Chromium browser."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


CHROMIUM_CANDIDATES = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)


def _find_chromium_executable() -> str | None:
    """Resolve an explicit or installed Chromium-family browser."""
    override = os.environ.get("NNAGENT_BROWSER_PATH", "").strip()
    if override:
        return override if Path(override).is_file() else None
    for candidate in CHROMIUM_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    for command in ("msedge", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        resolved = shutil.which(command)
        if resolved:
            return resolved
    return None


def html_to_pdf(html_path: Path, pdf_path: Path, timeout_seconds: float = 60.0) -> Path:
    """Render an HTML file to PDF with an isolated Chromium profile."""
    browser = _find_chromium_executable()
    if browser is None:
        raise RuntimeError(
            "No Chromium browser found; install Edge/Chrome/Chromium or set "
            "NNAGENT_BROWSER_PATH."
        )
    profile = tempfile.mkdtemp(prefix="chromium-pdf-profile-")
    pdf_path.unlink(missing_ok=True)
    try:
        process = subprocess.run(
            [
                browser,
                "--headless",
                "--disable-gpu",
                "--no-sandbox",
                "--allow-file-access-from-files",
                "--no-pdf-header-footer",
                f"--user-data-dir={profile}",
                f"--print-to-pdf={pdf_path}",
                str(html_path),
            ],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
        # Chromium 返回时文件可能尚未落盘。profile 必须活到写入完成，
        # 否则并发测试中会出现 returncode=0 但 PDF 不存在的竞争。
        deadline = time.time() + 15
        last_size = -1
        stable_since: float | None = None
        while time.time() < deadline:
            size = pdf_path.stat().st_size if pdf_path.exists() else 0
            if size > 0 and size == last_size:
                stable_since = stable_since or time.time()
                if time.time() - stable_since >= 0.75:
                    break
            else:
                last_size = size
                stable_since = None
            time.sleep(0.2)
        if not pdf_path.exists() or pdf_path.stat().st_size == 0:
            raise RuntimeError(
                f"Chromium failed to produce PDF: returncode={process.returncode}; "
                f"stderr={process.stderr[-800:]}"
            )
        return pdf_path
    finally:
        shutil.rmtree(profile, ignore_errors=True)
