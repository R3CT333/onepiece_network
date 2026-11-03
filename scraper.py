import gzip
import json
import os
import re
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
COVER_STORIES_FILE = "data/cover_stories_raw.json"
CATEGORIES_FILE = "data/categories_raw.json"
CATEGORY_TREES_FILE = "data/category_trees_raw.json"
BLADES_FILE = "data/blades_raw.json"
PAGES_DIR = "data/pages"  # the full HTML of every character page, gzip compressed
PAGES_FAILED_FILE = "data/pages_failed.json"
RELATIONSHIPS_FILE = "data/relationships_raw.json"  # written by relationships.py
HISTORY_FILE = "data/history_raw.json"  # written by history.py

REQUEST_DELAY = 0.5  # seconds between requests
SAVE_EVERY = 50  # save progress after this many characters
IMAGE_SIZE = 300  # max width or height of thumbnails in pixels
BATCH_SIZE = 50  # max number of pages per API query

# Topics we take from the wiki's category trees: topic -> top categories
CATEGORY_THEMES = {
    "races": ["Category:Characters by Type"],
    "gender": ["Category:Characters by Gender"],
    "haki": ["Category:Haki Users", "Category:Voice of All Things Hearers"],
    "fighting_styles": [
        "Category:Fighters Who Use Weapons",
        "Category:Martial Artists",
        "Category:Fighters Who Use Animals",
        "Category:Fighters Who Use Technology",
        "Category:Hypnotists",
    ],
    "antagonist_sagas": ["Category:Antagonists by Saga"],
}


# --- Files and names ---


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


# --- API requests ---


def fetch_page_html(page):
    """Fetch the rendered HTML of a wiki page via the API."""
    params = {
        "action": "parse",
        "page": page,
        "prop": "text",
        "redirects": 1,  # 'Kuina' -> 'Shimotsuki Kuina'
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


def resolve_redirects(pages):
    """Map every page name to the page it redirects to, or to itself."""
    resolved = {}
    for start in range(0, len(pages), BATCH_SIZE):
        batch = pages[start:start + BATCH_SIZE]
        params = {
            "action": "query",
            "titles": "|".join(batch),
            "redirects": "1",
            "format": "json",
            "formatversion": "2",
        }
        response = requests.get(API_URL, params=params, headers=HEADERS)
        response.raise_for_status()
        query = response.json()["query"]

        normalized = {e["from"]: e["to"] for e in query.get("normalized", [])}
        redirects = {}
        for e in query.get("redirects", []):
            target = e["to"]
            if e.get("tofragment"):
                target += "#" + e["tofragment"]
            redirects[e["from"]] = target

        for page in batch:
            title = normalized.get(page, page)
            title = redirects.get(title, title)
            resolved[page] = title.replace(" ", "_")

        time.sleep(REQUEST_DELAY)
    return resolved


def fetch_categories(pages):
    """Fetch the visible categories of up to 50 pages, following continuations."""
    params = {
        "action": "query",
        "prop": "categories",
        "titles": "|".join(pages),
        "clshow": "!hidden",
        "cllimit": "max",
        "format": "json",
        "formatversion": "2",
    }

    categories = {page: set() for page in pages}
    while True:
        response = requests.get(API_URL, params=params, headers=HEADERS)
        response.raise_for_status()
        data = response.json()
        query = data["query"]

        # The API renames pages (e.g. underscores to spaces), so map them back
        title_to_page = {e["to"]: e["from"] for e in query.get("normalized", [])}

        for page_data in query["pages"]:
            page = title_to_page.get(page_data["title"], page_data["title"])
            for category in page_data.get("categories", []):
                categories.setdefault(page, set()).add(
                    category["title"].removeprefix("Category:")
                )

        # More categories than fit into one answer: ask again from where it stopped
        if "continue" not in data:
            break
        params.update(data["continue"])
        time.sleep(REQUEST_DELAY)

    return {page: sorted(names) for page, names in categories.items()}


def fetch_subcategories(title):
    """All direct subcategories of a category, following continuations."""
    params = {
        "action": "query",
        "list": "categorymembers",
        "cmtitle": title,
        "cmtype": "subcat",
        "cmlimit": "max",
        "format": "json",
        "formatversion": "2",
    }
    titles = []
    while True:
        response = requests.get(API_URL, params=params, headers=HEADERS)
        response.raise_for_status()
        data = response.json()
        titles.extend(member["title"] for member in data["query"]["categorymembers"])
        if "continue" not in data:
            return titles
        params.update(data["continue"])
        time.sleep(REQUEST_DELAY)


# --- Parsing ---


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


# --- Scraping steps ---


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


def scrape_cover_stories():
    """Collect the character links of every cover story from the overview page."""
    html = fetch_page_html("Short-Term_Focused_Cover_Page_Serials")
    soup = BeautifulSoup(html, "html.parser")

    cover_stories = {}
    for text in soup.find_all(string=re.compile(r"^\s*Characters\s*$")):
        cell = text.find_parent("td")
        table = cell.find_parent("table")
        heading = table.find_previous(["h2", "h3", "h4"])
        title = re.sub(r"\[\s*\]", "", heading.get_text(" ", strip=True)).strip()

        links = []
        for a in cell.find_all("a", href=True):
            if not a["href"].startswith("/wiki/"):
                continue
            # A link with its own sub list is only a heading for the listed members
            item = a.find_parent("li")
            has_sub_list = item is not None and item.find("ul") is not None
            links.append({"href": a["href"], "has_sub_list": has_sub_list})

        cover_stories[title] = links
        print(f"{len(links):4} links  {title}")

    # Resolve redirects so that short names point to the character's real page
    pages = sorted({page_name_from_url(link["href"]) for links in cover_stories.values() for link in links})
    pages = [page for page in pages if "#" not in page]
    resolved = resolve_redirects(pages)

    for links in cover_stories.values():
        for link in links:
            page = page_name_from_url(link["href"])
            link["page"] = resolved.get(page, page)

    save_json(COVER_STORIES_FILE, cover_stories)
    print(f"Saved {len(cover_stories)} cover stories")


def scrape_categories():
    """Fetch the categories of every character page in batches."""
    characters = load_json(CHARACTERS_FILE, [])
    pages = {page_name_from_url(c["url"]) for c in characters if c["url"]}
    pages = sorted(page for page in pages if "#" not in page)

    categories = {}
    for start in range(0, len(pages), BATCH_SIZE):
        batch = pages[start:start + BATCH_SIZE]
        categories.update(fetch_categories(batch))
        print(f"{len(categories)}/{len(pages)} done")
        time.sleep(REQUEST_DELAY)

    save_json(CATEGORIES_FILE, categories)
    empty = sum(1 for names in categories.values() if not names)
    print(f"Saved categories of {len(categories)} pages, {empty} without any")


def walk_category_tree(title, path, paths, expanded):
    """Record the path to every category below title, skipping non-canon branches."""
    name = title.removeprefix("Category:")
    if name.startswith("Non-Canon ") or name in path:
        return

    new_path = path + [name]
    paths.setdefault(name, []).append(new_path)

    # A category reachable on several ways is only expanded once
    if title in expanded:
        return
    expanded.add(title)

    time.sleep(REQUEST_DELAY)
    for sub in fetch_subcategories(title):
        walk_category_tree(sub, new_path, paths, expanded)


def scrape_category_trees():
    """For every topic, store the path from the top category to each subcategory."""
    trees = {}
    for theme, roots in CATEGORY_THEMES.items():
        paths = {}
        expanded = set()
        for root in roots:
            walk_category_tree(root, [], paths, expanded)
        trees[theme] = paths
        print(f"{theme}: {len(paths)} categories")

    save_json(CATEGORY_TREES_FILE, trees)
    print("Saved category trees")


def scrape_famous_blades():
    """Collect every famous blade with its grade and its owners in order."""
    html = fetch_page_html("Famous_Blade")
    soup = BeautifulSoup(html, "html.parser")

    blades = []
    for table in soup.find_all("table", class_="sortable"):
        rows = table.find_all("tr")

        # The grade is in the heading above, or in the first row ('Unknown Grade')
        first_row = rows[0].get_text(" ", strip=True)
        if "Name" in first_row:
            heading = table.find_previous("h3").get_text(" ", strip=True)
            grade = re.sub(r"\[\s*\]|\d+|Blades", "", heading).strip()
            header_index = 0
        else:
            grade = first_row
            header_index = 1

        headers = [cell.get_text(strip=True) for cell in rows[header_index].find_all(["th", "td"])]
        name_column = headers.index("Name")
        owner_column = headers.index("Ownership")

        for row in rows[header_index + 1:]:
            cells = row.find_all(["th", "td"])
            if len(cells) <= owner_column:
                continue

            # Footnote markers like [ 8 ] belong to the wiki, not to the name
            name = re.sub(r"\[\s*\d+\s*\]", "", cells[name_column].get_text(" ", strip=True)).strip()

            # Owners in order, separated by arrows: 'Ipponmatsu ↓ Roronoa Zoro'
            owner_cell = cells[owner_column]
            for br in owner_cell.find_all("br"):
                br.replace_with(" ")
            segments = [part.strip() for part in str(owner_cell).split("↓")]
            owners = []
            for segment in segments:
                part = BeautifulSoup(segment, "html.parser")
                text = part.get_text(" ", strip=True)
                link = part.find("a", href=True)
                href = link["href"] if link and link["href"].startswith("/wiki/") else None
                if text:
                    owners.append({"text": text, "href": href})

            blades.append({"name": name, "grade": grade, "owners": owners})
            print(f"{grade:16} {name}: {[o['text'] for o in owners]}")

    # Resolve redirects so that owner links point to the character's real page
    pages = sorted({page_name_from_url(o["href"]) for b in blades for o in b["owners"] if o["href"]})
    pages = [page for page in pages if "#" not in page]
    resolved = resolve_redirects(pages)
    for blade in blades:
        for owner in blade["owners"]:
            if owner["href"]:
                page = page_name_from_url(owner["href"])
                owner["page"] = resolved.get(page, page)
            else:
                owner["page"] = None

    save_json(BLADES_FILE, blades)
    print(f"Saved {len(blades)} blades")


# --- Full pages ---


def page_path(page):
    """Where the HTML of a page is stored: 'Monkey_D._Luffy/Relationships' ->
    data/pages/Monkey_D._Luffy_Relationships.html.gz"""
    return os.path.join(PAGES_DIR, safe_filename(page) + ".html.gz")


def load_page(page):
    """The stored HTML of a page, or None if it was not downloaded."""
    path = page_path(page)
    if not os.path.exists(path):
        return None
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return file.read()


def save_page(page, html):
    with gzip.open(page_path(page), "wt", encoding="utf-8") as file:
        file.write(html)


# Separate pages a main character can have: '.../Relationships/Family', '.../History'
SUBPAGE_WORDS = ("Relationships", "History")


def character_subpages(page, html):
    """Links to separate pages of this character about its relationships or history,
    e.g. 'Monkey_D._Luffy/Relationships/Family' or 'Monkey_D._Luffy/History'."""
    try:
        soup = BeautifulSoup(html, "lxml")  # much faster, if installed
    except Exception:
        soup = BeautifulSoup(html, "html.parser")
    found = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not href.startswith("/wiki/"):
            continue
        target = unquote(href.removeprefix("/wiki/")).split("#")[0]
        rest = target.removeprefix(page + "/")
        if target != rest and any(word in rest for word in SUBPAGE_WORDS) and target not in found:
            found.append(target)
    return found


def scrape_pages():
    """Download every character page and its relationship and history subpages, resuming where
    the last run stopped. Pages are stored as files, so later steps can read them
    again without downloading."""
    os.makedirs(PAGES_DIR, exist_ok=True)
    characters = load_json(CHARACTERS_FILE, [])
    pages = list(dict.fromkeys(
        page_name_from_url(c["url"]).split("#")[0] for c in characters if c["url"]
    ))
    failed = {}
    todo = list(pages)
    done = 0
    while todo:
        page = todo.pop(0)
        html = load_page(page)
        if html is None:
            try:
                html = fetch_page_html(page)
                save_page(page, html)
                time.sleep(REQUEST_DELAY)
            except Exception as error:
                failed[page] = str(error)
                print(f"Failed: {page} ({error})")
                continue
        # Main characters keep their relationships and history on separate pages
        for subpage in character_subpages(page.split("/")[0], html):
            if subpage not in pages:
                pages.append(subpage)
                todo.append(subpage)
        done += 1
        if done % 100 == 0:
            print(f"{done}/{len(pages)} pages done")

    save_json(PAGES_FAILED_FILE, failed)
    print(f"Stored {done} pages in {PAGES_DIR}, {len(failed)} failed")


if __name__ == "__main__":
    # scrape_character_lists()  # done, see data/characters_raw.json
    # scrape_infoboxes()  # done, see data/infoboxes_raw.json
    # scrape_image_urls()  # done, see data/image_urls_raw.json
    # download_images()  # blocked by the image server (403), postponed
    # scrape_cover_stories()  # done, see data/cover_stories_raw.json
    # scrape_categories()  # done, see data/categories_raw.json
    # scrape_category_trees()  # done, see data/category_trees_raw.json
    # scrape_famous_blades()  # done, see data/blades_raw.json
    scrape_pages()