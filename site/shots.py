"""Makes the pictures in site/img from the example shop (site/showcase.py). Run it when the dashboard's look changes.

  python3 site/shots.py          needs Google Chrome and cwebp"""
import contextlib
import io
import pathlib
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import showcase  # noqa: E402
from toolkit import run  # noqa: E402

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def shoot(page, out, width, height, scale):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        chrome = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}", f"--window-size={width},{height}",
                                   f"--force-device-scale-factor={scale}", f"--screenshot={out}", page.as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            time.sleep(.5)
            if out.exists() and out.stat().st_size:
                break
        time.sleep(.5)
        chrome.kill()
        chrome.wait()
    if not out.exists():
        raise SystemExit(f"Chrome made no picture for {out.name}")


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t).resolve()
        cfg = showcase.main(tmp / "shop")
        with contextlib.redirect_stdout(io.StringIO()):
            run.main(["dashboard", *showcase.PERIOD, "--config", str(cfg), "--out", str(tmp / "runs")])
        text = next((tmp / "runs").rglob("dashboard.html")).read_text()
        for theme in ("light", "dark"):
            themed = text.replace("<html lang=en>", f"<html lang=en data-theme={theme}>")
            if text.count("<main>") != 1:
                raise SystemExit("the note about sample data goes after <main>, and the dashboard doesn't have it once")
            if themed == text:
                raise SystemExit("the dashboard no longer starts with <html lang=en>, so the theme can't be set for the pictures")
            page, png = tmp / f"dashboard-{theme}.html", tmp / f"dashboard-{theme}.png"
            page.write_text(themed.replace("<main>", "<main><p style='margin:0 0 10px'><b>Sample data.</b> The numbers are made up.</p>"))
            shoot(page, png, 1280, 760, 2)
            subprocess.run(["cwebp", "-quiet", "-q", "82", str(png), "-o", str(HERE / "img" / f"dashboard-{theme}.webp")], check=True)
        shoot(tmp / "dashboard-light.html", HERE / "img" / "share.png", 1200, 630, 1)


if __name__ == "__main__":
    main()
