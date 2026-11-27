#!/usr/bin/env python3
"""Cut, hardware-downscale (540p) Pete the Cat with exact episode boundaries."""
import subprocess
import time
from pathlib import Path

OUT_DIR = Path("/Volumes/WD/Tangbox/PrimeKids/Pete the Cat/_staging")
OUT_DIR.mkdir(parents=True, exist_ok=True)
IMG_DIR = OUT_DIR / "_titlecards"
IMG_DIR.mkdir(parents=True, exist_ok=True)

JOBS = [
    {
        "source": "/Users/briantang/Downloads/Pete_The_Cate_S01E01.mp4",
        "season": 1,
        "cuts": [
            (1, 0.0, 1306.0),
            (2, 1306.0, 2615.5),
            (3, 2615.5, 3924.5),
            (4, 3924.5, 5234.5),
            (5, 5234.5, 6544.5),
            (6, 6544.5, 7853.5),
            (7, 7853.5, 9162.5),
            (8, 9162.5, 11074.2),
        ]
    },
    {
        "source": "/Users/briantang/Downloads/Pete_The_Cate_S02E01.mp4",
        "season": 2,
        "cuts": [
            (1, 0.0, 1301.0),
            (2, 1301.0, 2609.0),
            (3, 2609.0, 3911.0),
            (4, 3911.0, 5220.0),
            (5, 5220.0, 6528.5),
            (6, 6528.5, 7843.0),
            (7, 7843.0, 9096.5),
            (8, 9096.5, 10408.5),
            (9, 10408.5, 11730.0),
            (10, 11730.0, 13051.5),
            (11, 13051.5, 14365.5),
            (12, 14365.5, 15687.0),
        ]
    },
    {
        "source": "/Users/briantang/Downloads/Pete_The_Cat_S202E06.mp4",
        "season": 2,
        "cuts": [
            (13, 0.0, 1311.0),
            (14, 1311.0, 2637.0),
            (15, 2637.0, 3971.5),
            (16, 3971.5, 5306.0),
            (17, 5306.0, 6627.0),
            (18, 6627.0, 7949.6),
        ]
    }
]

def main():
    start_all = time.time()
    total_episodes = sum(len(j["cuts"]) for j in JOBS)
    done_count = 0

    print(f"Starting hardware downscale and cut with corrected boundaries for {total_episodes} episodes...")

    for job in JOBS:
        src = Path(job["source"])
        season = job["season"]
        if not src.exists():
            print(f"Source missing: {src}")
            continue

        for ep_num, start_t, end_t in job["cuts"]:
            ep_str = f"S{season:02d}E{ep_num:02d}"
            dst_file = OUT_DIR / f"Pete the Cat - {ep_str}.mp4"
            dur = end_t - start_t
            
            print(f"[{done_count+1}/{total_episodes}] Cutting {ep_str} ({start_t:.1f}s -> {end_t:.1f}s, dur {dur/60:.1f}m)...", flush=True)

            cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-ss", f"{start_t:.3f}", "-to", f"{end_t:.3f}",
                "-i", str(src),
                "-vf", "scale=960:540",
                "-c:v", "h264_videotoolbox", "-b:v", "1100k",
                "-c:a", "aac", "-b:a", "160k",
                str(dst_file)
            ]
            t0 = time.time()
            subprocess.run(cmd, check=True)
            elapsed = time.time() - t0
            print(f"    Done {ep_str} in {elapsed:.1f}s ({dst_file.stat().st_size / (1024*1024):.1f} MB)", flush=True)

            # Extract title card and head frame verification
            head_card = IMG_DIR / f"{ep_str}_head_bumper.jpg"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", "1", "-i", str(dst_file), "-vframes", "1", str(head_card)], check=False)

            done_count += 1

    print(f"\nAll {done_count} episodes cleanly cut with corrected boundaries in {time.time()-start_all:.1f}s!")

if __name__ == "__main__":
    main()
