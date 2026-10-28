import requests
from bs4 import BeautifulSoup
import json

API_URL = "https://onepiece.fandom.com/api.php"
HEADERS = {"User-Agent": "OnePieceNetwork/0.1 (learning project)"}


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


canon_html = fetch_page_html("List_of_Canon_Characters")
canon_characters = parse_canon_table(canon_html)

non_canon_html = fetch_page_html("List_of_Non-Canon_Characters")
non_canon_characters = parse_non_canon_table(non_canon_html)

characters = canon_characters + non_canon_characters

with open("data/characters_raw.json", "w", encoding="utf-8") as file:
    json.dump(characters, file, ensure_ascii=False, indent=2)

print(f"Saved {len(characters)} characters")