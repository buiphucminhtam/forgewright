from __future__ import annotations

import functools
import http.server
import importlib.util
import json
import os
import socketserver
import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pytest

ROOT = Path(__file__).resolve().parents[2]
CAPTURE_SCRIPT = ROOT / "scripts" / "art-direction" / "capture-motion-strip.mjs"
READ_CHECK_SCRIPT = ROOT / "scripts" / "art-direction" / "read-check.py"
SPRITE_QC_SCRIPT = ROOT / "scripts" / "art-direction" / "sprite-anim-qc.py"


def _load_decode_png():
    spec = importlib.util.spec_from_file_location(
        "sprite_anim_qc_capture", SPRITE_QC_SCRIPT
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.decode_png


DECODE_PNG = _load_decode_png()


def _run_capture(
    args: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout: int = 30,
) -> subprocess.CompletedProcess[str]:
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    return subprocess.run(
        ["node", CAPTURE_SCRIPT.as_posix(), *args],
        cwd=ROOT,
        env=run_env,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


@functools.lru_cache(maxsize=1)
def _check_chromium_available() -> tuple[bool, str]:
    probe_js = r"""
import { existsSync } from 'node:fs';
(async () => {
  let pw;
  try {
    pw = await import('playwright');
  } catch (e) {
    console.error('playwright package unavailable: ' + e.message);
    process.exit(2);
  }
  const launchAttempts = [
    () => pw.chromium.launch({ headless: true }),
  ];
  const chrome = [
    process.env.CHROME_PATH,
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ].find((p) => p && existsSync(p));
  if (chrome) {
    launchAttempts.push(() => pw.chromium.launch({ headless: true, executablePath: chrome }));
  }
  launchAttempts.push(() => pw.chromium.launch({ headless: true, channel: 'chrome' }));
  let lastErr = 'no Chromium binary found';
  for (const attempt of launchAttempts) {
    try {
      const browser = await attempt();
      await browser.close();
      process.exit(0);
    } catch (e) {
      lastErr = e.message;
    }
  }
  console.error(lastErr);
  process.exit(1);
})();
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", probe_js],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=20,
        check=False,
    )
    if proc.returncode == 0:
        return True, ""
    detail = (proc.stderr or proc.stdout or "unknown error").strip().splitlines()[0]
    return False, detail


def _require_chromium() -> None:
    available, reason = _check_chromium_available()
    if not available:
        pytest.skip(f"Chromium browser binary not installed for Playwright: {reason}")


@contextmanager
def _serve_html(html: str) -> Iterator[str]:
    payload = html.encode("utf-8")

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    class _ReusableTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    server = _ReusableTCPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _sample_rgb(png_path: Path, x: int, y: int) -> tuple[int, int, int]:
    img = DECODE_PNG(png_path)
    assert 0 <= x < img.width and 0 <= y < img.height
    offset = (y * img.width + x) * 4
    return img.pixels[offset], img.pixels[offset + 1], img.pixels[offset + 2]


HOOK_CANVAS_HTML = """<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <style>
      html, body { margin: 0; padding: 0; background: #000; }
      canvas { display: block; }
    </style>
  </head>
  <body>
    <canvas id="game" width="240" height="160"></canvas>
    <script>
      const canvas = document.getElementById('game');
      const ctx = canvas.getContext('2d');
      function draw(shot) {
        if (shot === 'gameplay') {
          ctx.fillStyle = '#303848';
          ctx.fillRect(0, 0, 240, 160);
          ctx.fillStyle = '#ff9922';
          ctx.fillRect(88, 48, 64, 64);
        } else if (shot === 'lineup') {
          ctx.fillStyle = '#1f4e3d';
          ctx.fillRect(0, 0, 240, 160);
          ctx.fillStyle = '#66eeff';
          ctx.fillRect(28, 36, 40, 96);
          ctx.fillRect(100, 36, 40, 96);
          ctx.fillRect(172, 36, 40, 96);
        } else {
          ctx.fillStyle = '#222222';
          ctx.fillRect(0, 0, 240, 160);
        }
      }
      draw('default');
      window.__forgewrightCapture = {
        async setShot(name) {
          await new Promise((resolve) => setTimeout(resolve, 10));
          draw(name);
        },
      };
    </script>
  </body>
</html>
"""


NO_HOOK_FALLBACK_HTML = """<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <style>
      html, body { margin: 0; padding: 0; background: #000; }
      canvas { display: block; }
    </style>
  </head>
  <body>
    <canvas id="game" width="240" height="160"></canvas>
    <script>
      const canvas = document.getElementById('game');
      const ctx = canvas.getContext('2d');
      function currentShot() {
        const params = new URLSearchParams(window.location.search);
        if (params.has('shot')) return params.get('shot');
        const hash = window.location.hash.replace(/^#/, '');
        const hashParams = new URLSearchParams(hash);
        if (hashParams.has('shot')) return hashParams.get('shot');
        return 'default';
      }
      function render() {
        const shot = currentShot();
        if (shot === 'gameplay') {
          ctx.fillStyle = '#303848';
          ctx.fillRect(0, 0, 240, 160);
          ctx.fillStyle = '#ff9922';
          ctx.fillRect(88, 48, 64, 64);
        } else if (shot === 'lineup') {
          ctx.fillStyle = '#1f4e3d';
          ctx.fillRect(0, 0, 240, 160);
          ctx.fillStyle = '#66eeff';
          ctx.fillRect(28, 36, 40, 96);
          ctx.fillRect(100, 36, 40, 96);
          ctx.fillRect(172, 36, 40, 96);
        } else {
          ctx.fillStyle = '#222222';
          ctx.fillRect(0, 0, 240, 160);
        }
      }
      render();
      window.addEventListener('hashchange', render);
    </script>
  </body>
</html>
"""


# --- Argument validation tests (no browser launch) ---


def test_rejects_non_loopback_url_without_allow_remote(tmp_path: Path) -> None:
    proc = _run_capture(
        [
            "--url",
            "https://example.com/game",
            "--out-dir",
            (tmp_path / "out").as_posix(),
            "--mode",
            "still",
            "--shots",
            "gameplay",
        ]
    )
    assert proc.returncode == 2
    assert "not loopback" in proc.stderr


def test_rejects_non_http_url_scheme(tmp_path: Path) -> None:
    proc = _run_capture(
        [
            "--url",
            "file:///tmp/game.html",
            "--out-dir",
            (tmp_path / "out").as_posix(),
            "--mode",
            "still",
            "--shots",
            "gameplay",
        ]
    )
    assert proc.returncode == 2
    assert "http://" in proc.stderr


def test_rejects_missing_shots_in_still_mode(tmp_path: Path) -> None:
    proc = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            (tmp_path / "out").as_posix(),
            "--mode",
            "still",
        ]
    )
    assert proc.returncode == 2
    assert "--shots is required" in proc.stderr


@pytest.mark.parametrize(
    ("shots_value", "expected_error"),
    [
        ("", "non-empty"),
        ("   ", "non-empty"),
        ("gameplay,", "empty shot names"),
        (",lineup", "empty shot names"),
        ("gameplay,,lineup", "empty shot names"),
        ("hero", "Unknown shot 'hero'"),
        ("gameplay,hero", "Unknown shot 'hero'"),
        ("gameplay,gameplay", "Duplicate shot 'gameplay'"),
    ],
)
def test_rejects_invalid_shots_values(
    tmp_path: Path, shots_value: str, expected_error: str
) -> None:
    proc = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            (tmp_path / "out").as_posix(),
            "--mode",
            "still",
            "--shots",
            shots_value,
        ]
    )
    assert proc.returncode == 2
    assert expected_error in proc.stderr


def test_rejects_invalid_shot_fallback(tmp_path: Path) -> None:
    proc = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            (tmp_path / "out").as_posix(),
            "--mode",
            "still",
            "--shots",
            "gameplay",
            "--shot-fallback",
            "cookie",
        ]
    )
    assert proc.returncode == 2
    assert "--shot-fallback must be 'query' or 'hash'" in proc.stderr


def test_rejects_invalid_mode(tmp_path: Path) -> None:
    proc = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            (tmp_path / "out").as_posix(),
            "--mode",
            "cinematic",
        ]
    )
    assert proc.returncode == 2
    assert "--mode must be vfx, animation, or still" in proc.stderr


def test_rejects_still_only_flags_in_vfx_and_animation_modes(tmp_path: Path) -> None:
    for mode in ("vfx", "animation"):
        proc = _run_capture(
            [
                "--url",
                "http://127.0.0.1:4173",
                "--out-dir",
                (tmp_path / "out").as_posix(),
                "--mode",
                mode,
                "--shots",
                "gameplay",
            ]
        )
        assert proc.returncode == 2
        assert "only supported with --mode still" in proc.stderr


def test_rejects_regions_without_read_check_and_missing_regions_file(
    tmp_path: Path,
) -> None:
    regions_path = tmp_path / "regions.json"
    regions_path.write_text("[]", encoding="utf-8")

    proc_missing_flag = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            (tmp_path / "out").as_posix(),
            "--mode",
            "still",
            "--shots",
            "gameplay",
            "--regions",
            regions_path.as_posix(),
        ]
    )
    assert proc_missing_flag.returncode == 2
    assert "--regions requires --read-check" in proc_missing_flag.stderr

    proc_missing_file = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            (tmp_path / "out").as_posix(),
            "--mode",
            "still",
            "--shots",
            "gameplay",
            "--read-check",
            "--regions",
            (tmp_path / "does-not-exist.json").as_posix(),
        ]
    )
    assert proc_missing_file.returncode == 2
    assert "--regions file not found" in proc_missing_file.stderr


def test_existing_vfx_and_animation_arg_validation_intact(tmp_path: Path) -> None:
    out_dir = (tmp_path / "out").as_posix()

    bad_frames = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            out_dir,
            "--mode",
            "vfx",
            "--frames",
            "1",
        ]
    )
    assert bad_frames.returncode == 2
    assert "--frames must be an integer between 2 and 60" in bad_frames.stderr

    bad_interval = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            out_dir,
            "--mode",
            "animation",
            "--interval-ms",
            "-5",
        ]
    )
    assert bad_interval.returncode == 2
    assert "--interval-ms must be between 0 and 10000" in bad_interval.stderr

    bad_width = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            out_dir,
            "--mode",
            "vfx",
            "--width",
            "32",
        ]
    )
    assert bad_width.returncode == 2
    assert "--width must be an integer between 64 and 4096" in bad_width.stderr

    strip_in_still = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            out_dir,
            "--mode",
            "still",
            "--shots",
            "gameplay",
            "--strip-out",
            (tmp_path / "strip.png").as_posix(),
        ]
    )
    assert strip_in_still.returncode == 2
    assert (
        "--strip-out is only supported with --mode vfx or --mode animation"
        in strip_in_still.stderr
    )


def test_missing_chromium_binary_exits_2_unverified(tmp_path: Path) -> None:
    proc = _run_capture(
        [
            "--url",
            "http://127.0.0.1:4173",
            "--out-dir",
            (tmp_path / "out").as_posix(),
            "--mode",
            "still",
            "--shots",
            "gameplay",
        ],
        env={
            "PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH": (
                tmp_path / "no-such-chromium"
            ).as_posix()
        },
    )
    assert proc.returncode == 2
    assert "UNVERIFIED" in proc.stderr


# --- Real Chromium E2E tests (skipped cleanly only when no Chromium binary exists) ---


def test_e2e_still_mode_captures_distinct_gameplay_and_lineup_via_hook(
    tmp_path: Path,
) -> None:
    _require_chromium()
    out_dir = tmp_path / "stills"
    with _serve_html(HOOK_CANVAS_HTML) as url:
        proc = _run_capture(
            [
                "--url",
                url,
                "--out-dir",
                out_dir.as_posix(),
                "--mode",
                "still",
                "--shots",
                "gameplay,lineup",
                "--width",
                "320",
                "--height",
                "240",
            ]
        )

    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["mode"] == "still"
    assert summary["shotSwitchMethod"] == "hook"
    assert summary["shots"]["gameplay"]["evidenceKind"] == "gameplay-camera-capture"
    assert summary["shots"]["lineup"]["evidenceKind"] == "lineup-capture"

    gameplay_png = out_dir / "gameplay-camera.png"
    lineup_png = out_dir / "lineup.png"
    assert gameplay_png.is_file()
    assert lineup_png.is_file()
    assert gameplay_png.read_bytes() != lineup_png.read_bytes()

    # Verify gameplay shot drew #303848 background and #ff9922 center hero block
    gp_bg = _sample_rgb(gameplay_png, 10, 10)
    gp_hero = _sample_rgb(gameplay_png, 120, 80)
    assert gp_bg[2] > gp_bg[0] and gp_bg[0] < 70
    assert gp_hero[0] > 220 and 120 < gp_hero[1] < 190 and gp_hero[2] < 70

    # Verify lineup shot drew #1f4e3d background and #66eeff silhouettes
    lu_bg = _sample_rgb(lineup_png, 10, 10)
    lu_char = _sample_rgb(lineup_png, 120, 80)
    assert lu_bg[1] > lu_bg[0] and lu_bg[1] < 110
    assert lu_char[2] > 220 and lu_char[1] > 200 and lu_char[0] < 140


def test_e2e_still_mode_with_read_check_emits_grayscale_and_squint(
    tmp_path: Path,
) -> None:
    _require_chromium()
    if not READ_CHECK_SCRIPT.is_file():
        pytest.skip("scripts/art-direction/read-check.py not yet present")

    out_dir = tmp_path / "stills-rc"
    regions_file = tmp_path / "regions.json"
    regions_file.write_text(
        json.dumps(
            {
                "regions": [
                    {"role": "player", "x": 88, "y": 48, "width": 64, "height": 64},
                ]
            }
        ),
        encoding="utf-8",
    )

    with _serve_html(HOOK_CANVAS_HTML) as url:
        proc = _run_capture(
            [
                "--url",
                url,
                "--out-dir",
                out_dir.as_posix(),
                "--mode",
                "still",
                "--shots",
                "gameplay,lineup",
                "--read-check",
                "--regions",
                regions_file.as_posix(),
                "--width",
                "320",
                "--height",
                "240",
            ]
        )

    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)

    for shot_name, stem in (("gameplay", "gameplay-camera"), ("lineup", "lineup")):
        shot_entry = summary["shots"][shot_name]
        gray_path = out_dir / f"{stem}-grayscale.png"
        squint_path = out_dir / f"{stem}-squint.png"
        assert gray_path.is_file()
        assert squint_path.is_file()
        assert Path(shot_entry["grayscalePath"]) == gray_path
        assert Path(shot_entry["squintPath"]) == squint_path
        assert shot_entry["readCheck"]["schema_version"] == "read-check/v1"
        assert shot_entry["readCheck"]["verdict"] == "PASS"
        assert shot_entry["readCheckExitCode"] == 0
        # Verify emitted grayscale PNG is actually monochromatic (R == G == B)
        r, g, b = _sample_rgb(gray_path, 120, 80)
        assert r == g == b


def test_e2e_missing_hook_without_fallback_fails_unverified_exit_2(
    tmp_path: Path,
) -> None:
    _require_chromium()
    out_dir = tmp_path / "stills-missing-hook"
    with _serve_html(NO_HOOK_FALLBACK_HTML) as url:
        proc = _run_capture(
            [
                "--url",
                url,
                "--out-dir",
                out_dir.as_posix(),
                "--mode",
                "still",
                "--shots",
                "gameplay,lineup",
                "--width",
                "320",
                "--height",
                "240",
            ]
        )

    assert proc.returncode == 2
    assert "UNVERIFIED" in proc.stderr
    assert "window.__forgewrightCapture.setShot" in proc.stderr
    assert "--shot-fallback" in proc.stderr
    assert not (out_dir / "gameplay-camera.png").exists()
    assert not (out_dir / "lineup.png").exists()


@pytest.mark.parametrize("fallback_mode", ["query", "hash"])
def test_e2e_shot_fallback_query_and_hash_capture_distinct_shots(
    tmp_path: Path, fallback_mode: str
) -> None:
    _require_chromium()
    out_dir = tmp_path / f"stills-{fallback_mode}"
    with _serve_html(NO_HOOK_FALLBACK_HTML) as url:
        proc = _run_capture(
            [
                "--url",
                url,
                "--out-dir",
                out_dir.as_posix(),
                "--mode",
                "still",
                "--shots",
                "gameplay,lineup",
                "--shot-fallback",
                fallback_mode,
                "--width",
                "320",
                "--height",
                "240",
            ]
        )

    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["shotSwitchMethod"] == fallback_mode

    gameplay_png = out_dir / "gameplay-camera.png"
    lineup_png = out_dir / "lineup.png"
    assert gameplay_png.is_file()
    assert lineup_png.is_file()
    assert gameplay_png.read_bytes() != lineup_png.read_bytes()

    gp_hero = _sample_rgb(gameplay_png, 120, 80)
    lu_char = _sample_rgb(lineup_png, 120, 80)
    assert gp_hero[0] > 220 and gp_hero[2] < 70
    assert lu_char[2] > 220 and lu_char[0] < 140


def test_e2e_vfx_mode_backward_compatibility(tmp_path: Path) -> None:
    _require_chromium()
    out_dir = tmp_path / "vfx-frames"
    with _serve_html(HOOK_CANVAS_HTML) as url:
        proc = _run_capture(
            [
                "--url",
                url,
                "--out-dir",
                out_dir.as_posix(),
                "--mode",
                "vfx",
                "--frames",
                "2",
                "--interval-ms",
                "10",
                "--width",
                "320",
                "--height",
                "240",
            ]
        )

    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert len(summary["frames"]) == 2
    assert (out_dir / "frame-000.png").is_file()
    assert (out_dir / "frame-001.png").is_file()
