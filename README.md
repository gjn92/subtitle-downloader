# Subtitle Downloader

A CLI tool that automatically downloads English subtitles for your movie and TV show collection.

![Python](https://img.shields.io/badge/Python-3.9+-blue) ![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Linux-lightgrey) ![API](https://img.shields.io/badge/API-OpenSubtitles.com-cyan)

## Features

- Scans your movie and TV show folders recursively
- Auto-downloads English `.srt` subtitles using the OpenSubtitles.com API
- Skips files that already have subtitles
- Interactive manual search fallback for misses
- Dark, tactical CLI interface with progress bars and status indicators
- Idempotent — safe to re-run anytime

## Screenshot

```
┌───────────────────────────────────────────────────────────┐
│ ▌ DOWNLOADING SUBTITLES                                   │
├───────────────────────────────────────────────────────────┤
│ ████████████████░░░░ 83%  Heretic (2024)                  │
│   ● Downloaded  [21:20:43]                                │
│ ████████████████████ 100%  Juror 2 (2024)                 │
│   ● Downloaded  [21:20:45]                                │
└───────────────────────────────────────────────────────────┘
```

## Setup

### 1. Install dependencies

```bash
pip3 install requests guessit
```

### 2. Get a free OpenSubtitles.com API key

1. Create a free account at [opensubtitles.com](https://www.opensubtitles.com)
2. Go to [API Consumers](https://www.opensubtitles.com/en/consumers) and generate an API key

### 3. Run

```bash
OPENSUBS_API_KEY="your_api_key" \
OPENSUBS_USERNAME="your_username" \
OPENSUBS_PASSWORD="your_password" \
python3 get_subtitles.py
```

## Usage

The script will:

1. Ask you to choose: **Movies only**, **TV shows only**, or **Both**
2. Scan your folders and show what needs subtitles
3. Auto-download subtitles one by one with a progress bar
4. For any misses, offer an interactive manual search where you can type the correct title

### Manual search formats

| Format | Example | Use case |
|--------|---------|----------|
| `Title` | `Heretic` | Basic search |
| `Title (year)` | `Heretic (2024)` | Narrow by year |
| `Show S03E05` | `Schitts Creek S03E05` | TV episode |

## Configuration

By default, the script scans:

- `~/Downloads/Movie/`
- `~/Downloads/TV Show/`

Edit the `SCAN_DIRS` list at the top of `get_subtitles.py` to change these paths.

## macOS App Bundle

To run this as a clickable app on macOS:

1. Create the `.app` structure:
```bash
mkdir -p "Subtitle Downloader.app/Contents/MacOS"
mkdir -p "Subtitle Downloader.app/Contents/Resources"
cp get_subtitles.py "Subtitle Downloader.app/Contents/Resources/"
```

2. See the repo wiki or create a `launcher` script and `Info.plist` to wire it up.

## License

MIT
