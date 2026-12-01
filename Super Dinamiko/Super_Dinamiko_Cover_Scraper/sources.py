from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from bs4 import BeautifulSoup


SKEMPI = "https://skempi.com"
FIRST_YEAR = 1950
HERE = Path(__file__).resolve().parent
USER_AGENT = "SuperDinamikoCoverResearch/1.0 (public album cover research)"


@dataclass
class Release:
    artist: str
    title: str
    url: str
    image: str = ""
    year: int = 0
    source: str = "Skempi"
    year_from: str = "Skempi release listing"
    language: str = ""
    connection: str = ""
    notes: str = ""
    small_image: str = ""
    historical_years: str = ""


class Web:
    def __init__(self):
        self.last_request = {}

    def get(self, url, limit=15_000_000):
        host = urlsplit(url).hostname
        delay = 0.38 if host == "img.skempi.com" else 0.8
        for attempt in range(2):
            time.sleep(max(0, delay - (time.monotonic() - self.last_request.get(host, 0))))
            self.last_request[host] = time.monotonic()
            try:
                with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=16) as response:
                    data = response.read(limit + 1)
                    if len(data) > limit:
                        raise ValueError("File exceeds the size limit")
                    return data
            except HTTPError as error:
                if error.code in (429, 503):
                    # Let the user resume later if a site requests a long pause.
                    retry = error.headers.get("Retry-After", "")
                    seconds = int(retry) if retry.isdigit() else 5
                    if attempt == 0 and seconds <= 30:
                        time.sleep(max(1, seconds))
                        continue
                raise
            except (URLError, TimeoutError):
                if attempt:
                    raise
                time.sleep(1)
        raise AssertionError("Request retry loop ended unexpectedly")


def plain(text):
    return re.sub(r"\s+", " ", text or "").strip()


def folded(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def parse_year(value):
    match = re.match(r"\s*(19\d{2}|20\d{2})(?!\d)", str(value or ""))
    return int(match[1]) if match else 0


def relevant_year(year):
    return not year or FIRST_YEAR <= year <= date.today().year


def skempi_url(value, section):
    if not isinstance(value, str):
        return ""
    url = urlsplit(urljoin(SKEMPI, value))
    if url.hostname not in {"skempi.com", "www.skempi.com"}:
        return ""
    path = url.path.rstrip("/")
    if not re.fullmatch(rf"/{section}/[\w.%~-]+", path):
        return ""
    return SKEMPI + path


def skempi_cover(value):
    if not isinstance(value, str):
        return ""
    url = urlsplit(value)
    if url.scheme == "https" and url.hostname == "img.skempi.com" and url.path.startswith("/img/album/"):
        return value
    return ""


def large_cover(url):
    parsed = urlsplit(url)
    enlarged = re.sub(r"(/img/album/\d+/)(160|320)(\.webp)$", r"\g<1>640\3", parsed.path)
    return urlunsplit(parsed._replace(path=enlarged))


def schema(soup, kind):
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            value = json.loads(script.string or "")
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict):
            for item in value.get("@graph", [value]):
                if isinstance(item, dict) and item.get("@type") == kind:
                    return item
    return {}


def skempi_artist(data):
    soup = BeautifulSoup(data, "html.parser")
    profile = schema(soup, "MusicGroup")
    headings = soup.select("main h1")
    artist = plain(profile.get("name") or (headings[0].get_text() if headings else ""))
    if not artist:
        raise ValueError("The public artist page has no artist name")
    bio = soup.select_one('main section[aria-label="About"] p')
    bio = plain(bio.get_text(" ")) if bio else plain(profile.get("description"))

    # Later cards have their album link below the track list. Structured data
    # also supplies the full catalogue and confirms the album's URL and year.
    cards = {}
    by_title = defaultdict(deque)
    for album in profile.get("album", []):
        album_url = skempi_url(album.get("url"), "album")
        title = plain(album.get("name"))
        year = parse_year(album.get("datePublished"))
        if album_url and title:
            cards[album_url] = Release(artist, title, album_url, year=year)
            by_title[(folded(title), year)].append(album_url)

    track_names = []
    discography = soup.select_one('main section[aria-labelledby="discography"]')
    if discography is None:
        discography = soup.select_one("main")
    for heading in discography.select("h3") if discography else []:
        header = heading.parent
        title = plain(heading.get_text(" "))
        caption = header.find("p", recursive=False)
        year = parse_year(caption.get_text(" ") if caption else "")
        card = header.parent.parent
        link = heading.find("a", href=True) or card.select_one('a[href^="/album/"]:not([href*="#"])')
        album_url = skempi_url(link["href"], "album") if link else ""
        matching_urls = by_title[(folded(title), year)]
        if album_url in matching_urls:
            matching_urls.remove(album_url)
        elif not album_url and matching_urls:
            album_url = matching_urls.popleft()
        if not album_url or not title:
            continue
        image = header.parent.find("img", src=True)
        image_url = skempi_cover(image["src"]) if image else ""
        release = cards.setdefault(album_url, Release(artist, title, album_url, year=year))
        if image_url:
            release.image = large_cover(image_url)
            release.small_image = image_url
        track_names.extend(button["aria-label"][5:] for button in card.select('button[aria-label^="Play "]'))

    return artist, bio, list(cards.values()), track_names


def skempi_album(data, url):
    soup = BeautifulSoup(data, "html.parser")
    album = schema(soup, "MusicAlbum")
    if not album.get("name"):
        raise ValueError("The public album page has no album metadata")
    artist = album.get("byArtist", {})
    if isinstance(artist, list):
        artist = {"name": ", ".join(item.get("name", "") for item in artist)}
    cover = skempi_cover(album.get("image"))
    return Release(plain(artist.get("name")), plain(album["name"]), url,
                   cover, parse_year(album.get("datePublished"))), skempi_url(artist.get("url"), "artist")


def skempi_sitemap(web):
    root = ElementTree.fromstring(web.get(SKEMPI + "/sitemaps/artists.xml", limit=3_000_000))
    urls = [skempi_url(node.text, "artist") for node in root.findall(".//{*}loc")]
    urls = list(dict.fromkeys(url for url in urls if url))
    if not urls:
        raise ValueError("Skempi's artist sitemap is empty")
    return urls


CURACAO = r"(?:curacao|curazao|korsou|corsou|willemstad|curac[a-z]+s[ea]?)"
PLACE = re.compile(
    rf"\b(?:from|born in|raised in|hails? from|based in|formed in|originat\w+ (?:in|from)|"
    rf"van|afkomstig uit|geboren (?:op|in)|opgericht (?:op|in)|di|nase na)\s+(?:the island of )?{CURACAO}\b"
    r"|\b(?:curacaoan|curacaoans|curacaose|curacaos|curazole[nñ][oa]s?)\b"
)
PAPIAMENTU = re.compile(r"\bpapiament(?:[uo](?:s|stalig[ea]?)?|s(?:talig[ea]?)?)\b")
TITLE_WORDS = set(("bo nos nan tur tin den pa di ta un no ku cu i mi na mas e hopi "
                   "ban bai hasi sa su bon man yen biba duna wak sera stima keda ora kantika "
                   "pabien kontentu pensamentu dje pidi mester huntu hende anochi anja awa mucha").split())
DISTINCTIVE = set(("korsou dushi stimami stimabon stimabo bunitu bunita monchi anochi mucho "
                    "awor awe atardi pabien hende mester huntu miho bonchi tur kos kens "
                    "kantu kishiki hubentut biba kabes suku bida sinta yuda wowo bida palabranan").split())


def discover_connection(bio, titles, track_names):
    if not PLACE.search(folded(bio)):
        return "", ""
    if PAPIAMENTU.search(folded(bio)):
        return "Papiamentu mentioned in Skempi bio", "Curaçao connection in Skempi bio"
    examples = []
    for title in dict.fromkeys([*titles, *track_names]):
        words = set(re.findall(r"[a-z]+", folded(title)))
        if words & DISTINCTIVE and len(words & (TITLE_WORDS | DISTINCTIVE)) >= 2:
            examples.append(title)
        if len(examples) == 3:
            return "Papiamentu suggested by titles: " + "; ".join(examples), "Curaçao connection in Skempi bio"
    return "", ""


def load_starters():
    return json.loads((HERE / "starter_artists.json").read_text(encoding="utf-8"))


def archival_releases():
    for item in json.loads((HERE / "other_releases.json").read_text(encoding="utf-8")):
        yield Release(**item)
