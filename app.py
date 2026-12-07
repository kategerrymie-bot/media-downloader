#!/usr/bin/env python3
"""Media Downloader - a small local web app that saves YouTube and Instagram
videos as MP4 (video) or MP3 (sound only).

It runs only on your own computer (127.0.0.1) and uses the open-source
yt-dlp and FFmpeg projects to do the actual work.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp

HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "8765"))
APP_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = Path(
    os.environ.get("DOWNLOAD_DIR", Path.home() / "Downloads" / "Media Downloader")
)

ALLOWED_SITES = (
    "youtube.com", "youtu.be", "youtube-nocookie.com",
    "instagram.com", "instagr.am",
)
VIDEO_QUALITIES = {"best": None, "2160": 2160, "1440": 1440, "1080": 1080,
                   "720": 720, "480": 480, "360": 360}
AUDIO_QUALITIES = ("320", "256", "192", "128")

jobs = {}
jobs_lock = threading.Lock()


# ---------------------------------------------------------------- helpers

def find_ffmpeg():
    """Return a folder containing an `ffmpeg` program, or None.

    Uses the one installed on the computer if there is one, otherwise the
    copy bundled with the imageio-ffmpeg package.
    """
    system = shutil.which("ffmpeg")
    if system:
        return str(Path(system).parent)
    try:
        import imageio_ffmpeg
        exe = Path(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        return None
    bin_dir = APP_DIR / ".bin"
    bin_dir.mkdir(exist_ok=True)
    link = bin_dir / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if not link.exists():
        try:
            link.symlink_to(exe)
        except OSError:
            shutil.copy2(exe, link)
    return str(bin_dir)


FFMPEG_DIR = find_ffmpeg()


def check_url(url):
    """Return a cleaned URL, or raise ValueError with a friendly message."""
    url = (url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("That doesn't look like a link. Paste the full address, "
                         "starting with https://")
    host = parsed.hostname.lower()
    if not any(host == s or host.endswith("." + s) for s in ALLOWED_SITES):
        raise ValueError("Only YouTube and Instagram links are supported.")
    return url


def friendly_error(exc):
    text = str(exc)
    for prefix in ("ERROR: ", "[youtube] ", "[Instagram] ", "[instagram] "):
        text = text.replace(prefix, "")
    low = text.lower()
    if "not a bot" in low:
        return ("YouTube is asking this computer to prove it isn't a bot. Wait a "
                "few minutes and try again; switching off a VPN usually helps.")
    if "login" in low or "sign in" in low or "private" in low or "cookies" in low:
        return ("This post needs you to be logged in (it may be private or "
                "age-restricted), so it can't be downloaded. Details: " + text)
    if "ffmpeg" in low:
        return "FFmpeg is missing or failed. Details: " + text
    return text


def base_options():
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "noprogress": True,
    }
    if FFMPEG_DIR:
        opts["ffmpeg_location"] = FFMPEG_DIR
    return opts


def get_info(url):
    with yt_dlp.YoutubeDL(base_options()) as ydl:
        info = ydl.extract_info(url, download=False)
    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise ValueError("Couldn't find a video in that link.")
        first = entries[0]
        count = len(entries)
    else:
        first, count = info, 1
    heights = sorted(
        {f["height"] for f in (first.get("formats") or [])
         if f.get("height") and f.get("vcodec") not in (None, "none")},
        reverse=True,
    )
    return {
        "title": info.get("title") or first.get("title") or "Untitled",
        "uploader": first.get("uploader") or first.get("channel") or "",
        "duration": first.get("duration"),
        "thumbnail": first.get("thumbnail"),
        "site": first.get("extractor_key") or "",
        "heights": heights,
        "items": count,
    }


# ---------------------------------------------------------------- download

def run_download(job_id, url, kind, quality):
    def update(**fields):
        with jobs_lock:
            jobs[job_id].update(fields)

    part = {"n": 0}

    def on_progress(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            update(
                status="downloading",
                percent=round(done / total * 100, 1) if total else None,
                downloaded=done,
                total=total,
                speed=d.get("speed"),
                eta=d.get("eta"),
                part=part["n"] + 1,
            )
        elif d["status"] == "finished":
            part["n"] += 1
            update(percent=100.0, speed=None, eta=None)

    def on_postprocess(d):
        if d["status"] == "started":
            label = "Converting to MP3" if kind == "mp3" else "Finishing up"
            update(status="processing", message=label)

    # Work in a private folder so half-finished files never show up in the
    # downloads folder and an existing file with the same name is never touched.
    work_dir = DOWNLOAD_DIR / f".working-{job_id[:8]}"

    opts = base_options()
    opts.update({
        "outtmpl": str(work_dir / "%(title).120B [%(id)s].%(ext)s"),
        "progress_hooks": [on_progress],
        "postprocessor_hooks": [on_postprocess],
        "windowsfilenames": True,
    })

    if kind == "mp3":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
             "preferredquality": quality},
            {"key": "FFmpegMetadata"},
        ]
    else:
        height = VIDEO_QUALITIES[quality]
        # Prefer H.264 video + AAC sound so the file plays everywhere
        # (QuickTime, iPhone, TVs). Resolution is matched first.
        sort = ["vcodec:h264", "acodec:m4a"]
        if height:
            sort.insert(0, f"res:{height}")
        opts["format"] = "bv*+ba/b"
        opts["format_sort"] = sort
        opts["merge_output_format"] = "mp4"
        opts["postprocessors"] = [
            {"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"},
            {"key": "FFmpegMetadata"},
        ]

    try:
        work_dir.mkdir(parents=True, exist_ok=True)
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
        want = ".mp3" if kind == "mp3" else ".mp4"
        names = []
        for src in sorted(work_dir.glob("*" + want)):
            dest = DOWNLOAD_DIR / src.name
            n = 1
            while dest.exists():
                dest = DOWNLOAD_DIR / f"{src.stem} ({n}){src.suffix}"
                n += 1
            shutil.move(str(src), str(dest))
            names.append(dest.name)
        if not names:
            raise RuntimeError("The download finished but no file was produced.")
        update(status="done", percent=100.0, files=names,
               folder=str(DOWNLOAD_DIR), message="Saved")
    except Exception as exc:  # noqa: BLE001 - show any failure to the user
        update(status="error", message=friendly_error(exc))
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# ---------------------------------------------------------------- web server

class Handler(BaseHTTPRequestHandler):
    server_version = "MediaDownloader/1.0"

    def log_message(self, *args):
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def is_local_request(self):
        """Refuse requests that other websites try to make to this app."""
        allowed = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        if self.headers.get("Host") not in allowed:
            return False
        origin = self.headers.get("Origin")
        return origin is None or urlparse(origin).netloc in allowed

    def do_GET(self):
        if not self.is_local_request():
            return self.send_json({"error": "Forbidden"}, 403)
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            body = (APP_DIR / "static" / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path.startswith("/api/progress/"):
            with jobs_lock:
                job = dict(jobs.get(path.rsplit("/", 1)[-1]) or {})
            if not job:
                return self.send_json({"error": "Unknown download"}, 404)
            self.send_json(job)
        elif path == "/api/status":
            self.send_json({"ffmpeg": bool(FFMPEG_DIR),
                            "folder": str(DOWNLOAD_DIR),
                            "ytdlp": yt_dlp.version.__version__})
        else:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        if not self.is_local_request():
            return self.send_json({"error": "Forbidden"}, 403)
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self.send_json({"error": "Bad request"}, 400)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(min(length, 65536)) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self.send_json({"error": "Bad request"}, 400)
        path = urlparse(self.path).path

        if path == "/api/info":
            try:
                self.send_json(get_info(check_url(data.get("url"))))
            except Exception as exc:  # noqa: BLE001
                self.send_json({"error": friendly_error(exc)}, 400)

        elif path == "/api/download":
            try:
                url = check_url(data.get("url"))
            except ValueError as exc:
                return self.send_json({"error": str(exc)}, 400)
            kind = data.get("format")
            quality = str(data.get("quality") or "")
            if kind == "mp4":
                quality = quality if quality in VIDEO_QUALITIES else "best"
            elif kind == "mp3":
                quality = quality if quality in AUDIO_QUALITIES else "192"
            else:
                return self.send_json({"error": "Choose MP4 or MP3."}, 400)
            if not FFMPEG_DIR:
                return self.send_json(
                    {"error": "FFmpeg was not found. Run start.command again, "
                              "or install it with: brew install ffmpeg"}, 400)
            job_id = uuid.uuid4().hex
            with jobs_lock:
                jobs[job_id] = {"status": "starting", "percent": 0,
                                "format": kind, "message": "Starting"}
            threading.Thread(target=run_download,
                             args=(job_id, url, kind, quality),
                             daemon=True).start()
            self.send_json({"id": job_id})

        elif path == "/api/open-folder":
            DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
            opener = {"darwin": "open", "win32": "explorer"}.get(sys.platform,
                                                                 "xdg-open")
            try:
                subprocess.Popen([opener, str(DOWNLOAD_DIR)])
                self.send_json({"ok": True})
            except OSError:
                self.send_json({"error": "Couldn't open the folder."}, 500)
        else:
            self.send_json({"error": "Not found"}, 404)


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    address = f"http://{HOST}:{PORT}"
    print(f"\n  Media Downloader is running at {address}")
    print(f"  Files are saved to: {DOWNLOAD_DIR}")
    if not FFMPEG_DIR:
        print("  WARNING: FFmpeg not found - downloads will not work.")
    print("  Keep this window open while you use it. Press Ctrl+C to quit.\n")
    if not os.environ.get("NO_BROWSER"):
        threading.Timer(0.6, webbrowser.open, args=(address,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")


if __name__ == "__main__":
    main()
