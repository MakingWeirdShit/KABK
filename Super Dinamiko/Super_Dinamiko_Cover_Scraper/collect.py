from argparse import ArgumentParser
from collections import Counter
from contextlib import contextmanager
import csv
from dataclasses import asdict
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError

from PIL import Image, ImageOps

from outfits import OutfitRanker
from sources import (
    HERE, SKEMPI, Web, archival_releases, discover_connection, load_starters,
    relevant_year, skempi_album, skempi_artist, skempi_sitemap, skempi_url,
)


PHOTO_FOLDERS = ("Likely outfits", "Review")
Image.MAX_IMAGE_PIXELS = 30_000_000


@contextmanager
def one_run(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "run.lock").open("a+b") as file:
        file.seek(0)
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Catalog:
    def __init__(self, output):
        self.output = output
        self.work = output / ".work"
        self.state_path = self.work / "catalog.json"
        self.csv_path = output / "album_covers.csv"
        self.warning_path = output / "search_log.txt"
        self.errors = []
        for folder in PHOTO_FOLDERS:
            (output / folder).mkdir(parents=True, exist_ok=True)
        if self.state_path.exists():
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        else:
            self.state = {"artists": {}, "records": {}, "assets": {}, "images": {}}
        self.artists = self.state["artists"]
        self.records = self.state["records"]
        self.assets = self.state["assets"]
        self.images = self.state["images"]

    def warn(self, message):
        print(f"  {message}", flush=True)
        self.errors.append(message)

    def save(self):
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        temporary.replace(self.state_path)

    def add(self, release):
        if not relevant_year(release.year):
            return
        key = release.url if release.source == "Skempi" else f"{release.url}|{release.artist}|{release.title}"
        existing = self.records.get(key)
        if existing and existing["image"] and not release.image:
            return
        self.records[key] = asdict(release)

    def write_report(self):
        ordered = sorted(self.records.values(), key=record_order)
        columns = ["release_year", "artist", "release", "result", "image_file", "width", "height", "source",
                   "source_url", "cover_url", "year_basis", "historical_years", "papiamentu_evidence",
                   "curacao_connection", "notes"]
        counts = Counter()
        temporary = self.csv_path.with_suffix(".tmp")
        try:
            with temporary.open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(columns)
                for row in ordered:
                    asset = self.assets.get(self.images.get(row["image"]), {})
                    outcome = asset.get("category") or ("Download pending" if row["image"] else "Source lead")
                    counts[outcome] += 1
                    values = [row["year"] or "", row["artist"], row["title"], outcome, asset.get("file", ""),
                              asset.get("width", ""), asset.get("height", ""), row["source"], row["url"],
                              asset.get("download_url", row["image"]), row["year_from"], row.get("historical_years", ""), row["language"],
                              row["connection"], " | ".join(filter(None, (row["notes"], asset.get("reason"))))]
                    writer.writerow(csv_value(value) for value in values)
            temporary.replace(self.csv_path)
        except PermissionError:
            alternate = self.csv_path.with_name("album_covers_updated.csv")
            temporary.replace(alternate)
            self.warn(f"The CSV was open. This run wrote {alternate.name}.")
        self.warning_path.write_text("\n".join(self.errors) + "\n" if self.errors else "No errors in this run.\n",
                                     encoding="utf-8-sig")
        return counts


def csv_value(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def record_order(row):
    return row["year"] or 9999, row["artist"].casefold(), row["title"].casefold()


def fetch_artist(web, catalog, url, evidence=None):
    status = catalog.artists.get(url)
    if status == "included" or (status == "unconfirmed" and not evidence):
        return
    try:
        name, bio, releases, tracks = skempi_artist(web.get(url))
    except (OSError, ValueError) as error:
        if isinstance(error, HTTPError) and error.code == 429:
            raise
        catalog.warn(f"Could not read {url}: {error}")
        return
    if evidence:
        language, connection = evidence
    else:
        language, connection = discover_connection(bio, [release.title for release in releases], tracks)
    if not language:
        catalog.artists[url] = "unconfirmed"
        return
    print(f"  {name} — {len(releases)} releases listed", flush=True)
    complete = True
    for release in releases:
        release.language = language
        release.connection = connection
        if release.title.casefold().startswith("top 50 tumbanan 1944"):
            release.historical_years = "1944–1960"
            release.notes = "Years in the compilation title refer to the music. The artwork is undated."
        if not release.image:
            try:
                album, _ = skempi_album(web.get(release.url), release.url)
                release.image = album.image
                release.artist = album.artist or release.artist
                release.year = album.year or release.year
            except (OSError, ValueError) as error:
                if isinstance(error, HTTPError) and error.code == 429:
                    raise
                catalog.warn(f"Could not read {release.url}: {error}")
                complete = False
        catalog.add(release)
    catalog.artists[url] = "included" if complete else "incomplete"
    catalog.save()


def fetch_manual_links(web, catalog, link_file):
    if not link_file.is_file():
        return
    user_scope = ("Papiamentu repertoire supplied by user", "Curaçao connection supplied by user")
    for line in link_file.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        artist_url = skempi_url(line, "artist")
        album_url = skempi_url(line, "album")
        if artist_url:
            fetch_artist(web, catalog, artist_url, user_scope)
        elif album_url:
            try:
                release, _ = skempi_album(web.get(album_url), album_url)
                release.language, release.connection = user_scope
                catalog.add(release)
            except (OSError, ValueError) as error:
                catalog.warn(f"Could not read {album_url}: {error}")
        else:
            catalog.warn(f"Expected a Skempi artist or album link on this line: {line}")


def scan_skempi(web, catalog, count):
    try:
        urls = skempi_sitemap(web)
    except (OSError, ValueError, SyntaxError) as error:
        catalog.warn(f"Could not read Skempi's artist sitemap: {error}")
        return
    # Give recent or failed pages a later chance without restarting the scan.
    finished = ("included", "unconfirmed")
    pending = [url for url in urls if catalog.artists.get(url) not in finished]
    pending.sort(key=lambda url: catalog.state.get("attempts", {}).get(url, 0))
    print(f"Searching {min(count, len(pending))} of {len(pending)} remaining Skempi artist pages.", flush=True)
    attempts = catalog.state.setdefault("attempts", {})
    for index, url in enumerate(pending[:count], 1):
        if index % 10 == 1:
            print(f"  Checking artist page {index}/{min(count, len(pending))}", flush=True)
            catalog.save()
        fetch_artist(web, catalog, url)
        if catalog.artists.get(url) not in finished:
            attempts[url] = attempts.get(url, 0) + 1


def decode_photo(blob):
    with Image.open(BytesIO(blob)) as opened:
        if opened.format not in {"JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF"}:
            raise ValueError(f"Unsupported image type {opened.format}")
        image = ImageOps.exif_transpose(opened)
        if min(image.size) < 50:
            raise ValueError("The image is too small to be a cover")
        if "A" in image.getbands() or "transparency" in image.info:
            rgba = image.convert("RGBA")
            rgb = Image.new("RGB", rgba.size, (247, 245, 240))
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            return rgb
        return image.convert("RGB")


def read_cover(web, row):
    last_error = None
    for url in dict.fromkeys(filter(None, [row["image"], row["small_image"]])):
        try:
            return decode_photo(web.get(url)), url
        except HTTPError as error:
            if error.code == 429:
                raise
            last_error = error
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            last_error = error
    raise ValueError(str(last_error or "No cover image given"))


def image_name(row, digest):
    label = f"{row['year'] or 'Undated'} - {row['artist']} - {row['title']}"
    label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", label)
    label = re.sub(r"\s+", " ", label).strip(" .")
    return f"{label[:95].rstrip(' .')} [{digest[:10]}].jpg"


def save_photo(image, path):
    temporary = path.with_suffix(".tmp")
    try:
        image.save(temporary, format="JPEG", quality=94, subsampling=0, optimize=True)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def get_asset(catalog, key):
    asset = catalog.assets.get(key)
    if asset and (not asset["file"] or (catalog.output / asset["file"]).is_file()):
        return asset
    return None


def collect_covers(web, catalog, ranker):
    queue = sorted(catalog.records.values(), key=record_order)
    pending = []
    queued = set()
    for row in queue:
        url = row["image"]
        if not url or url in queued:
            continue
        asset = get_asset(catalog, catalog.images.get(url))
        if not asset or (ranker and not asset["ranked"]):
            pending.append(row)
            queued.add(url)
    print(f"\nChecking {len(pending)} new or unscored cover images.", flush=True)
    for index, row in enumerate(pending, 1):
        if index == 1 or index % 10 == 0:
            print(f"  Covers {index}/{len(pending)} — {row['artist']}, {row['title']}", flush=True)
            catalog.save()
        old_key = catalog.images.get(row["image"])
        old_asset = get_asset(catalog, old_key)
        try:
            if old_asset and old_asset["file"]:
                with Image.open(catalog.output / old_asset["file"]) as saved:
                    image = saved.convert("RGB")
                download_url = old_asset["download_url"]
                digest = old_key
            else:
                image, download_url = read_cover(web, row)
                digest = hashlib.sha256(f"{image.size}:".encode() + image.tobytes()).hexdigest()
        except HTTPError as error:
            catalog.warn(f"Cover for {row['title']} ({row['url']}): {error}")
            if error.code == 429:
                catalog.warn("A source asked for a pause. Start again later to resume the downloads.")
                break
            continue
        except (OSError, ValueError) as error:
            catalog.warn(f"Cover for {row['title']} ({row['url']}): {error}")
            continue
        previous = get_asset(catalog, digest)
        if previous and (previous["ranked"] or not ranker):
            catalog.images[row["image"]] = digest
            continue
        if ranker:
            try:
                category, _, reason = ranker.rank(image)
                ranked = True
            except Exception as error:
                category, reason, ranked = "Review", "Comparison failed for this image", False
                catalog.warn(f"Outfit check for {row['title']}: {error}")
        else:
            category, reason, ranked = "Review", "Outfit model unavailable during this run", False
        relative = ""
        if previous and category == "Skipped":
            category, reason = "Review", "Previously downloaded. Model saw little sign of a visible outfit."
        if category in PHOTO_FOLDERS:
            relative = (Path(category) / image_name(row, digest)).as_posix()
            path = catalog.output / relative
            if previous and previous["file"]:
                existing = catalog.output / previous["file"]
                relative = (Path(category) / existing.name).as_posix()
                destination = catalog.output / relative
                if existing != destination:
                    existing.replace(destination)
            elif not path.is_file():
                save_photo(image, path)
        catalog.images[row["image"]] = digest
        catalog.assets[digest] = {"category": category, "reason": reason, "ranked": ranked, "file": relative,
                                  "width": image.width, "height": image.height, "download_url": download_url}


def run(args, catalog):
    web = Web()
    if args.starters:
        print("Reading starter artist discographies and archive references.", flush=True)
        for url, language, connection in load_starters()[:args.starters]:
            fetch_artist(web, catalog, SKEMPI + "/artist/" + url, (language, connection))
    for release in archival_releases():
        catalog.add(release)
    fetch_manual_links(web, catalog, args.links)
    if args.more:
        scan_skempi(web, catalog, args.more)

    if not any(row["image"] for row in catalog.records.values()):
        catalog.warn("No cover URLs were available this run. See search_log.txt for source errors.")
        return
    ranker = None
    if not args.review_only:
        try:
            ranker = OutfitRanker(catalog.work)
        except Exception as error:
            # Collection remains usable if Windows cannot load the model.
            catalog.warn(f"The outfit model could not start. New images will go to Review. {error}")
    collect_covers(web, catalog, ranker)


def main():
    parser = ArgumentParser(description="Download Curaçao Papiamentu record covers for Super Dinamiko.")
    parser.add_argument("--output", type=Path, default=HERE / "Covers")
    parser.add_argument("--links", type=Path, default=HERE / "Add_Skempi_links.txt")
    parser.add_argument("--more", type=int, default=0, help="Scan this many additional Skempi artist pages")
    parser.add_argument("--starters", type=int, default=10_000, help="Limit how many starter profiles to open")
    parser.add_argument("--review-only", action="store_true", help="Download without the outfit model")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        with one_run(args.output / ".work"):
            catalog = Catalog(args.output)
            try:
                run(args, catalog)
            except KeyboardInterrupt:
                print("\nStopped. Saving what has been collected so far.", flush=True)
            except HTTPError as error:
                if error.code != 429:
                    raise
                catalog.warn("A source asked for a pause. Start again later to resume.")
            finally:
                catalog.save()
                counts = catalog.write_report()
            print("\nResult by release (repeated artwork shares one file)")
            for name in (*PHOTO_FOLDERS, "Skipped", "Source lead", "Download pending"):
                print(f"  {name}: {counts[name]}")
            print(f"\nOpen this folder for the photos and CSV:\n{args.output}", flush=True)
    except (BlockingIOError, PermissionError) as error:
        print(f"Unable to write the output. Check whether the scraper is already running. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
