import json
import os
import time
from urllib.parse import unquote

import requests
from bs4 import BeautifulSoup

API_URL = "https://onepiece.fandom.com/api.php"
HEADERS = {"User-Agent": "OnePieceNetwork/0.1 (learning project)"}

CHARACTERS_FILE = "data/characters_raw.json"
INFOBOXES_FILE = "data/infoboxes_raw.json"
FAILED_FILE = "data/infoboxes_failed.json"
IMAGE_URLS_FILE = "data/image_urls_raw.json"
IMAGES_DIR = "data/images"

REQUEST_DELAY = 0.5  # seconds between requests
SAVE_EVERY = 50  # save progress after this many characters
IMAGE_SIZE = 300  # max width or height of thumbnails in pixels
BATCH_SIZE = 50  # max number of pages per API query


def load_json(path, default):
    """Load a JSON file, or return the default if it does not exist yet."""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    return default


def save_json(path, data):
    """Save data as readable JSON."""
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def page_name_from_url(url):
    """Turn '/wiki/Ayes%C3%A9_Mar' into 'Ayesé_Mar'."""
    return unquote(url.removeprefix("/wiki/"))


def safe_filename(page):
    """Replace characters that Windows does not allow in file names."""
    for char in '<>:"/\\|?*':
        page = page.replace(char, "_")
    return page


def image_extension(url):
    """Get '.png' or '.jpg' from a wiki image URL."""
    original_path = url.split("/revision/")[0]
    return os.path.splitext(original_path)[1].lower()


def fetch_page_html(page):
    """Fetch the rendered HTML of a wiki page via the API."""
    params = {
        "action": "parse",
        "page": page,
        "prop": "text",
        "format": "json",
        "formatversion": "2",
    }
    response = requests.get(API_URL, params=params, headers=HEADERS)
    response.raise_for_status()
    return response.json()["parse"]["text"]


def fetch_image_urls(pages):
    """Fetch the thumbnail URLs of up to 50 pages in one request."""
    params = {
        "action": "query",
        "prop": "pageimages",
        "titles": "|".join(pages),
        "piprop": "thumbnail",
        "pithumbsize": str(IMAGE_SIZE),
        "pilimit": str(BATCH_SIZE),
        "format": "json",
        "formatversion": "2",
    }
    response = requests.get(API_URL, params=params, headers=HEADERS)
    response.raise_for_status()
    query = response.json()["query"]

    # The API renames pages (e.g. underscores to spaces), so map them back
    title_to_page = {}
    for entry in query.get("normalized", []):
        title_to_page[entry["to"]] = entry["from"]

    image_urls = {}
    for page_data in query["pages"]:
        title = page_data["title"]
        page = title_to_page.get(title, title)
        thumbnail = page_data.get("thumbnail")
        image_urls[page] = thumbnail["source"] if thumbnail else None

    return image_urls


def parse_canon_table(html):
    """Extract canon characters from the first fandom-table on the page."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find_all("table", class_="fandom-table")[0]
    rows = table.find_all("tr")

    characters = []
    for row in rows[1:]:
        cells = row.find_all("td")
        link = cells[1].find("a")

        character = {
            "name": cells[1].get_text(strip=True),
            "url": link["href"] if link else None,
            "canon": True,
            "year": cells[4].get_text(strip=True),
            "chapter": cells[2].get_text(strip=True),
            "episode": cells[3].get_text(strip=True),
            "type": None,
            "number": None,
            "non_canon_source": None,
        }
        characters.append(character)

    return characters


def parse_non_canon_table(html):
    """Extract non-canon characters from the first fandom-table on the page."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find_all("table", class_="fandom-table")[0]
    rows = table.find_all("tr")

    characters = []
    for row in rows[1:]:
        cells = row.find_all("td")
        link = cells[1].find("a")
        character_type = cells[2].get_text(strip=True)
        non_canon_source = cells[5].get_text(" ", strip=True)

        # Filler characters only appear in the anime, the arc name adds nothing
        if character_type == "Filler":
            non_canon_source = None

        character = {
            "name": cells[1].get_text(strip=True),
            "url": link["href"] if link else None,
            "canon": False,
            "year": cells[4].get_text(strip=True),
            "chapter": None,
            "episode": None,
            "type": character_type,
            "number": cells[3].get_text(strip=True),
            "non_canon_source": non_canon_source,
        }
        characters.append(character)

    return characters


def parse_infobox(html):
    """Collect all infobox fields of a character page as data-source -> value."""
    soup = BeautifulSoup(html, "html.parser")
    infobox = soup.find(class_="portable-infobox")
    if infobox is None:
        return {}

    # Remove footnote markers like [14] before reading any text
    for sup in infobox.find_all("sup"):
        sup.decompose()

    # Turn line breaks into separators so multi-line values stay distinguishable
    for br in infobox.find_all("br"):
        br.replace_with(";")

    fields = {}
    for item in infobox.find_all("div", class_="pi-data"):
        key = item.get("data-source")
        value = item.find("div", class_="pi-data-value")
        if key is None or value is None:
            continue

        if key in fields:
            print(f"Warning: duplicate field '{key}'")
        fields[key] = value.get_text(" ", strip=True)

    return fields


def scrape_character_lists():
    """Scrape both character lists and save them as raw JSON."""
    canon_html = fetch_page_html("List_of_Canon_Characters")
    canon_characters = parse_canon_table(canon_html)

    non_canon_html = fetch_page_html("List_of_Non-Canon_Characters")
    non_canon_characters = parse_non_canon_table(non_canon_html)

    characters = canon_characters + non_canon_characters
    save_json(CHARACTERS_FILE, characters)
    print(f"Saved {len(characters)} characters")


def scrape_infoboxes():
    """Fetch the infobox of every character, resuming where the last run stopped."""
    characters = load_json(CHARACTERS_FILE, [])
    infoboxes = load_json(INFOBOXES_FILE, {})
    failed = {}

    pages = [page_name_from_url(c["url"]) for c in characters if c["url"]]
    todo = [page for page in pages if page not in infoboxes]
    print(f"{len(infoboxes)} already done, {len(todo)} to go")

    try:
        for i, page in enumerate(todo, start=1):
            try:
                html = fetch_page_html(page)
                infoboxes[page] = parse_infobox(html)
            except Exception as error:
                failed[page] = str(error)
                print(f"Failed: {page} ({error})")

            if i % SAVE_EVERY == 0:
                save_json(INFOBOXES_FILE, infoboxes)
                print(f"{i}/{len(todo)} done")

            time.sleep(REQUEST_DELAY)
    finally:
        save_json(INFOBOXES_FILE, infoboxes)
        save_json(FAILED_FILE, failed)
        print(f"Saved {len(infoboxes)} infoboxes, {len(failed)} failed")


def scrape_image_urls():
    """Fetch the thumbnail URL of every character page in batches."""
    characters = load_json(CHARACTERS_FILE, [])

    # Unique page names, without links to sections of other pages
    pages = {page_name_from_url(c["url"]) for c in characters if c["url"]}
    pages = sorted(page for page in pages if "#" not in page)

    image_urls = {}
    for start in range(0, len(pages), BATCH_SIZE):
        batch = pages[start:start + BATCH_SIZE]
        image_urls.update(fetch_image_urls(batch))
        print(f"{len(image_urls)}/{len(pages)} done")
        time.sleep(REQUEST_DELAY)

    save_json(IMAGE_URLS_FILE, image_urls)
    missing = sum(1 for url in image_urls.values() if url is None)
    print(f"Saved {len(image_urls)} image URLs, {missing} pages without image")


def download_images():
    """Download all character images, skipping the ones already on disk."""
    image_urls = load_json(IMAGE_URLS_FILE, {})
    os.makedirs(IMAGES_DIR, exist_ok=True)

    todo = []
    for page, url in image_urls.items():
        if url is None:
            continue
        path = os.path.join(IMAGES_DIR, safe_filename(page) + image_extension(url))
        if not os.path.exists(path):
            todo.append((path, url))

    print(f"{len(todo)} images to download")

    failed = 0
    for i, (path, url) in enumerate(todo, start=1):
        try:
            response = requests.get(url, headers=HEADERS)
            response.raise_for_status()
            with open(path, "wb") as file:
                file.write(response.content)
        except Exception as error:
            failed += 1
            print(f"Failed: {path} ({error})")

        if i % SAVE_EVERY == 0:
            print(f"{i}/{len(todo)} done")

        time.sleep(REQUEST_DELAY)

    print(f"Done, {failed} failed")


if __name__ == "__main__":
    # scrape_character_lists()  # done, see data/characters_raw.json
    # scrape_infoboxes()  # done, see data/infoboxes_raw.json
    # scrape_image_urls()  # done, see data/image_urls_raw.json
    pass