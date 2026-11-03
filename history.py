"""Read in which story arcs every character takes part, from the stored wiki pages.

Usage: python history.py
Writes data/history_raw.json (character -> arcs) and data/history_report.txt to check
the result.

The 'History' section of a character page (or a separate page like
'Monkey_D._Luffy/History') is split by saga and arc: 'Summit War Saga' > 'Post-War Arc'.
Every heading that names an arc from arcs.py counts. Headings that name a movie, special
or game (the non-canon sources of our characters, like 'One Piece Film: Red') count too:
taking part in a movie is a shared story as well. The sagas follow from the arcs.
"""
import re
from collections import Counter, defaultdict

from arcs import ARCS
from cleaner import common_source
from relationships import read_page, section
from scraper import CHARACTERS_FILE, HISTORY_FILE, load_json, load_page, page_name_from_url, save_json

REPORT_FILE = "data/history_report.txt"

# Parts of a heading that do not belong to the arc name
NOISE_PATTERN = re.compile(r"\s*\((?:anime|manga|non-canon|filler)[^)]*\)\s*", re.IGNORECASE)


def simplified(name):
    """'Post-War Arc', 'Post War Arc' and 'Post-War' -> 'postwar', so headings and arc
    names match even with other spaces, hyphens or quotes."""
    name = NOISE_PATTERN.sub(" ", name).strip().lower()
    name = re.sub(r"^the\s+", "", name)
    name = re.sub(r"\s+(arc|saga)$", "", name)
    return re.sub(r"[\s\-\"'’“”]", "", name)


# Headings the wiki writes differently from arcs.py: simplified heading -> arc
HEADING_ALIASES = {
    "strawhatseparation": "Straw Hat's Separation Serial",
    "summitwarofmarineford": "Marineford",
    "torikoxonepiecexdragonballzcollaborationspecial": "Toriko & Dragon Ball Crossover",
    "reunionofmemories": "One Piece Odyssey",  # the story extension of the game
    "torikoxonepiececollaborationspecial": "Toriko Crossover (Summit War)",
    "chapter0:strongworld": "Strong World (Chapter 0)",
    "furthersummitwarofmarineford": "Marineford",
    "accidentalbluesealife": "Gedatsu's Accidental Blue-Sea Life",
    "caribouskahihihihiinthenewworld": "Caribou's Kehihihihi in the New World",
}

# Movies and specials no character of ours comes from, so they are not among the
# non-canon sources: simplified heading -> title
EXTRA_TITLES = {
    "episodeofnami": "Episode of Nami",
    "episodeofmerry": "Episode of Merry",
    "episodeofeastblue": "Episode of East Blue",
    "episodeofskyisland": "Episode of Sky Island",
    "episodeofarabasta:thedesertprincessandthepirates": "Episode of Arabasta",
    "gloriousisland": "Glorious Island",
    "romancedawnstory": "Romance Dawn Story",
    "legendarylog!redhairedshanks!": "The Legendary Log! Red-Haired Shanks!",
    "tokyopiratesfestival2018": "Tokyo Pirates Festival",
}


ARC_NAMES = {simplified(entry["name"]): entry["name"] for entry in ARCS}
ARC_NAMES.update(HEADING_ALIASES)
SAGA_NAMES = {simplified(entry["saga"]) for entry in ARCS}
ARC_ORDER = {entry["name"]: index for index, entry in enumerate(ARCS)}


def simplified_title(title):
    """'One Piece Film: Red' and 'Film Red' -> 'red', for movie and game titles."""
    title = re.sub(r"one piece|film", "", title.lower())
    return re.sub(r"[^a-z0-9]", "", title)


def non_canon_titles():
    """All movies, specials and games our characters come from: simplified -> title."""
    titles = {}
    for c in load_json(CHARACTERS_FILE, []):  # the raw list, so this runs before the cleaner
        if c.get("non_canon_source"):
            title = common_source(c["non_canon_source"])
            titles[simplified_title(title)] = title
    return titles


NON_CANON_TITLES = non_canon_titles()


# Headings that are another form of a known title: pattern -> title they belong to
TITLE_PATTERNS = [
    (re.compile(r"premier(?: show)? \d{4}", re.IGNORECASE), "One Piece Premier Show"),
    (re.compile(r"^pirate sweeping operation", re.IGNORECASE), "One Piece Pirate Sweeping Operation"),
    (re.compile(r"^open upon the great sea! a father's huge, huge dream", re.IGNORECASE), "A Father's Huge, HUGE Dream"),
    (re.compile(r"ocean's navel", re.IGNORECASE), "Adventure in the Ocean's Navel"),
    (re.compile(r"^one piece film: gold episode 0", re.IGNORECASE), "One Piece Film: Gold"),
    (re.compile(r"^straw hat separation adventure", re.IGNORECASE), "Straw Hat's Separation Serial"),
]


def non_canon_of(heading):
    """The movie, special or game a heading names, or None."""
    if simplified(heading) in EXTRA_TITLES:
        return EXTRA_TITLES[simplified(heading)]
    for pattern, title in TITLE_PATTERNS:
        if pattern.search(heading):
            return NON_CANON_TITLES.get(simplified_title(title), title)
    title = common_source(heading)
    return NON_CANON_TITLES.get(simplified_title(title))


def is_saga_heading(heading):
    """'Whole Cake Island Saga' -> True."""
    return re.search(r"\bsaga\s*$", heading.strip(), re.IGNORECASE) is not None


def arc_of(heading):
    """The arc a heading names, or None: 'Wano Country Arc' -> 'Wano Country'."""
    # 'Whole Cake Island Saga' is the saga, not the arc of the same name
    if is_saga_heading(heading):
        return None
    key = simplified(heading)
    if key in ARC_NAMES:
        return ARC_NAMES[key]
    # 'Wano Country Arc (Act 1)' or 'Dressrosa Arc: The Colosseum' -> the part before
    key = simplified(re.split(r"\s*[(:]", heading)[0])
    return ARC_NAMES.get(key)


def page_arcs(page, html, unmatched):
    """All arcs named in the history of a page and its history subpages."""
    headings, links = read_page(html)
    found = []
    parts = [section(headings, "history")]
    for target in dict.fromkeys(links):
        rest = target.removeprefix(page + "/")
        if target != rest and "History" in rest:
            sub_html = load_page(target)
            if sub_html is not None:
                parts.append(read_page(sub_html)[0])
    for part in parts:
        for index, (level, text) in enumerate(part):
            arc = arc_of(text) or non_canon_of(text)
            if arc:
                found.append(arc)
            elif is_saga_heading(text):
                # A saga with only text below it ('Wano Country Saga' and no arc heading)
                # stands for its arc of the same name, if there is one
                below = []
                for sub_level, sub_text in part[index + 1:]:
                    if sub_level <= level:
                        break
                    below.append(sub_text)
                same_name = ARC_NAMES.get(simplified(text))
                if same_name and not any(arc_of(t) or non_canon_of(t) for t in below):
                    found.append(same_name)
            elif simplified(text) not in SAGA_NAMES:
                unmatched[text] += 1
    # Story arcs in their order, then movies and specials
    return sorted(set(found), key=lambda arc: (ARC_ORDER.get(arc, len(ARC_ORDER)), arc))


def main():
    characters = load_json(CHARACTERS_FILE, [])
    by_page = defaultdict(list)
    for c in characters:
        if c.get("url"):
            by_page[page_name_from_url(c["url"]).split("#")[0]].append(c["name"])

    history = {}
    unmatched = Counter()
    for number, (page, members) in enumerate(by_page.items(), start=1):
        if number % 100 == 0:
            print(f"{number}/{len(by_page)} pages read")
        html = load_page(page)
        if html is None:
            continue
        arcs = page_arcs(page, html, unmatched)
        for member in members:
            # Two pages can carry the same name (Zoro and the Zoro of Chin Piece): join them
            joined = set(history.get(member, [])) | set(arcs)
            if joined:
                history[member] = sorted(joined, key=lambda arc: (ARC_ORDER.get(arc, len(ARC_ORDER)), arc))

    save_json(HISTORY_FILE, history)

    counts = Counter(len(arcs) for arcs in history.values())
    per_arc = Counter(arc for arcs in history.values() for arc in arcs)
    lines = [
        f"{len(history)} characters with arcs",
        "arcs per character: " + ", ".join(f"{n}: {counts[n]}" for n in sorted(counts)),
        "",
        "=== Characters per arc ===",
    ]
    for entry in ARCS:
        lines.append(f"{per_arc[entry['name']]:6}  {entry['name']}")
    lines += ["", "=== Characters per movie, special and game ==="]
    for title, count in sorted(per_arc.items(), key=lambda item: -item[1]):
        if title not in ARC_ORDER:
            lines.append(f"{count:6}  {title}")
    lines += ["", "=== Headings in History that are no arc (most common) ==="]
    for text, count in unmatched.most_common(150):
        lines.append(f"{count:6}  {text}")
    lines += ["", "=== Examples ==="]
    for name in ["Curly Dadan", "Hody Jones", "Monkey D. Luffy", "Nefertari Vivi", "Roronoa Zoro"]:
        lines.append(f"{name}: {', '.join(history.get(name, []))}")
    with open(REPORT_FILE, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    print(f"Wrote {HISTORY_FILE} and {REPORT_FILE}")


if __name__ == "__main__":
    main()