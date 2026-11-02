"""Read the relationships of every character from the stored wiki pages (data/pages/).

Usage: python relationships.py
Writes data/relationships_raw.json (character -> people with kind of relationship) and
data/relationships_report.txt to check the result.

How a page is read: in the 'Relationships' section of a character page, or on a separate
relationship page (Monkey_D._Luffy/Relationships/Family), every heading that names one
of our characters is a person; every other heading is a kind of relationship (Family,
Enemies ...) and holds for the people below it. Plain text is ignored.
"""
import re
from collections import Counter, defaultdict

from bs4 import BeautifulSoup

try:
    import lxml  # noqa: F401  (only checked: much faster than Python's own parser)
    HTML_PARSER = "lxml"
except ImportError:
    HTML_PARSER = "html.parser"

from cleaner import CLEAN_FILE
from scraper import CHARACTERS_FILE, RELATIONSHIPS_FILE, load_json, load_page, page_name_from_url, save_json
from urllib.parse import unquote

REPORT_FILE = "data/relationships_report.txt"

# Kinds of relationship, found by words in a heading or in the name of a relationship page.
# Each word must start a word in the heading ('Enemies', not 'Wall' for 'all').
# The first kind with a matching word wins.
KIND_WORDS = [
    ("enemies", r"enem|rival|antagonist|foe|villain|opponent"),
    ("family", r"family|father|mother|parent|brothers?\b|sisters?\b|sibling|sons?\b|daughter"
               r"|wife|husband|relative|children|grand(?:father|mother|son|daughter|parent|child)"
               r"|spouse|cousin|uncle|aunt|nephew|niece|blood|adopt"),
    ("allies", r"crew\b|friend|ally|allies|alliance|comrade|member|subordinate|subject"
               r"|retainer|follower|student|master|teacher|relationships"),
]
# Headings that say 'other' on purpose; any other unknown heading takes the kind of its page
KIND_WORDS.append(("other", r"others?\b|misc"))
KIND_PATTERNS = [(kind, re.compile(rf"\b(?:{words})", re.IGNORECASE)) for kind, words in KIND_WORDS]
DEFAULT_KIND = "other"

# Headings that are not part of the relationships
SKIPPED_HEADINGS = {"contents", "quick answers", "references", "site navigation", "notes",
                    "external links", "navigation", "overview", "personality"}

# Important relationships the wiki headings do not show: (character, character, kind)
MANUAL_RELATIONSHIPS = [
    ("Edward Weevil", "Edward Newgate", "family"),  # claims to be Whitebeard's son
]

SPLIT_PATTERN = re.compile(r"\s*(?:,|&|\band\b)\s*")  # 'Chaka and Pell' -> two people


def heading_text(heading):
    """The visible text of a heading without the edit links."""
    for span in heading.find_all("span", class_="mw-editsection"):
        span.decompose()
    return heading.get_text(" ", strip=True)


def kind_of(text):
    """'Family' -> 'family', 'Enemies' -> 'enemies', 'Straw Hat Pirates' -> 'allies' ..."""
    for kind, pattern in KIND_PATTERNS:
        if pattern.search(text):
            return kind
    return None


class NameIndex:
    """Find our characters by the names used in headings: full name, page name, and a
    single name part like 'Cobra' if only one character has it."""

    def __init__(self, characters):
        self.full = {}
        parts = defaultdict(set)
        for c in characters:
            names = {c["name"]}
            if c.get("url"):
                names.add(page_name_from_url(c["url"]).split("#")[0].replace("_", " "))
            for name in names:
                self.full[name.lower()] = c["name"]
                for part in name.split():
                    if len(part) > 2:
                        parts[part.lower()].add(c["name"])
        self.parts = {part: next(iter(found)) for part, found in parts.items() if len(found) == 1}

    def find(self, text):
        """The characters a heading names: 'Chaka and Pell' -> ['Chaka', 'Pell']."""
        text = re.sub(r"\s*\(.*?\)", "", text).strip()  # 'Garp (grandfather)' -> 'Garp'
        if text.lower() in self.full:
            return [self.full[text.lower()]]
        found = []
        for piece in SPLIT_PATTERN.split(text):
            key = piece.lower().strip()
            name = self.full.get(key) or self.parts.get(key)
            if name is None:
                return []  # one piece is no character: a group like 'Baroque Works Agents'
            found.append(name)
        return found


def read_page(html):
    """Read a page once: its headings as (level, text) in order, without the infobox, and
    the targets of all its links."""
    soup = BeautifulSoup(html, HTML_PARSER)
    for aside in soup.find_all("aside"):
        aside.decompose()  # the infobox has its own headings (Statistics, Debut ...)
    headings = []
    for heading in soup.find_all(["h2", "h3", "h4", "h5"]):
        text = heading_text(heading)
        if text.lower() not in SKIPPED_HEADINGS:
            headings.append((int(heading.name[1]), text))
    links = [
        unquote(a["href"].removeprefix("/wiki/")).split("#")[0]
        for a in soup.find_all("a", href=True) if a["href"].startswith("/wiki/")
    ]
    return headings, links


def section(headings, start):
    """The headings inside the h2 section whose title starts with start ('relationships')."""
    inside = []
    found = False
    for level, text in headings:
        if level == 2:
            if found:
                break
            found = text.lower().startswith(start)
            continue
        if found:
            inside.append((level, text))
    return inside


def relationship_subpages(page, links):
    """Separate relationship pages of a character: 'Monkey_D._Luffy/Relationships/Family'."""
    found = []
    for target in links:
        rest = target.removeprefix(page + "/")
        if target != rest and "Relationships" in rest and target not in found:
            found.append(target)
    return found


def people_from_headings(headings, names, base_kind):
    """(person, category headings above it from the closest up, base_kind) for every
    heading that names a character."""
    found = []
    context = []  # (level, text) of the category headings above
    for level, text in headings:
        people = names.find(text)
        context = [entry for entry in context if entry[0] < level]
        if not people:
            context.append((level, text))
            continue
        labels = tuple(text for _, text in reversed(context))
        for person in people:
            found.append((person, labels, base_kind))
    return found


def resolve_kind(labels, base_kind, own_groups, group_names):
    """The kind of a relationship from the category headings above it, closest first.

    A heading that names a group ('Big Mom Pirates', 'Kouzuki Family') only says something
    if the character is in that group itself: then it is family (if 'Family' is in the
    name) or allies. Otherwise the next heading further up decides ('Enemies' ...).
    Returns (kind, the heading that decided)."""
    for label in labels:
        if label in group_names:
            if label in own_groups:
                return ("family" if "family" in label.lower() else "allies"), label
            continue
        kind = kind_of(label)
        if kind:
            return kind, label
    # No heading with a known kind: the kind of the page ('Blood Related' on '/Family')
    return base_kind, labels[0] if labels else ""


def character_relationships(page, html, names):
    """All (person, kind, category) of one page and its relationship subpages."""
    headings, links = read_page(html)
    found = people_from_headings(section(headings, "relationships"), names, DEFAULT_KIND)
    found += people_from_headings(section(headings, "personality and relationships"), names, DEFAULT_KIND)
    for subpage in relationship_subpages(page, links):
        sub_html = load_page(subpage)
        if sub_html is None:
            continue
        # The name of the subpage is the kind for everything on it: '.../Family' -> family
        last = subpage.split("/")[-1].replace("_", " ")
        base = kind_of(last) or DEFAULT_KIND
        sub_headings, _ = read_page(sub_html)
        found += people_from_headings(sub_headings, names, base)
    return found


def own_groups(character):
    """All affiliations of a cleaned character, with the groups above and below them."""
    groups = set()
    for entry in character["affiliations"] or []:
        groups.add(entry["name"])
        groups.update(entry.get("parents", []))
        groups.update(part.strip() for part in (entry["sub"] or "").split(",") if part.strip())
    return groups


def main():
    characters = load_json(CHARACTERS_FILE, [])
    names = NameIndex(characters)
    groups = {c["name"]: own_groups(c) for c in load_json(CLEAN_FILE, [])}
    group_names = set().union(*groups.values())

    # Characters on a shared page all get the relationships of that page
    by_page = defaultdict(list)
    for c in characters:
        if c.get("url"):
            by_page[page_name_from_url(c["url"]).split("#")[0]].append(c["name"])

    relationships = defaultdict(dict)  # character -> person -> entry
    categories = Counter()  # (deciding heading, kind) -> how often
    missing_pages = []
    for number, (page, members) in enumerate(by_page.items(), start=1):
        if number % 100 == 0:
            print(f"{number}/{len(by_page)} pages read")
        html = load_page(page)
        if html is None:
            missing_pages.append(page)
            continue
        found = character_relationships(page, html, names)
        for member in dict.fromkeys(members):
            own = groups.get(member, set())
            for person, labels, base_kind in found:
                if person == member or person in relationships[member]:
                    continue
                kind, label = resolve_kind(labels, base_kind, own, group_names)
                categories[(label, kind)] += 1
                relationships[member][person] = {"name": person, "kind": kind, "category": label}

    for first, second, kind in MANUAL_RELATIONSHIPS:
        relationships[first][second] = {"name": second, "kind": kind, "category": "manual"}

    relationships = {name: list(entries.values()) for name, entries in relationships.items() if entries}
    save_json(RELATIONSHIPS_FILE, relationships)

    kinds = Counter(e["kind"] for entries in relationships.values() for e in entries)
    lines = [
        f"{len(relationships)} characters with relationships, "
        f"{sum(kinds.values())} relationships: {dict(kinds)}",
        f"{len(missing_pages)} pages not downloaded",
        "",
        "=== Categories (heading text -> kind, how often) ===",
    ]
    for (label, kind), count in categories.most_common():
        lines.append(f"{count:6}  {kind:8}  {label}")
    lines += ["", "=== Examples ==="]
    for name in ["Nefertari Vivi", "Monkey D. Luffy", "Curly Dadan", "Hody Jones", "Edward Weevil"]:
        entries = relationships.get(name, [])
        lines.append(f"{name} ({len(entries)}): " + ", ".join(f"{e['name']} [{e['kind']}]" for e in entries))
    with open(REPORT_FILE, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    print(f"Wrote {RELATIONSHIPS_FILE} and {REPORT_FILE}")


if __name__ == "__main__":
    main()