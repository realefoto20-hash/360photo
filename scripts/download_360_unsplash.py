"""#!/usr/bin/env python3
"""


"""download_360_unsplash.py

Simple script to batch-download permissively-licensed 360/equirectangular images from Unsplash using their API.

Usage:
  export UNSPLASH_ACCESS_KEY=your_access_key
  python3 scripts/download_360_unsplash.py --query "360 panorama" --pages 2 --per-page 30 --outdir "data/unsplash"

Notes:
- You must provide an Unsplash access key via the UNSPLASH_ACCESS_KEY environment variable or via --access-key.
- Unsplash photos are covered by the Unsplash License (permissive for most uses). Confirm licensing for each image if you plan commercial distribution.
- The script filters downloaded images by approximate equirectangular ratio (default tolerance 0.15 around 2:1).
"""

import os
import sys
import time
import math
import argparse
import logging
import requests
from io import BytesIO
try:
    from PIL import Image
except Exception:
    Image = None

def is_equirectangular(img_bytes, ratio=2.0, tol=0.15):
    """Return True if image has approximately the given width/height ratio.

    img_bytes: raw bytes of the image file
    ratio: expected width/height ratio (default 2.0 for equirectangular)
    tol: relative tolerance (e.g., 0.15 means 15% tolerance)
    """
    if Image is None:
        return True
    try:
        img = Image.open(BytesIO(img_bytes))
        w, h = img.size
        if h == 0:
            return False
        r = w / h
        return abs(r - ratio) <= ratio * tol
    except Exception:
        return False

def download_url(url, headers=None, timeout=20):
    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    return resp.content

def main():
    parser = argparse.ArgumentParser(description="Batch-download 360/equirectangular images from Unsplash")
    parser.add_argument("--query", default="360 panorama", help="Search query (default: '360 panorama')")
    parser.add_argument("--per-page", type=int, default=30, dest="per_page", help="Results per page (max 30)")
    parser.add_argument("--pages", type=int, default=1, help="Number of pages to fetch")
    parser.add_argument("--outdir", default="data/unsplash", help="Output directory")
    parser.add_argument("--access-key", default=None, help="Unsplash access key (can also be set via UNSPLASH_ACCESS_KEY env var)")
    parser.add_argument("--min-width", type=int, default=2000, help="Minimum width for downloaded images (pixels)")
    parser.add_argument("--ratio", type=float, default=2.0, help="Expected width/height ratio for equirectangular images")
    parser.add_argument("--tol", type=float, default=0.15, help="Relative tolerance for ratio")
    parser.add_argument("--sleep", type=float, default=1.0, help="Seconds to sleep between API requests to avoid rate limits")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s: %(message)s")

    access_key = args.access_key or os.environ.get("UNSPLASH_ACCESS_KEY")
    if not access_key:
        logging.error("Unsplash access key not provided. Set UNSPLASH_ACCESS_KEY or use --access-key.")
        sys.exit(1)

    os.makedirs(args.outdir, exist_ok=True)

    session = requests.Session()
    session.headers.update({"Accept-Version": "v1", "Authorization": f"Client-ID {access_key}"})

    downloaded = 0
    page = 1
    for p in range(1, args.pages + 1):
        params = {"query": args.query, "page": p, "per_page": args.per_page}
        search_url = "https://api.unsplash.com/search/photos"
        logging.info(f"Searching Unsplash: query={args.query!r} page={p} per_page={args.per_page}")
        try:
            r = session.get(search_url, params=params, timeout=20)
            r.raise_for_status()
        except Exception as e:
            logging.error(f"API request failed: {e}")
            break

        data = r.json()
        results = data.get("results", [])
        if not results:
            logging.info("No results on this page. Stopping.")
            break

        for item in results:
            img_id = item.get("id")
            urls = item.get("urls", {})
            url = urls.get("raw") or urls.get("full") or urls.get("regular")
            if not url:
                logging.debug(f"No usable URL for image {img_id}")
                continue

            download_url_str = url
            if "raw" in url:
                download_url_str = f"{url}&w={args.min_width}&fm=jpg&q=85"

            try:
                img_bytes = download_url(download_url_str, headers=None)
            except Exception as e:
                logging.warning(f"Failed to download {img_id}: {e}")
                continue

            if Image is not None:
                try:
                    img = Image.open(BytesIO(img_bytes))
                    w, h = img.size
                    if w < args.min_width:
                        logging.info(f"Skipping {img_id}: width {w} < min_width {args.min_width}")
                        continue
                except Exception:
                    logging.debug("Could not open image for size check; proceeding")

            if not is_equirectangular(img_bytes, ratio=args.ratio, tol=args.tol):
                logging.info(f"Skipping {img_id}: not approximately {args.ratio}:1 ratio")
                continue

            filename = os.path.join(args.outdir, f"{img_id}.jpg")
            try:
                with open(filename, "wb") as f:
                    f.write(img_bytes)
                downloaded += 1
                logging.info(f"Saved {filename}")
            except Exception as e:
                logging.warning(f"Failed to save {img_id}: {e}")

        logging.debug(f"Sleeping {args.sleep}s to respect rate limits")
        time.sleep(args.sleep)

    logging.info(f"Done. Downloaded {downloaded} images to {args.outdir}")


if __name__ == "__main__":
    main()