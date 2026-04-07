#!/usr/bin/env python3
"""
get_subtitles.py — Download missing English subtitles using OpenSubtitles.com API.

Usage:
  python3 ~/Downloads/get_subtitles.py
"""

import os
import re
import sys
import time
import shutil
from datetime import datetime
from pathlib import Path

import requests
from guessit import guessit

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

SCAN_DIRS = [
    Path.home() / "Downloads" / "Movie",
    Path.home() / "Downloads" / "TV Show",
]

VIDEO_EXTS = {".mkv", ".mp4", ".avi", ".mov", ".m4v"}
SUB_EXTS   = {".srt", ".vtt", ".ass", ".sub"}

API_BASE    = "https://api.opensubtitles.com/api/v1"
API_KEY     = os.environ.get("OPENSUBS_API_KEY", "")
API_USER    = os.environ.get("OPENSUBS_USERNAME", "")
API_PASS    = os.environ.get("OPENSUBS_PASSWORD", "")

# ---------------------------------------------------------------------------
# ANSI styling
# ---------------------------------------------------------------------------

class C:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    RED     = "\033[91m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    CYAN    = "\033[96m"
    WHITE   = "\033[97m"
    GRAY    = "\033[90m"
    BG_CYAN   = "\033[46m"
    BG_GREEN  = "\033[42m"
    BG_RED    = "\033[41m"
    BG_YELLOW = "\033[43m"
    BLACK     = "\033[30m"


def W():
    return min(shutil.get_terminal_size((80, 24)).columns, 90)


def timestamp():
    return datetime.now().strftime("%H:%M:%S")


# ---------------------------------------------------------------------------
# Box drawing
# ---------------------------------------------------------------------------

def box_top(w=None):
    w = w or W()
    return f"{C.GRAY}┌{'─' * (w - 2)}┐{C.RESET}"

def box_bottom(w=None):
    w = w or W()
    return f"{C.GRAY}└{'─' * (w - 2)}┘{C.RESET}"

def box_sep(w=None):
    w = w or W()
    return f"{C.GRAY}├{'─' * (w - 2)}┤{C.RESET}"

def box_line(content, w=None):
    w = w or W()
    # Strip ANSI to measure visible length
    visible = re.sub(r'\033\[[^m]*m', '', content)
    padding = w - 4 - len(visible)
    if padding < 0:
        padding = 0
    return f"{C.GRAY}│{C.RESET} {content}{' ' * padding} {C.GRAY}│{C.RESET}"

def box_empty(w=None):
    w = w or W()
    return f"{C.GRAY}│{' ' * (w - 2)}│{C.RESET}"

def box_header(title, accent_color=C.CYAN, w=None):
    w = w or W()
    return f"{C.GRAY}│{accent_color}▌{C.RESET} {C.BOLD}{C.WHITE}{title}{C.RESET}"


def stat_card(label, value, color=C.WHITE):
    inner_w = 14
    val_str = str(value)
    return (
        f"{C.GRAY}┌{'─' * inner_w}┐{C.RESET}\n"
        f"{C.GRAY}│{C.RESET}{color}{C.BOLD}{val_str:^{inner_w}}{C.RESET}{C.GRAY}│{C.RESET}\n"
        f"{C.GRAY}│{C.RESET}{C.DIM}{label:^{inner_w}}{C.RESET}{C.GRAY}│{C.RESET}\n"
        f"{C.GRAY}└{'─' * inner_w}┘{C.RESET}"
    )


def stat_cards_row(cards_data):
    """Render multiple stat cards side by side. cards_data: list of (label, value, color)."""
    card_lines = []
    for label, value, color in cards_data:
        card_lines.append(stat_card(label, value, color).split('\n'))

    rows = []
    for line_idx in range(4):
        row = "    ".join(card[line_idx] for card in card_lines)
        rows.append(f"  {row}")
    return '\n'.join(rows)


def progress_bar(current, total, width=30):
    filled = int(width * current / total) if total > 0 else 0
    bar = '█' * filled + '░' * (width - filled)
    pct = int(100 * current / total) if total > 0 else 0
    return f"{C.CYAN}{bar}{C.RESET} {C.BOLD}{C.WHITE}{pct}%{C.RESET}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def already_has_subtitle(video_path: Path):
    stem   = video_path.stem
    parent = video_path.parent
    for ext in SUB_EXTS:
        for candidate in (parent / (stem + ext), parent / (stem + ".en" + ext)):
            if candidate.exists():
                return True, candidate.name
    return False, ""


def friendly_name(path: Path) -> str:
    info = guessit(path.name)
    title = info.get("title", path.stem)
    year = info.get("year")
    season = info.get("season")
    episode = info.get("episode")

    if season is not None and episode is not None:
        return f"{title} S{season:02d}E{episode:02d}"
    elif year:
        return f"{title} ({year})"
    return title


def short_name(path: Path) -> str:
    base = Path.home() / "Downloads"
    try:
        return str(path.relative_to(base))
    except ValueError:
        return path.name


def collect_videos(scan_dirs):
    to_skip     = []
    to_download = []

    for root in scan_dirs:
        if not root.exists():
            continue
        for dirpath, _, filenames in os.walk(root):
            for filename in sorted(filenames):
                path = Path(dirpath) / filename
                if path.suffix.lower() not in VIDEO_EXTS:
                    continue
                has_sub, sub_name = already_has_subtitle(path)
                if has_sub:
                    to_skip.append((path, sub_name))
                else:
                    to_download.append(path)

    return to_skip, to_download


def parse_filename(path: Path):
    info = guessit(path.name)
    return {
        "title":   info.get("title", ""),
        "year":    info.get("year"),
        "season":  info.get("season"),
        "episode": info.get("episode"),
        "type":    info.get("type", "movie"),
    }


# ---------------------------------------------------------------------------
# OpenSubtitles.com API
# ---------------------------------------------------------------------------

def api_headers():
    return {
        "Api-Key": API_KEY,
        "Content-Type": "application/json",
        "User-Agent": "subliminal v2.6",
    }


_token = None

def api_login():
    global _token
    if _token:
        return _token

    r = requests.post(f"{API_BASE}/login", json={
        "username": API_USER,
        "password": API_PASS,
    }, headers=api_headers(), timeout=15)

    if r.status_code == 200:
        _token = r.json().get("token", "")
        return _token
    else:
        return ""


def search_subtitles(title, year=None, season=None, episode=None):
    params = {
        "query": title,
        "languages": "en",
    }
    if year:
        params["year"] = year
    if season is not None:
        params["season_number"] = season
    if episode is not None:
        params["episode_number"] = episode

    try:
        r = requests.get(f"{API_BASE}/subtitles", params=params,
                         headers=api_headers(), timeout=15)
    except requests.RequestException as exc:
        return [], str(exc)

    if r.status_code != 200:
        return [], f"API error {r.status_code}: {r.text[:200]}"

    data = r.json().get("data", [])
    results = []
    for item in data:
        attrs = item.get("attributes", {})
        files = attrs.get("files", [])
        if not files:
            continue
        results.append({
            "file_id":        files[0].get("file_id"),
            "release":        attrs.get("release", ""),
            "download_count": attrs.get("download_count", 0),
            "from_trusted":   attrs.get("from_trusted", False),
        })

    results.sort(key=lambda x: x["download_count"], reverse=True)
    return results, None


def download_subtitle(file_id, save_path: Path):
    token = api_login()
    if not token:
        return False, "Login failed"

    headers = api_headers()
    headers["Authorization"] = f"Bearer {token}"

    try:
        r = requests.post(f"{API_BASE}/download", json={"file_id": file_id},
                          headers=headers, timeout=15)
    except requests.RequestException as exc:
        return False, str(exc)

    if r.status_code != 200:
        return False, f"API error {r.status_code}: {r.text[:200]}"

    link = r.json().get("link", "")
    if not link:
        return False, "No download link"

    try:
        sub_r = requests.get(link, timeout=15)
    except requests.RequestException as exc:
        return False, f"Fetch failed: {exc}"

    if sub_r.status_code != 200:
        return False, f"Fetch error: {sub_r.status_code}"

    save_path.write_bytes(sub_r.content)
    return True, str(save_path.name)


# ---------------------------------------------------------------------------
# Process
# ---------------------------------------------------------------------------

def process_one(path: Path):
    info = parse_filename(path)
    title = info["title"]
    if not title:
        return False, "Could not parse title"

    results, err = search_subtitles(
        title,
        year=info["year"],
        season=info["season"],
        episode=info["episode"],
    )

    if err:
        return False, f"Search error: {err}"
    if not results:
        return False, "No subtitles found"

    save_path = path.parent / (path.stem + ".en.srt")
    return download_subtitle(results[0]["file_id"], save_path)


def manual_search_and_download(path: Path, query: str):
    ep_match = re.search(r'[Ss](\d{1,2})[Ee](\d{1,2})', query)
    season = episode = None
    year = None

    if ep_match:
        title   = query[:ep_match.start()].strip()
        season  = int(ep_match.group(1))
        episode = int(ep_match.group(2))
    else:
        year_match = re.search(r'\((\d{4})\)\s*$', query)
        if year_match:
            title = query[:year_match.start()].strip()
            year  = int(year_match.group(1))
        else:
            title = query.strip()

    results, err = search_subtitles(title, year=year, season=season, episode=episode)

    if err:
        return False, f"Search error: {err}"
    if not results:
        return False, "No results"

    w = W()
    print(box_line(f"{C.DIM}Found {len(results)} result(s):{C.RESET}", w))
    show = results[:3]
    for i, r in enumerate(show, 1):
        trusted = f" {C.GREEN}★{C.RESET}" if r["from_trusted"] else ""
        print(box_line(f"  {C.CYAN}{i}.{C.RESET} {r['release'][:55]}  {C.DIM}({r['download_count']} dl){C.RESET}{trusted}", w))

    try:
        pick = input(f"  {C.GRAY}│{C.RESET} {C.DIM}Pick 1-{len(show)} [default: 1]:{C.RESET} ").strip()
    except (EOFError, KeyboardInterrupt):
        return False, "Cancelled"

    idx = 0
    if pick and pick.isdigit():
        idx = int(pick) - 1
        if idx < 0 or idx >= len(show):
            idx = 0

    save_path = path.parent / (path.stem + ".en.srt")
    return download_subtitle(show[idx]["file_id"], save_path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    w = W()

    if not API_KEY or not API_USER or not API_PASS:
        print()
        print(f"{C.RED}{C.BOLD}Missing credentials.{C.RESET}")
        print()
        print(f"Set these environment variables before running:")
        print(f"  {C.CYAN}OPENSUBS_API_KEY{C.RESET}    — get one at https://www.opensubtitles.com/en/consumers")
        print(f"  {C.CYAN}OPENSUBS_USERNAME{C.RESET}   — your opensubtitles.com username")
        print(f"  {C.CYAN}OPENSUBS_PASSWORD{C.RESET}   — your opensubtitles.com password")
        print()
        print(f"Example:")
        print(f'  OPENSUBS_API_KEY="xxx" OPENSUBS_USERNAME="user" OPENSUBS_PASSWORD="pass" python3 get_subtitles.py')
        print()
        return

    # ── Banner ──
    print()
    print(box_top(w))
    print(box_empty(w))
    title_text = f"{C.BOLD}{C.CYAN}SUBTITLE DOWNLOADER{C.RESET}"
    print(box_line(f"       {title_text}           {C.DIM}{C.BG_CYAN}{C.BLACK} ACTIVE {C.RESET}", w))
    print(box_line(f"       {C.DIM}Powered by OpenSubtitles.com{C.RESET}", w))
    print(box_empty(w))

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(box_line(f"{C.DIM}Session: {now}                         System: ONLINE{C.RESET}", w))
    print(box_bottom(w))

    # ── Menu ──
    print()
    print(box_top(w))
    print(box_line(f"{C.CYAN}▌{C.RESET} {C.BOLD}{C.WHITE}SELECT TARGET{C.RESET}", w))
    print(box_sep(w))
    print(box_empty(w))
    print(box_line(f"  {C.CYAN}{C.BOLD}[1]{C.RESET}  Movies only", w))
    print(box_line(f"  {C.CYAN}{C.BOLD}[2]{C.RESET}  TV shows only", w))
    print(box_line(f"  {C.CYAN}{C.BOLD}[3]{C.RESET}  Both", w))
    print(box_empty(w))
    print(box_bottom(w))

    try:
        choice = input(f"\n  {C.CYAN}>{C.RESET} {C.BOLD}").strip()
        print(C.RESET, end="")
    except (EOFError, KeyboardInterrupt):
        print(f"\n{C.DIM}  Cancelled.{C.RESET}")
        return

    movie_dir = Path.home() / "Downloads" / "Movie"
    tv_dir    = Path.home() / "Downloads" / "TV Show"

    if choice == "1":
        scan_dirs = [movie_dir]
        scan_label = "MOVIES"
    elif choice == "2":
        scan_dirs = [tv_dir]
        scan_label = "TV SHOWS"
    elif choice == "3":
        scan_dirs = [movie_dir, tv_dir]
        scan_label = "MOVIES & TV SHOWS"
    else:
        print(f"\n  {C.RED}● Invalid choice.{C.RESET}")
        return

    # ── Phase 1: Scan ──
    print()
    print(box_top(w))
    print(box_line(f"{C.CYAN}▌{C.RESET} {C.BOLD}{C.WHITE}SCANNING {scan_label}{C.RESET}", w))
    print(box_sep(w))

    to_skip, to_download = collect_videos(scan_dirs)

    if to_skip:
        print(box_line(f"{C.DIM}Already have subtitles: {len(to_skip)}{C.RESET}", w))
        for path, sub in to_skip:
            print(box_line(f"  {C.GRAY}● {friendly_name(path)}{C.RESET}", w))
        print(box_sep(w))

    if not to_download:
        print(box_line(f"{C.GREEN}● All videos already have subtitles!{C.RESET}", w))
        print(box_bottom(w))
        return

    print(box_line(f"{C.BOLD}{C.WHITE}Need subtitles: {len(to_download)} file(s){C.RESET}", w))
    print(box_sep(w))

    for i, path in enumerate(to_download, 1):
        name = friendly_name(path)
        num = f"{C.CYAN}{i:3}{C.RESET}"
        print(box_line(f"  {num}  {C.WHITE}{name}{C.RESET}", w))

    print(box_bottom(w))

    # ── Phase 2: Download ──
    print()
    print(box_top(w))
    print(box_line(f"{C.CYAN}▌{C.RESET} {C.BOLD}{C.WHITE}DOWNLOADING SUBTITLES{C.RESET}", w))
    print(box_sep(w))

    downloaded = []
    not_found  = []
    errors     = []
    total      = len(to_download)

    for i, path in enumerate(to_download, 1):
        name = friendly_name(path)
        bar  = progress_bar(i, total, width=20)
        ts   = timestamp()

        print(box_line(f"{bar}  {C.BOLD}{C.WHITE}{name}{C.RESET}", w))

        ok, detail = process_one(path)

        if ok:
            print(box_line(f"  {C.GREEN}●{C.RESET} {C.GREEN}Downloaded{C.RESET}  {C.DIM}[{ts}]{C.RESET}", w))
            downloaded.append(path)
        else:
            print(box_line(f"  {C.YELLOW}●{C.RESET} {C.YELLOW}{detail}{C.RESET}  {C.DIM}[{ts}]{C.RESET}", w))
            not_found.append(path)

        time.sleep(0.3)

    print(box_bottom(w))

    # ── Phase 3: Interactive fallback ──
    if not_found:
        print()
        print(box_top(w))
        print(box_line(f"{C.YELLOW}▌{C.RESET} {C.BOLD}{C.WHITE}MANUAL SEARCH — {len(not_found)} file(s) need help{C.RESET}", w))
        print(box_sep(w))
        print(box_line(f"{C.DIM}Type a title to search. Formats:{C.RESET}", w))
        print(box_line(f"{C.DIM}  Movie Title           basic search{C.RESET}", w))
        print(box_line(f"{C.DIM}  Movie Title (2024)     with year{C.RESET}", w))
        print(box_line(f"{C.DIM}  Show Name S03E05       TV episode{C.RESET}", w))
        print(box_line(f"{C.DIM}  Enter = skip, q = skip all{C.RESET}", w))
        print(box_sep(w))

        remaining = []

        for path in not_found:
            name = friendly_name(path)
            print(box_line(f"{C.YELLOW}●{C.RESET} {C.BOLD}{C.WHITE}{name}{C.RESET}", w))
            print(box_line(f"  {C.DIM}{short_name(path)}{C.RESET}", w))

            while True:
                try:
                    query = input(f"  {C.GRAY}│{C.RESET} {C.CYAN}>{C.RESET} {C.BOLD}").strip()
                    print(C.RESET, end="")
                except (EOFError, KeyboardInterrupt):
                    query = "q"

                if query.lower() == "q":
                    remaining.append(path)
                    idx = not_found.index(path)
                    remaining.extend(not_found[idx + 1:])
                    not_found = []
                    print(box_line(f"{C.DIM}Skipping remaining files.{C.RESET}", w))
                    break

                if not query:
                    remaining.append(path)
                    break

                ok, detail = manual_search_and_download(path, query)

                if ok:
                    print(box_line(f"  {C.GREEN}●{C.RESET} {C.GREEN}Downloaded!{C.RESET}  {C.DIM}({detail}){C.RESET}", w))
                    downloaded.append(path)
                    break
                else:
                    print(box_line(f"  {C.YELLOW}●{C.RESET} {C.YELLOW}{detail}{C.RESET}", w))
                    print(box_line(f"  {C.DIM}Try again or Enter to skip.{C.RESET}", w))

            if not not_found:
                break

        not_found = remaining
        print(box_bottom(w))

    # ── Phase 4: Summary ──
    print()
    print(box_top(w))
    print(box_line(f"{C.CYAN}▌{C.RESET} {C.BOLD}{C.WHITE}OPERATION SUMMARY{C.RESET}", w))
    print(box_sep(w))
    print(box_empty(w))

    # Stats cards
    cards = [
        ("Skipped", len(to_skip), C.GRAY),
        ("Downloaded", len(downloaded), C.GREEN),
        ("Not Found", len(not_found), C.YELLOW),
        ("Errors", len(errors), C.RED),
    ]
    print(stat_cards_row(cards))

    print(box_empty(w))
    print(box_sep(w))

    # Downloaded list
    if downloaded:
        print(box_line(f"{C.GREEN}▌{C.RESET} {C.BOLD}{C.GREEN}DOWNLOADED SUBTITLES{C.RESET}", w))
        print(box_sep(w))
        for p in downloaded:
            name = friendly_name(p)
            srt  = p.stem + ".en.srt"
            print(box_line(f"  {C.GREEN}●{C.RESET} {C.BOLD}{C.WHITE}{name}{C.RESET}", w))
            print(box_line(f"    {C.DIM}→ {srt}{C.RESET}", w))
        print(box_sep(w))

    # Not found list
    if not_found:
        print(box_line(f"{C.YELLOW}▌{C.RESET} {C.BOLD}{C.YELLOW}NOT FOUND / SKIPPED{C.RESET}", w))
        print(box_sep(w))
        for p in not_found:
            name = friendly_name(p)
            print(box_line(f"  {C.YELLOW}●{C.RESET} {name}", w))
        print(box_sep(w))

    # Errors list
    if errors:
        print(box_line(f"{C.RED}▌{C.RESET} {C.BOLD}{C.RED}ERRORS{C.RESET}", w))
        print(box_sep(w))
        for p, e in errors:
            name = friendly_name(p)
            print(box_line(f"  {C.RED}●{C.RESET} {name}  {C.DIM}{e}{C.RESET}", w))
        print(box_sep(w))

    # Footer
    print(box_empty(w))
    if not not_found and not errors:
        print(box_line(f"{C.GREEN}{C.BOLD}● OPERATION COMPLETE{C.RESET}  {C.DIM}All subtitles acquired.{C.RESET}", w))
    else:
        print(box_line(f"{C.DIM}Tip: Re-run to retry missing files, or use manual search.{C.RESET}", w))
    print(box_empty(w))
    print(box_bottom(w))
    print()


if __name__ == "__main__":
    main()
