# Media Downloader

A small app that runs on your own Mac and saves YouTube and Instagram videos as

- **MP4** – video with sound, or
- **MP3** – sound only.

You paste a link, pick the format and quality, and watch a progress bar. Files
land in `Downloads/Media Downloader`.

## Start it (macOS)

1. You need **Python 3.10 or newer**. Check with `python3 --version` in Terminal.
   If it's missing or older, install it from <https://www.python.org/downloads/>.
2. Double-click **`start.command`**.
   - The first time, macOS may say it can't be opened: right-click the file,
     choose **Open**, then **Open** again.
   - The first run takes a minute while it installs what it needs. Nothing is
     installed outside this folder.
3. Your browser opens at <http://127.0.0.1:8765>. Keep the Terminal window open
   while you use the app; close it (or press Ctrl+C) to quit.

Or from Terminal:

```bash
./start.command
```

## Using it

1. Paste a YouTube or Instagram link (video, Short, Reel or post).
2. Choose **MP4** or **MP3**.
3. Choose the quality:
   - MP4: Best available, 4K, 1440p, 1080p, 720p, 480p or 360p. The list
     shortens to what the video actually offers.
   - MP3: 320, 256, 192 or 128 kbps.
4. Click **Download**. Several downloads can run at once.

## Good to know

- Only public videos work. Private or login-only Instagram posts and
  age-restricted YouTube videos are refused.
- A link to a video inside a playlist downloads that one video, not the list.
- MP4 files use H.264 video with AAC sound where the site offers it, so they
  play in QuickTime and on iPhone. Above 1080p YouTube only offers other
  codecs, which play in VLC or a browser but may not play in QuickTime.
- YouTube and Instagram change often. `start.command` updates the download
  engine every time it starts, which fixes most "it stopped working" problems.
- The app listens only on your own computer (`127.0.0.1`) and refuses requests
  from other websites.
- Only download content you have the right to save: your own uploads, or
  content whose owner or licence allows it. Downloading may be against the
  sites' terms of service.

## Settings

Optional environment variables:

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `8765` | Port the app listens on |
| `DOWNLOAD_DIR` | `~/Downloads/Media Downloader` | Where files are saved |
| `NO_BROWSER` | unset | Set to `1` to stop the browser opening automatically |

## Open-source projects it uses

| Project | What it does here | Licence |
| --- | --- | --- |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Finds and downloads the video | Unlicense |
| [FFmpeg](https://github.com/FFmpeg/FFmpeg) | Converts to MP3, joins video and sound into MP4 | LGPL/GPL |
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | Supplies FFmpeg if it isn't already installed | BSD-2-Clause |
| [Deno](https://github.com/denoland/deno) | JavaScript runtime yt-dlp needs for YouTube | MIT |

They are installed by `start.command` into a `.venv` folder next to the app,
and are not copied into this repository.

## Files

- `app.py` – the local server and download logic
- `static/index.html` – the page you see in the browser
- `start.command` – macOS launcher (sets up and starts the app)
- `requirements.txt` – the dependencies listed above
