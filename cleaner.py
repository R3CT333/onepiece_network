import re
from collections import Counter, defaultdict

from places import (
    IGNORED_PLACES, OTHER, PLACE_RENAMES, SPLIT_BY_CANON, TOP_LEVEL, is_known, path_to,
)
from groups import AFFILIATION_PARENTS, OCCUPATION_PARENTS, parents_of
from arcs import ARCS, SAGA_PARTS, find_arc, volume_of
from scraper import (
    BLADES_FILE,
    CATEGORIES_FILE,
    CATEGORY_TREES_FILE,
    RELATIONSHIPS_FILE,
    HISTORY_FILE,
    CHARACTERS_FILE,
    COVER_STORIES_FILE,
    INFOBOXES_FILE,
    load_json,
    page_name_from_url,
    save_json,
)

CLEAN_FILE = "data/characters.json"

# Character list field -> our field name. Fields not listed keep their name.
LIST_FIELD_RENAMES = {
    "type": "non_canon_type",
    "number": "non_canon_number",
}

# Wiki infobox field -> our field name. Fields not listed here are dropped.
FIELD_MAP = {
    "first": "debut",
    "status": "status",
    "jname": "japanese_name",
    "birthname": "birth_name",
    "alias": "aliases",
    "epithet": "epithets",
    "occupation": "occupations",
    "affiliation": "affiliations",
    "residence": "residences",
    "origin": "origin",
    "homeland": "origin",
    "birth": "birthday",
    "birthday": "birthday",
    "age": "age",
    "age2": "age_at_death",
    "height": "height",
    "blood type": "blood_type",
    "bounty": "bounty",
    "dfname": "devil_fruit_name",
    "dfename": "devil_fruit_english_name",
    "dftype": "devil_fruit_type",
    "dfname2": "devil_fruit_name_2",
    "dfename2": "devil_fruit_english_name_2",
    "dftype2": "devil_fruit_type_2",
    "jva": "japanese_voice_actors",
    "liveaction": "live_action_actors",
    "doriki": "doriki",
}

# Fields that should contain a plain whole number
NUMBER_FIELDS = ["chapter", "episode", "year", "non_canon_number"]

# Raw status -> clean status
STATUS_MAP = {
    "Alive": "Alive",
    "Deceased": "Deceased",
    "Unknown": "Unknown",
    "Destroyed": "Deceased",  # Going Merry
    "Active": "Alive",  # Queen Mama Chanter
}

# XF must come before X, otherwise 'XF' would be read as 'X'
BLOOD_TYPES = ["XF", "F", "S", "X"]

DEVIL_FRUIT_CLASSES = ["Paramecia", "Zoan", "Logia", "Unknown"]
DEVIL_FRUIT_SUBTYPES = ["Mythical", "Ancient"]

# Fields with several equal entries, each with name, sub, former and notes.
# Entries are separated by ';' or ','.
LIST_FIELDS = ["affiliations", "occupations"]

# Like LIST_FIELDS, but a comma means 'lies in': 'Flower Capital , Wano Country'
PLACE_FIELDS = ["residences", "origin"]

# Like LIST_FIELDS, but on shared pages each entry may belong to one member only
CAST_FIELDS = ["japanese_voice_actors", "live_action_actors"]

# Fields only shown to the user, stored as plain lists of names
DISPLAY_LIST_FIELDS = ["aliases", "epithets"]

# Entries whose commas belong to the name and must not be split
NO_SPLIT_PREFIXES = ("Caretaker of", "guardian of")

# Bracket notes meaning the entry no longer applies (compared in lower case)
FORMER_NOTES = {
    "former",
    "formerly",
    "disbanded",
    "dissolved",
    "defected",
    "resigned",
    "retired",
    "revoked",
    "betrayed",
    "in life",
    "promoted",
    "demoted",
}

# Bracket notes describing the kind of entry, kept for later decisions
OTHER_NOTES = {
    "undercover",
    "cover",
    "espionage",
    "double agent",
    "ruse",
    "secret",
    "clandestine",
    "temporary",
    "temporarily",
    "self-proclaimed",
    "self proclaimed",
    "acting",
    "semi-retired",
    "movie",
    "filler",
    "anime only",
    "post mortem",
    "post-mortem",
    "pre-timeskip",
    "illegitimate",
    "descended",
    "supporter",
    "fictional",
    "rumored",
    "soul",
    "public",
}

# Variants of the same note -> one spelling
NOTE_ALIASES = {
    "temporarily": "temporary",
    "self proclaimed": "self-proclaimed",
    "post-mortem": "post mortem",
}

# Words before a number that make it approximate, longest first
QUALIFIER_WORDS = [
    ("at least", "+"),
    ("more than", "+"),
    ("over", "+"),
    ("less than", "-"),
    ("younger than", "-"),
    ("under", "-"),
    ("almost", "-"),
    ("approximately", "±"),
    ("roughly", "±"),
    ("around", "±"),
    ("about", "±"),
]

# Height entries that describe the current height
CURRENT_HEIGHT_TAGS = ["after timeskip", "post-timeskip", "post timeskip", "current"]

# Shared pages with one combined height: page -> member it belongs to
COMBINED_HEIGHT_OWNERS = {"Baskerville": "And"}

# Height units -> factor to convert into cm
HEIGHT_UNITS = {"km": 100000, "m": 100, "cm": 1, "mm": 0.1}

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# Category prefixes that only mark the medium, cut off before looking a category up
CATEGORY_PREFIXES = ("Non-Canon ", "One-Shot ")

# Categories the wiki does not file under our topic trees, added by hand
EXTRA_CATEGORY_PATHS = {
    "fighting_styles": {
        "Snipers": [["Fighters Who Use Weapons", "Snipers"]],
        "Archers": [["Fighters Who Use Weapons", "Archers"]],
        "Water Gun Users": [["Fighters Who Use Weapons", "Gunmen", "Water Gun Users"]],
    },
}

# Categories the wiki misses for a whole group of characters: name pattern -> category
NAME_CATEGORIES = [
    (re.compile(r"^PX-"), "Pacifista"),  # the PX units are the original Pacifista
]

# Categories that are wrong or misleading for a page, ignored by hand
IGNORED_CATEGORIES = {
    "Franky": {"Toys"},  # only mistaken for a toy in Dressrosa
}

# Categories inside a topic tree that are not really part of that topic:
# replaced by another category of the same tree, or ignored if replaced by None
THEME_CATEGORY_REPLACEMENTS = {
    "races": {"Gorgon Sisters": "Kuja"},  # a title of the three Boa sisters, not a race
}

# Top level places of the world, see places.py
REGIONS = set(TOP_LEVEL)

# Haki categories -> short names
HAKI_NAMES = {
    "Armament Haki Users": "Armament",
    "Observation Haki Users": "Observation",
    "Supreme King Haki Users": "Supreme King",
    "Voice of All Things Hearers": "Voice of All Things",
}

# All vice admirals use these, as the wiki states
VICE_ADMIRAL_HAKI = {"Armament", "Observation"}

# Occupations the wiki writes in two ways: 'Pirate Captain' (Roger) or 'Pirate' and
# 'Captain' as two entries (Bluejam). Split into the separate entries everywhere.
OCCUPATION_SPLITS = {
    "Pirate Captain": ["Pirate", "Captain"],
    "Pirate Captain / Admiral": ["Pirate", "Captain"],
}

# Affiliations the wiki writes in several ways: old name -> (new name, sub or None).
# A sub of the old entry is kept behind the new sub.
AFFILIATION_MERGES = {
    # All Marine units are Marines, the unit becomes the sub
    "Marine": ("Marines", None),
    "Marine Headquarters": ("Marines", "Headquarters"),
    "Marine 153rd Branch": ("Marines", "153rd Branch"),
    "Marine 16th Branch": ("Marines", "16th Branch"),
    "Marine 77th Branch": ("Marines", "77th Branch"),
    "Marines G-1 Branch": ("Marines", "G-1"),
    "8th Branch": ("Marines", "8th Branch"),
    "Marine G-5": ("Marines", "G-5"),
    "G-2": ("Marines", "G-2"),
    "G-5": ("Marines", "G-5"),
    "G-8": ("Marines", "G-8"),
    "G-14": ("Marines", "G-14"),
    "G-F Marine Base": ("Marines", "G-F"),
    "Loguetown Marine Base": ("Marines", "Loguetown Branch"),
    "Marines 18th Fleet Gallery": ("Marines", "18th Fleet Gallery"),
    "Marines Photography Department": ("Marines", "Photography Department"),
    "Black Cage Corps": ("Marines", "Black Cage Corps"),
    # Small Cipher Pol units (CP0 and CP9 stay their own groups)
    "CP5": ("Cipher Pol", "CP5"),
    "CP6": ("Cipher Pol", "CP6"),
    "CP7": ("Cipher Pol", "CP7"),
    "CP8": ("Cipher Pol", "CP8"),
    # Parts of a bigger group
    "Whitebeard Pirates 2nd Division": ("Whitebeard Pirates", "2nd Division"),
    "Arabasta": ("Arabasta Kingdom", None),
    "Arabasta Kingdom Guard Squad": ("Arabasta Kingdom", "Guard Squad"),
    "Tontatta Kingdom Scouting Unit": ("Tontatta Kingdom", "Scouting Unit"),
    "Kouzuki Family Oniwabanshu": ("Kouzuki Family", "Oniwabanshu"),
    "Mermaid Cafe Dancers": ("Mermaid Cafe", None),
    "World Government Orphanage": ("World Government", "Orphanage"),
    "Thriller Bark": ("Thriller Bark Pirates", None),
    "Baratie Number Two": ("Baratie", None),
    "Musketeers": ("Inuarashi Musketeer Squad", None),
    "Davy Family": ("Clan of D.", "Davy Family"),
    # Other spellings of the same group
    "Drayke Pirates": ("Drake Pirates", None),
    "Nox Expedition Party\\Pirates": ("Nox Pirates", None),
    "The Deacon": ("Deacon", None),
    "Subordinates of the Whitebeard Pirates": ("Subordinate of the Whitebeard Pirates", None),
}

# Sub-groups that are groups of their own: 'Marines (SWORD)' -> 'Marines' and 'SWORD'
OWN_GROUP_SUBS = {"SWORD"}

# 'Ally of the Whitebeard Pirates' -> 'Whitebeard Pirates' with a note, so it counts half
AFFILIATION_NOTE_PATTERNS = [
    (re.compile(r"^Ally of the (.+)$"), "ally"),
    (re.compile(r"^Subordinate of the (.+)$"), "subordinate"),
]

# --- Occupations: 'King of Arabasta' -> 'King' and similar ---

# 'X of Y' becomes X if X is one of these, or an occupation that also occurs on its own
OCCUPATION_HEADS = {
    "King", "Queen", "Prince", "Princess", "Captain", "Commander", "Supreme Commander",
    "Base Commander", "Leader", "Chief", "Ruler", "Minister", "Mayor", "Daimyo", "Shogun",
    "Warrior God", "Guardian", "President", "Vice President", "Chairman", "Boss",
}

# 'X of Y' that is a title of its own and stays as it is
OCCUPATION_KEEP = {
    "Chief of Staff", "Emperor of the Underworld", "Empress of the Underworld",
    "Empress of Amazon Lily", "Admiral of Pirate Island", "King of the World", "God's Guard",
}

# Ranks that the wiki writes with and without 'Marine': 'Marine Commodore' -> 'Commodore'.
# 'Marine Captain' stays, otherwise Marine captains would mix with all pirate captains.
MARINE_RANKS = {
    "Admiral", "Vice Admiral", "Rear Admiral", "Commodore", "Lieutenant Commander",
    "Lieutenant", "Lieutenant Junior Grade", "Ensign", "Chief Petty Officer",
    "Seaman Recruit", "Seaman First Class", "Commander", "Instructor",
}

# Single renames: other spellings, female forms and similar
OCCUPATION_RENAMES = {
    "Marine soldier": "Marine",
    "Commissioned Marine Officer": "Marine Officer",
    "High Ranking Marine": "Marine Officer",
    "Actress": "Actor",
    "Waitress": "Waiter",
    "Priestess": "Priest",
    "Songstress": "Singer",
    "Saleswoman": "Salesman",
    "Salesperson": "Salesman",
    "Proprietess": "Proprietor",
    "Arms Shop Proprietress": "Arms Shop Proprietor",
    "Conwoman": "Con Artist",
    "Conman": "Con Artist",
    "Con artist": "Con Artist",
    "Chore Girl": "Chore Boy",
    "Housewife": "Homemaker",
    "Housemother": "Housefather",
    "Shoe shiner": "Shoeshiner",
    "Dock 1 Foreman": "Dock One Foreman",
    "Fireman": "Firefighter",
    "Mercenaries": "Mercenary",
    "Patissier": "Pastry Chef",
    "Cafe Pâtissier": "Pastry Chef",
    "Prisoner of the Great Prison": "Prisoner",
    "Princesses of the Roshwan Kingdom": "Princess",
    "Lieutenants of the Divine Soldiers": "Lieutenant",
    "Elementary school students": "Student",
}

# Occupations that only repeat an affiliation: 'Member of the Super Spot-Billed Duck Troops'
IGNORED_OCCUPATION_PATTERN = re.compile(r"^Member of ", re.IGNORECASE)

# Roles of someone: "Iceburg's pet" -> 'Pet', but "Heaven's Gate Inspector" stays
POSSESSIVE_ROLES = {
    "pet", "steed", "horse", "sword", "shield", "spy", "servant", "secretary",
    "assistant", "bodyguard", "subordinate", "henchman", "maid", "doctor",
}

ORDINAL_PATTERN = re.compile(r"^\d+(st|nd|rd|th) ")  # '12th Division Commander'
DIRECTION_PATTERN = re.compile(r"^(East|West|North|South|G) Army ")  # 'East Army Commander'
POSSESSIVE_PATTERN = re.compile(r"^.+'s? (\w+)$")  # "Iceburg's pet" -> 'Pet'

# --- Non-canon sources ---

NON_CANON_SOURCE_MERGES = {
    "WANTED": "Wanted!",
    "Jump Super Stars (One-Shot)": "Jump Super Stars",
    "One Piece - Defeat Him! The Pirate Ganzack (Novel)": "One Piece - Defeat Him! The Pirate Ganzack",
    "Romance Dawn, Version 1": "Romance Dawn",
    "Romance Dawn, Version 2": "Romance Dawn",
    "One Piece Odyssey , Reunion of Memories": "One Piece Odyssey",
    "Tokyo One Piece Tower X DAZZLE Immersive Theater: When the Box of Time Opens": "Tokyo One Piece Tower",
    "One Piece Card Battle Hobby Strongest Kizuna Boost": "One Piece Kizuna Boost",
    "One Piece Kizuna Boost Card Battle Special Manga!": "One Piece Kizuna Boost",
}
NON_CANON_SOURCE_PATTERNS = [
    (re.compile(r"^One Piece Premier Show \d{4}$"), "One Piece Premier Show"),
]

# Affiliations that say nothing about a group
IGNORED_AFFILIATIONS = {
    "None", "Civilian", "Neutral civilian", "Neutral Civilian", "Criminal", "Criminal brand",
    "Boss", "Governor", "Slavery", "Sealed", "Easter Egg",
    "His own crew", "his own crew", "His original crew", "his own Mafia Family",
    "An unnamed crew", "Pirate crew", "unnamed gang", "Unnamed kingdom",
}

# Blade names that do not name a specific blade
IGNORED_BLADE_NAMES = {"Unknown"}

# Order of the fields in the clean file, grouped by topic
FIELD_ORDER = [
    # Identity
    "name",
    "display_name",
    "page",
    "url",
    "canon",
    "japanese_name",
    "birth_name",
    "aliases",
    "epithets",
    # Debut and story
    "year",
    "chapter",
    "episode",
    "debut_volume",
    "debut_arc",
    "debut_arc_type",
    "debut_saga",
    "debut_part",
    "debut_on_cover",
    "cover_stories",
    "arcs",
    "antagonist_sagas",
    "non_canon_type",
    "non_canon_number",
    "non_canon_source",
    # Person
    "status",
    "gender",
    "transgender",
    "races",
    "age",
    "age_qualifier",
    "height",
    "height_qualifier",
    "blood_type",
    "blood_type_extra",
    "birthday_month",
    "birthday_day",
    "birthday_note",
    # Places
    "origin",
    "residences",
    # Groups and roles
    "affiliations",
    "occupations",
    # Strength
    "bounty",
    "bounty_qualifier",
    "bounty_is_equivalent",
    "doriki",
    "haki",
    "fighting_styles",
    "named_blades",
    # Devil fruits
    "devil_fruit_name",
    "devil_fruit_english_name",
    "devil_fruit_class",
    "devil_fruit_subtype",
    "devil_fruit_artificial",
    "devil_fruit_awakened",
    "devil_fruit_name_2",
    "devil_fruit_english_name_2",
    "devil_fruit_class_2",
    "devil_fruit_subtype_2",
    "devil_fruit_artificial_2",
    # Cast
    "japanese_voice_actors",
    "live_action_actors",
    # Relationships
    "relationships",
]

# Japanese characters (hiragana, katakana, kanji)
JAPANESE_PATTERN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")

# A complete bracket expression like '( ... )'
BRACKET_PATTERN = re.compile(r"\([^)]*\)")

# A number like '3,000,000,000' or '156.6'
NUMBER_PATTERN = re.compile(r"\d[\d,]*(?:\.\d+)?")

# A range like '12-13'
RANGE_PATTERN = re.compile(r"\d\s*-\s*\d")


# --- Stage 1: merge list and infobox ---


def empty_to_none(value):
    """Turn empty strings into None, leave everything else unchanged."""
    if value == "":
        return None
    return value


def select_fields(infobox):
    """Keep only the wanted infobox fields, renamed. Missing fields become None."""
    result = dict.fromkeys(FIELD_MAP.values())
    for wiki_key, value in infobox.items():
        new_key = FIELD_MAP.get(wiki_key)
        if new_key is not None:
            result[new_key] = empty_to_none(value)
    return result


def merge_character(character, infoboxes):
    """Combine a character from the list with its infobox."""
    merged = {}
    for key, value in character.items():
        new_key = LIST_FIELD_RENAMES.get(key, key)
        merged[new_key] = empty_to_none(value)

    url = character["url"]
    page = page_name_from_url(url) if url else None
    merged["page"] = page

    # Links to a section of another page carry that page's infobox, not the character's
    infobox = {}
    if page is not None and "#" not in page:
        infobox = infoboxes.get(page, {})

    merged.update(select_fields(infobox))
    return merged


def merge_duplicates(characters):
    """Merge characters that appear in both lists (same name and page)."""
    by_key = {}
    for character in characters:
        key = (character["name"], character["page"])
        if key not in by_key:
            by_key[key] = character
            continue

        # Fill gaps of the first entry with values from the duplicate
        existing = by_key[key]
        for field, value in character.items():
            if existing[field] is None and value is not None:
                existing[field] = value
        existing["canon"] = existing["canon"] or character["canon"]
        print(f"Merged duplicate: {character['name']}")

    return list(by_key.values())


# --- Helpers used by several cleaning steps ---


def is_member_name(text, name):
    """True if text names this character, e.g. 'Nutmeg' for 'Charlotte Nutmeg'."""
    return name == text or name.endswith(" " + text)


def value_for_member(value, name):
    """Pick 'XF' for And from 'Bas: X ; And: XF'. None if the name is missing."""
    per_member = {}
    for part in value.split(";"):
        member, _, member_value = part.partition(":")
        per_member[member.strip()] = member_value.strip()
    return per_member.get(name)


def bracket_tokens(text):
    """All comma separated parts inside brackets: '19 (Mozu, debut)' -> ['Mozu', 'debut']."""
    tokens = []
    for content in re.findall(r"\(([^)]*)\)", text):
        tokens.extend(token.strip() for token in content.split(","))
    return tokens


def names_any(text, names):
    """True if the brackets of text name any of the given characters."""
    return any(is_member_name(token, name) for token in bracket_tokens(text) for name in names)


def split_outside_brackets(text, separators):
    """Split at separators, but not inside brackets: 'A (x, y), B' -> ['A (x, y)', 'B']."""
    parts = []
    current = ""
    depth = 0
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(depth - 1, 0)

        if char in separators and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    return [part.strip() for part in parts if part.strip()]


def split_entries(value):
    """Split 'A ; ; B' into ['A', 'B']."""
    return [part.strip() for part in value.split(";") if part.strip()]


def tidy_number(number):
    """Turn 42.0 into 42, keep 156.6 as it is."""
    if number == int(number):
        return int(number)
    return number


def parse_number(text):
    """Read 'At least 1,000,000' as (1000000, '+'), '12-13' as (12.5, '±')."""
    text = text.strip()
    numbers = NUMBER_PATTERN.findall(text)
    if not numbers:
        return None, None
    values = [float(number.replace(",", "")) for number in numbers]

    if RANGE_PATTERN.search(text) and len(values) >= 2:
        return tidy_number((values[0] + values[1]) / 2), "±"

    qualifier = None
    lower = text.lower()
    for word, symbol in QUALIFIER_WORDS:
        if lower.startswith(word):
            qualifier = symbol
            break
    if re.search(r"\d\+", text):  # like '1,000+'
        qualifier = "+"

    return tidy_number(values[0]), qualifier


def drop_parent_paths(paths):
    """Keep only the longest paths: drop ['A', 'B'] if ['A', 'B', 'C'] is also there."""
    unique = {tuple(path) for path in paths}
    return [
        list(path) for path in unique
        if not any(len(other) > len(path) and other[:len(path)] == path for other in unique)
    ]


# Race categories the wiki files in two places: (race, first sub level) -> race to use
RACE_MOVES = {
    ("Humans", "Human Hybrids"): "Hybrids",  # also filed under Hybrids, keep them all there
}


def move_race_entries(entries):
    """Put race entries that the wiki files in two places into one, see RACE_MOVES."""
    if not entries:
        return entries
    moved = []
    for entry in entries:
        first_sub = (entry["sub"] or "").split(",")[0].strip()
        name = RACE_MOVES.get((entry["name"], first_sub), entry["name"])
        new = {**entry, "name": name}
        if not any(e["name"] == new["name"] and e["sub"] == new["sub"] for e in moved):
            moved.append(new)
    return moved


def complete_tree_paths(tree):
    """The scraper opens a category reachable on several ways only once, so the
    categories below it only got the path through the first way. Rebuild every path
    from all parents: Pacifista lies below Laser Weapon Users, which lies below
    Technology and Weapons, so Pacifista gets both paths."""
    parents = {}
    for name, paths in tree.items():
        parents[name] = {tuple(path[:-1]) for path in paths}

    complete = {}

    def all_paths(name, visiting=()):
        if name in complete:
            return complete[name]
        if name in visiting:
            return []
        result = []
        for parent_path in parents.get(name, {()}):
            if not parent_path:
                result.append([name])
                continue
            for path in all_paths(parent_path[-1], visiting + (name,)):
                result.append(path + [name])
        complete[name] = result
        return result

    return {name: all_paths(name) for name in tree}


def entries_from_paths(paths, start, all_branches=False):
    """Turn category paths into list entries: first level as name, the rest as sub.

    A category filed in several branches (like 'Laser Weapon Users' under Technology and
    under Weapons) is kept only once, or with all_branches in every branch.
    """
    entries = {}
    seen_leaves = set()
    for path in sorted(drop_parent_paths(paths), key=len):
        rest = path[start:]
        if not rest or (path[-1] in seen_leaves and not all_branches):
            continue
        seen_leaves.add(path[-1])
        sub = ", ".join(rest[1:]) or None
        entries[(rest[0], sub)] = {"name": rest[0], "sub": sub, "former": False, "notes": []}
    return sorted(entries.values(), key=lambda e: (e["name"], e["sub"] or "")) or None


# --- Stage 2: clean individual fields ---


def to_int(value, field, name):
    """Turn '0551' into 551. Anything that is not only digits becomes None."""
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    print(f"Dropped {field} of {name}: {value!r}")
    return None


# Real debuts for characters whose list entry is chapter 0 or episode 0 (the Strong World
# specials): name -> fields to set. Chapter 0 itself stays for those only seen there.
DEBUT_FIXES = {
    "Curly Dadan": {"episode": 493},
    "Portgas D. Rouge": {"episode": 459},
    "Vista": {"episode": 462},
    "Kong": {"chapter": 594, "episode": 511},
    "Shiki": {"episode": 425},  # chapter 0 stays: in the manga only seen there
    # Roger Pirates: first really seen with the whole crew in chapter and episode 966
    "Doringo": {"chapter": 966, "episode": 966},
    "Seagull Guns Nozdon": {"chapter": 966, "episode": 966},
    "Sunbell": {"chapter": 966, "episode": 966},
    "Taro": {"chapter": 966, "episode": 966},
}


def fix_debut(character):
    """Replace a chapter 0 / episode 0 debut by the real one, see DEBUT_FIXES."""
    character.update(DEBUT_FIXES.get(character["name"], {}))


def clean_numbers(character):
    """Convert all plain number fields of a character."""
    for field in NUMBER_FIELDS:
        character[field] = to_int(character[field], field, character["name"])


def fill_filler_episode(character):
    """For filler characters the debut episode is stored as non_canon_number."""
    if character["episode"] is None and character["non_canon_type"] == "Filler":
        character["episode"] = character["non_canon_number"]


def debut_volume(character, on_cover):
    """The volume of the debut chapter, for canon characters only. Debuts in a cover story
    are left out: which volume shows them is not clear (to be added by hand later)."""
    if not character["canon"] or on_cover:
        return None
    return volume_of(character["chapter"])


def clean_debut_arc(character):
    """Find volume, arc, saga and part of the debut from chapter or episode."""
    debut = character.pop("debut") or ""
    on_cover = re.search(r"\(\s*cover", debut, re.IGNORECASE) is not None
    character["debut_on_cover"] = on_cover
    character["debut_volume"] = debut_volume(character, on_cover)

    entry = None
    if character["chapter"] is not None:
        # A cover page debut belongs to the cover story, if there is one
        if on_cover:
            entry = find_arc(character["chapter"], "chapters", ["cover"])
        if entry is None:
            entry = find_arc(character["chapter"], "chapters", ["main"])
        if entry is None:
            entry = find_arc(character["chapter"], "chapters", ["special"])  # chapter 0

    # No arc by chapter (anime only): try the episode
    if entry is None:
        episode = character["episode"]
        if episode is None and character["non_canon_type"] == "Filler":
            episode = character["non_canon_number"]
        if episode is not None:
            entry = find_arc(episode, "episodes", ["main", "filler", "special"])
            if entry is None:
                entry = find_arc(episode, "episodes", ["cover"])

    character["debut_arc"] = entry["name"] if entry else None
    character["debut_arc_type"] = entry["type"] if entry else None
    character["debut_saga"] = entry["saga"] if entry else None
    character["debut_part"] = SAGA_PARTS[entry["saga"]] if entry else None


def clean_status(character):
    """Reduce the status to Alive, Deceased or Unknown."""
    value = character["status"]
    if value is None:
        return
    if value not in STATUS_MAP:
        print(f"Unknown status of {character['name']}: {value!r}")
        character["status"] = None
        return
    character["status"] = STATUS_MAP[value]


def parse_blood_type(text):
    """Split 'S (RH-)' into ('S', 'RH-') and 'F' into ('F', None)."""
    text = text.strip()
    for base in BLOOD_TYPES:
        if text.startswith(base):
            extra = text[len(base):].strip(" ()")
            return base, extra or None
    return None, None


def clean_blood_type(character):
    """Split the blood type into base type and extra note."""
    value = character["blood_type"]
    character["blood_type_extra"] = None
    if value is None:
        return

    # Shared pages list one type per member, like 'Bas: X ; And: XF'
    if ":" in value:
        value = value_for_member(value, character["name"])
        if value is None:
            print(f"No own blood type found for {character['name']}")
            character["blood_type"] = None
            return

    base, extra = parse_blood_type(value)
    if base is None:
        print(f"Unknown blood type of {character['name']}: {value!r}")
    character["blood_type"] = base
    character["blood_type_extra"] = extra


def clean_birthday(character, page_members):
    """Split 'May 5th (Children's Day)' into month 5, day 5 and a note."""
    value = character.pop("birthday")
    character["birthday_month"] = None
    character["birthday_day"] = None
    character["birthday_note"] = None
    if value is None:
        return

    # Shared pages may list one birthday per member, like 'Bas: March 30th ; ...'
    if ":" in value:
        value = value_for_member(value, character["name"])
        if value is None:
            return

    entries = split_entries(value)

    # Shared pages may name the member in brackets, like 'January 7th (Mozu)'
    members = page_members.get(character["page"], [])
    if len(members) >= 2 and any(names_any(e, members) for e in entries):
        entries = [e for e in entries if names_any(e, [character["name"]])]

    if not entries:
        return

    # The first entry is the main birthday, later ones come from other sources
    entry = entries[0]
    match = re.search(r"(" + "|".join(MONTHS) + r")\s+(\d+)", entry)
    if match is None:
        print(f"Unknown birthday of {character['name']}: {value!r}")
        return

    character["birthday_month"] = MONTHS.index(match.group(1)) + 1
    character["birthday_day"] = int(match.group(2))

    # Remaining bracket text is a note like 'Children's Day', member names excluded
    notes = [
        token
        for token in bracket_tokens(entry)
        if token and not any(is_member_name(token, m) for m in members)
    ]
    character["birthday_note"] = ", ".join(notes) or None


def clean_names(character, page_members):
    """Drop group names on shared pages, remove brackets from the birth name."""
    if len(page_members.get(character["page"], [])) >= 2:
        character["japanese_name"] = None
        character["birth_name"] = None
        return

    if character["birth_name"] is not None:
        character["birth_name"] = BRACKET_PATTERN.sub("", character["birth_name"]).strip()


def parse_devil_fruit_type(text):
    """Split 'Mythical Zoan ( Artificial )' into ('Zoan', 'Mythical', True)."""
    if text is None:
        return None, None, None

    # Luffy: officially listed as Paramecia, actually a Mythical Zoan.
    # The true type comes after the separator.
    if ";" in text:
        text = text.split(";")[-1]

    words = text.replace("(", " ").replace(")", " ").split()

    fruit_class = None
    for candidate in DEVIL_FRUIT_CLASSES:
        if candidate in words:
            fruit_class = candidate

    subtype = None
    for candidate in DEVIL_FRUIT_SUBTYPES:
        if candidate in words:
            subtype = candidate

    artificial = "Artificial" in words
    return fruit_class, subtype, artificial


def clean_devil_fruit(character, suffix=""):
    """Replace devil_fruit_type with class, subtype and artificial."""
    value = character.pop("devil_fruit_type" + suffix)
    fruit_class, subtype, artificial = parse_devil_fruit_type(value)

    if value is not None and fruit_class is None:
        print(f"Unknown devil fruit type of {character['name']}: {value!r}")

    character["devil_fruit_class" + suffix] = fruit_class
    character["devil_fruit_subtype" + suffix] = subtype
    character["devil_fruit_artificial" + suffix] = artificial


def clean_devil_fruit_names(character, suffix=""):
    """Keep one name per fruit: the true name if given, else the first variant."""
    for field in ["devil_fruit_name" + suffix, "devil_fruit_english_name" + suffix]:
        value = character[field]
        if value is None:
            continue

        entries = split_entries(value)

        # A variant written completely in brackets is the true name (Luffy)
        true_names = [entry for entry in entries if entry.startswith("(")]
        if true_names:
            name = true_names[-1].strip("() ")
        else:
            name = BRACKET_PATTERN.sub("", entries[0]).strip()

        character[field] = name or None


def is_translation(text):
    """True for bracket contents that only translate the entry."""
    lower = text.lower()
    return (
        JAPANESE_PATTERN.search(text) is not None
        or lower.startswith("viz")
        or "english versions" in lower
    )


def tidy_entry_text(text):
    """Remove invisible characters and stray spaces: 'Abi 's family' -> 'Abi's family',
    'Anti- Marine Faction' -> 'Anti-Marine Faction'."""
    text = re.sub(r"[​-‏⁠﻿]", "", text)
    text = re.sub(r"\s+'s\b", "'s", text)
    text = re.sub(r"(\w)- (\w)", r"\1-\2", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_list_entry(text):
    """Split 'Beasts Pirates (Tobiroppo , former)' into name, sub, former and notes."""
    text = tidy_entry_text(text)
    brackets = re.findall(r"\(([^)]*)\)", text)
    name = BRACKET_PATTERN.sub("", text).strip()

    subs = []
    former = False
    notes = []

    for content in brackets:
        if is_translation(content):
            continue
        for token in re.split(r"[,;]", content):
            token = token.strip()
            if not token:
                continue
            lower = token.lower()
            if lower in FORMER_NOTES:
                former = True
            elif lower.startswith("formerly "):
                notes.append(token)
            elif lower in OTHER_NOTES:
                notes.append(NOTE_ALIASES.get(lower, lower))
            else:
                subs.append(token)

    return {
        "name": name,
        "sub": ", ".join(subs) or None,
        "former": former,
        "notes": notes,
    }


def clean_list_field(character, field):
    """Turn 'A ; B (former), C' into a list of structured entries."""
    value = character[field]
    if value is None:
        return

    entries = []
    # Not at semicolons inside brackets: 'Marines (Headquarters ; SWORD)' is one entry
    for part in split_outside_brackets(value, ";"):
        # Commas usually separate entries too, except in a few long names
        if part.startswith(NO_SPLIT_PREFIXES):
            pieces = [part]
        else:
            pieces = split_outside_brackets(part, ",")

        for piece in pieces:
            entry = parse_list_entry(piece)
            if entry["name"]:
                entries.append(entry)

    character[field] = entries or None


def clean_place_field(character, field):
    """Like a list field, but 'Flower Capital , Wano Country' names several places of one
    location. All of them are kept in the sub for now; build_place_paths sorts them."""
    value = character[field]
    if value is None:
        return

    entries = []
    for part in split_outside_brackets(value, ";"):
        entry = parse_list_entry(part)
        pieces = [piece.strip() for piece in entry["name"].split(",") if piece.strip()]
        pieces += [sub.strip() for sub in (entry["sub"] or "").split(",") if sub.strip()]
        if not pieces:
            continue
        entry["name"] = pieces[0]
        entry["sub"] = ", ".join(pieces[1:]) or None
        entries.append(entry)

    character[field] = entries or None


def clean_cast_field(character, field, page_members, all_names):
    """Like a list field, but keep only actors meant for this member on shared pages."""
    clean_list_field(character, field)
    entries = character[field]
    if entries is None:
        return

    members = page_members.get(character["page"], [])
    shared = len(members) >= 2

    kept = []
    for entry in entries:
        # A label in front, like 'Bas: Mahito Ōba' or 'Movie 1: Shinsuke Kasai'
        if ":" in entry["name"]:
            label, _, rest = entry["name"].partition(":")
            label, rest = label.strip(), rest.strip()
            if shared and any(is_member_name(label, n) for n in all_names):
                if not is_member_name(label, character["name"]):
                    continue
            else:
                entry["sub"] = ", ".join(s for s in [label, entry["sub"]] if s)
            entry["name"] = rest
            if not rest:
                continue

        if not shared or entry["sub"] is None:
            kept.append(entry)
            continue

        parts = [part.strip() for part in entry["sub"].split(",")]
        named_parts = [
            part for part in parts if any(is_member_name(part, n) for n in all_names)
        ]

        # No character named in the brackets: the actor belongs to everyone
        if not named_parts:
            kept.append(entry)
            continue

        # Character named: keep only if it is this one, without the name as sub
        if any(is_member_name(part, character["name"]) for part in named_parts):
            other_parts = [part for part in parts if part not in named_parts]
            entry["sub"] = ", ".join(other_parts) or None
            kept.append(entry)

    # A closed time span like '2005 - 2024' means the role has ended
    for entry in kept:
        if entry["sub"] and re.search(r"\d+\s*[-–]\s*\d+", entry["sub"]):
            entry["former"] = True

    character[field] = kept or None


def clean_display_list(character, field):
    """Turn '"Whitebeard" ( 白ひげ , ...) ; ; "..."' into a plain list of names."""
    value = character[field]
    if value is None:
        return

    names = []
    for part in value.split(";"):
        part = BRACKET_PATTERN.sub("", part)
        part = part.split("(")[0]  # remove broken brackets without an end
        part = part.replace(")", "").replace('"', "").strip()
        if part:
            names.append(part)

    character[field] = names or None


def clean_age(character, page_members):
    """Reduce age (or age at death) to the current biological age."""
    age_at_death = character.pop("age_at_death")
    value = age_at_death or character["age"]
    character["age"] = None
    character["age_qualifier"] = None
    if value is None:
        return

    # Shared pages may list one age per member, like 'Bas: 48 ; And: 53'
    if ":" in value:
        value = value_for_member(value, character["name"])
        if value is None:
            return

    entries = [e for e in split_entries(value) if "estimated" not in e.lower()]

    # Shared pages may name the member in brackets, like '19 (Mozu, debut)'
    members = page_members.get(character["page"], [])
    if len(members) >= 2 and any(names_any(e, members) for e in entries):
        entries = [e for e in entries if names_any(e, [character["name"]])]

    if not entries:
        return

    # The last entry is the most recent one
    entry = entries[-1]

    biological = re.search(r"biologically\s+(\d+)", entry)
    if biological:
        character["age"] = int(biological.group(1))
        return

    # Numbers in brackets ('born 42 years ago') are not the age itself
    number, qualifier = parse_number(BRACKET_PATTERN.sub("", entry))
    character["age"] = number
    character["age_qualifier"] = qualifier


def select_height_entry(entries):
    """Pick the entry describing the current height."""
    for entry in entries:
        if any(tag in entry.lower() for tag in CURRENT_HEIGHT_TAGS):
            return entry

    # Entries like '192 cm (age 39) ; 130 cm (age 13)': take the oldest age
    aged = []
    for entry in entries:
        match = re.search(r"\(age (\d+)\)", entry)
        if match:
            aged.append((int(match.group(1)), entry))
    if aged:
        return max(aged)[1]

    return entries[0]


def clean_height(character):
    """Reduce the height to the current value in cm."""
    value = character["height"]
    character["height"] = None
    character["height_qualifier"] = None
    if value is None:
        return

    # A combined height only belongs to the member carrying the others
    if "combined" in value.lower():
        owner = COMBINED_HEIGHT_OWNERS.get(character["page"])
        if owner != character["name"]:
            return

    entry = select_height_entry(split_entries(value))
    outside = BRACKET_PATTERN.sub("", entry)
    number, qualifier = parse_number(outside)
    if number is None:
        print(f"Unknown height of {character['name']}: {value!r}")
        return

    # Find the unit right after a number, like '5 km' or '729cm'
    unit = re.search(r"\d\s*(km|cm|mm|m)\b", outside)
    if unit is None:
        print(f"Unknown height unit of {character['name']}: {value!r}")
        return

    number = tidy_number(round(number * HEIGHT_UNITS[unit.group(1)], 2))
    character["height"] = number
    character["height_qualifier"] = qualifier


def clean_bounty(character):
    """Reduce the bounty to its highest value."""
    value = character["bounty"]
    character["bounty"] = None
    character["bounty_qualifier"] = None
    character["bounty_is_equivalent"] = None
    if value is None:
        return

    best = None
    for entry in split_entries(value):
        # A number outside brackets is a real bounty
        number, qualifier = parse_number(BRACKET_PATTERN.sub("", entry))
        from_bracket = False

        # A number only inside brackets is a Marine's bounty equivalent
        if number is None:
            number, qualifier = parse_number(entry.replace("(", " ").replace(")", " "))
            from_bracket = number is not None

        if number is not None and (best is None or number > best[0]):
            best = (number, qualifier, from_bracket)

    if best is None:
        if "unknown" in value.lower():
            character["bounty"] = "Unknown"
        else:
            print(f"Unknown bounty of {character['name']}: {value!r}")
        return

    character["bounty"], character["bounty_qualifier"], character["bounty_is_equivalent"] = best


def clean_doriki(character):
    """Turn the doriki into a number."""
    value = character["doriki"]
    if value is not None:
        character["doriki"], _ = parse_number(value)


def add_category_fields(character, categories, trees):
    """Gender, races, haki, fighting styles, antagonist sagas and awakening from categories."""
    page = character["page"]
    names = categories.get(page, []) if page and "#" not in page else []

    keys = set()
    for name in names:
        for prefix in CATEGORY_PREFIXES:
            name = name.removeprefix(prefix)
        keys.add(name)

    keys -= IGNORED_CATEGORIES.get(page, set())
    for pattern, category in NAME_CATEGORIES:
        if pattern.match(character["name"]):
            keys.add(category)

    def paths(theme):
        found = []
        replacements = THEME_CATEGORY_REPLACEMENTS.get(theme, {})
        for key in keys:
            key = replacements.get(key, key)
            if key is None:
                continue
            found.extend(trees.get(theme, {}).get(key, []))
            found.extend(EXTRA_CATEGORY_PATHS.get(theme, {}).get(key, []))
        return found

    # Gender: the wiki files Okama under transgender characters
    gender = None
    if keys & {"Okama", "Newkama"}:
        gender = "Okama"
    elif "Female Characters" in keys and "Male Characters" in keys:
        print(f"Both genders for {character['name']}")
    elif "Female Characters" in keys:
        gender = "Female"
    elif "Male Characters" in keys:
        gender = "Male"
    transgender = gender == "Okama" or "Transgender Characters" in keys
    character["gender"] = gender
    character["transgender"] = transgender if gender or transgender else None

    # Races: the first level below 'Characters by Type' is the race
    character["races"] = move_race_entries(entries_from_paths(paths("races"), start=1))

    # Fighting styles: the top category itself is the first level
    # A fighting style the wiki files in two branches belongs to both (Bazooka Users are
    # Gunmen and Explosive Users)
    character["fighting_styles"] = entries_from_paths(paths("fighting_styles"), start=0, all_branches=True)

    # Haki
    haki = set()
    for path in paths("haki"):
        last = path[-1]
        if last in HAKI_NAMES:
            haki.add(HAKI_NAMES[last])
        if last == "Marine Vice Admirals":
            haki |= VICE_ADMIRAL_HAKI
    # Whoever has Conqueror's Haki can be assumed to have the other two as well
    if "Supreme King" in haki:
        haki |= {"Armament", "Observation"}
    character["haki"] = sorted(haki) or None

    # Antagonist sagas: 'Wano Country Saga Antagonists' -> 'Wano Country'
    sagas = {
        path[1].removesuffix(" Saga Antagonists")
        for path in paths("antagonist_sagas")
        if len(path) >= 2
    }
    character["antagonist_sagas"] = sorted(sagas) or None

    # Awakening of the devil fruit
    if character["devil_fruit_class"] is None:
        character["devil_fruit_awakened"] = None
    else:
        character["devil_fruit_awakened"] = any(
            key.startswith("Awakened") and key.endswith("Devil Fruit Users") for key in keys
        )


# --- Stage 3: steps that need all characters at once ---


def add_cover_stories(characters, cover_stories):
    """List for every character the cover stories they are linked in directly."""
    known = {entry["name"] for entry in ARCS if entry["type"] == "cover"}

    page_stories = {}
    for story, links in cover_stories.items():
        if story not in known:
            print(f"Cover story missing in arcs.py: {story!r}")
        for link in links:
            stories = page_stories.setdefault(link["page"], [])
            if story not in stories:
                stories.append(story)

    for character in characters:
        stories = page_stories.get(character["page"])
        character["cover_stories"] = list(stories) if stories else None


def add_named_blades(characters, blades):
    """List for every character the famous blades they own or owned."""
    page_blades = {}
    for blade in blades:
        non_canon = "(Non-Canon)" in blade["name"]
        name = re.sub(r"\(Non-Canon\)|≠", "", blade["name"]).strip()
        if name in IGNORED_BLADE_NAMES:
            continue

        owners = blade["owners"]
        for index, owner in enumerate(owners):
            if not owner["page"]:
                continue
            # Everyone but the last listed owner had the blade before
            former = index < len(owners) - 1 or "(former)" in owner["text"].lower()
            page_blades.setdefault(owner["page"], []).append({
                "name": name,
                "grade": blade["grade"],
                "former": former,
                "non_canon": non_canon,
            })

    for character in characters:
        found = page_blades.get(character["page"])
        character["named_blades"] = list(found) if found else None


def place_parts(entry):
    """All places of an entry: 'Grand Line (Arabasta Kingdom, Alubarna)' -> the three names."""
    return [entry["name"]] + [part.strip() for part in (entry["sub"] or "").split(",") if part.strip()]


def tree_place(name, canon):
    """The name of a place in the tree (places.py), or None if it is dropped."""
    name = PLACE_RENAMES.get(name, name)
    if name is None or name in IGNORED_PLACES:
        return None
    if name in SPLIT_BY_CANON:
        name = SPLIT_BY_CANON[name][0 if canon else 1]
    return name


def build_place_paths(characters):
    """Rebuild every place entry from the tree in places.py.

    Only the most specific places of an entry are kept, each with its full path:
    'Mermaid Cove, Coral Hill' -> 'Grand Line (Ryugu Kingdom, Fish-Man Island, Coral Hill,
    Mermaid Cove)'. Two unrelated places in one entry become two entries. Places that are
    missing in the tree go to 'Other' and are printed, so they can be added.
    """
    unknown = Counter()
    for c in characters:
        for field in PLACE_FIELDS:
            entries = []
            for entry in c[field] or []:
                places = [tree_place(part, c["canon"]) for part in place_parts(entry)]
                places = list(dict.fromkeys(place for place in places if place))
                for place in places:
                    if not is_known(place):
                        unknown[place] += 1
                paths = [path_to(place) if is_known(place) else [OTHER, place] for place in places]

                # A place that lies above another place of the entry is already in its path
                for path in paths:
                    if any(other != path and other[:len(path)] == path for other in paths):
                        continue
                    add_entry(entries, {
                        **entry,
                        "name": path[0],
                        "sub": ", ".join(path[1:]) or None,
                        "notes": list(entry["notes"]),
                    })
            # 'Grand Line' alone says nothing more if another entry lies inside it
            full = [place_parts(entry) for entry in entries]
            entries = [
                entry for entry, parts in zip(entries, full)
                if not any(len(other) > len(parts) and other[:len(parts)] == parts for other in full)
            ]
            c[field] = entries or None

    if unknown:
        print(f"Places missing in places.py ({len(unknown)}), put under {OTHER}:")
        for place, count in unknown.most_common():
            print(f"  {count:4}  {place}")


def split_occupations(characters):
    """'Pirate Captain' -> 'Pirate' and 'Captain', so both spellings of the wiki match."""
    for c in characters:
        if not c["occupations"]:
            continue
        entries = []
        for entry in c["occupations"]:
            for name in OCCUPATION_SPLITS.get(entry["name"], [entry["name"]]):
                # Keep an entry only once; a current one wins over a former one
                twin = next((e for e in entries if e["name"] == name), None)
                if twin is None:
                    entries.append({**entry, "name": name, "notes": list(entry["notes"])})
                elif twin["former"] and not entry["former"]:
                    twin.update({**entry, "name": name, "notes": list(entry["notes"])})
        c["occupations"] = entries


def add_entry(entries, entry):
    """Add an entry, but each (name, sub) only once; a current one wins over a former one."""
    twin = next((e for e in entries if (e["name"], e["sub"]) == (entry["name"], entry["sub"])), None)
    if twin is None:
        entries.append(entry)
    elif twin["former"] and not entry["former"]:
        twin.update(entry)


def merged_affiliation(entry):
    """The entry under its common name, see AFFILIATION_MERGES, or None if it is ignored."""
    name = entry["name"]
    if name in IGNORED_AFFILIATIONS:
        return None
    entry = {**entry, "notes": list(entry["notes"])}

    for pattern, note in AFFILIATION_NOTE_PATTERNS:
        match = pattern.match(name)
        if match:
            name = match.group(1)
            entry["notes"].append(note)

    if name in AFFILIATION_MERGES:
        name, sub = AFFILIATION_MERGES[name]
        if sub:
            entry["sub"] = ", ".join(part for part in [sub, entry["sub"]] if part)

    # 'Marines (Marine 153rd Branch)' -> 'Marines (153rd Branch)'
    if entry["sub"] and name.endswith("s"):
        entry["sub"] = re.sub(rf"^{re.escape(name)}?\s+", "", entry["sub"])

    entry["name"] = name
    return entry


def merge_affiliations(characters):
    """Bring every affiliation to its common name and drop the meaningless ones."""
    for c in characters:
        entries = []
        for entry in c["affiliations"] or []:
            entry = merged_affiliation(entry)
            if entry is None:
                continue
            parts = [part.strip() for part in (entry["sub"] or "").split(",") if part.strip()]
            for part in [part for part in parts if part in OWN_GROUP_SUBS]:
                parts.remove(part)
                add_entry(entries, {**entry, "name": part, "sub": None, "notes": list(entry["notes"])})
            entry["sub"] = ", ".join(parts) or None
            add_entry(entries, entry)
        c["affiliations"] = entries or None


def drop_unique_entries(characters, field):
    """Remove entries only one character has: a group of one connects nobody,
    it only makes the shared entries count less."""
    counts = Counter()
    for c in characters:
        counts.update({entry["name"] for entry in c[field] or []})
    for c in characters:
        entries = [entry for entry in c[field] or [] if counts[entry["name"]] > 1]
        c[field] = entries or None
    print(f"{field}: dropped {sum(1 for count in counts.values() if count == 1)} unique entries")


def unify_case(characters, field):
    """'bandit' and 'Bandit' -> one spelling for all: capitalized if there is one, else the most common."""
    spellings = {}
    for c in characters:
        for entry in c[field] or []:
            spellings.setdefault(entry["name"].lower(), Counter())[entry["name"]] += 1
    for c in characters:
        for entry in c[field] or []:
            counts = spellings[entry["name"].lower()]
            entry["name"] = max(counts, key=lambda name: (name[:1].isupper(), counts[name]))


def base_occupation(name, known):
    """'12th Division Commander' -> 'Division Commander', 'King of Arabasta' -> 'King',
    'Marine Commodore' -> 'Commodore', "Iceburg's pet" -> 'Pet'."""
    if name in OCCUPATION_KEEP:
        return name
    name = ORDINAL_PATTERN.sub("", name)
    name = DIRECTION_PATTERN.sub("Army ", name)
    name = OCCUPATION_RENAMES.get(name, name)

    if name.startswith("Marine ") and name.removeprefix("Marine ") in MARINE_RANKS:
        return name.removeprefix("Marine ")

    # 'Chief of Staff of the Revolutionary Army': the longest known part before an ' of '
    words = re.split(r" of ", name, flags=re.IGNORECASE)  # also 'Princess Of Dressrosa'
    for end in range(len(words) - 1, 0, -1):
        head = " of ".join(words[:end])
        if head in OCCUPATION_HEADS or head in known:
            return head

    match = POSSESSIVE_PATTERN.match(name)
    if match and match.group(1).lower() in POSSESSIVE_ROLES:
        return match.group(1).title()
    return name


def merge_occupations(characters):
    """Bring every occupation to its base form, see base_occupation."""
    unify_case(characters, "occupations")
    known = {entry["name"] for c in characters for entry in c["occupations"] or []}
    for c in characters:
        entries = []
        for entry in c["occupations"] or []:
            if IGNORED_OCCUPATION_PATTERN.match(entry["name"]):
                continue
            add_entry(entries, {**entry, "name": base_occupation(entry["name"], known)})
        c["occupations"] = entries or None


def common_source(source):
    """The common name of a movie, game or special: 'WANTED' -> 'Wanted!',
    'One Piece Premier Show 2018' -> 'One Piece Premier Show'."""
    source = tidy_entry_text(source)
    source = NON_CANON_SOURCE_MERGES.get(source, source)
    for pattern, merged in NON_CANON_SOURCE_PATTERNS:
        if pattern.match(source):
            source = merged
    return source


def merge_non_canon_sources(characters):
    """'One Piece Premier Show 2018' -> 'One Piece Premier Show' and similar.
    A source only one character has is dropped; the legend then shows the type."""
    for c in characters:
        source = c["non_canon_source"]
        if source is None:
            continue
        c["non_canon_source"] = common_source(source)

    counts = Counter(c["non_canon_source"] for c in characters if c["non_canon_source"])
    for c in characters:
        if c["non_canon_source"] and counts[c["non_canon_source"]] == 1:
            c["non_canon_source"] = None


def add_group_parents(characters):
    """Every affiliation and occupation gets the groups above it (groups.py), e.g.
    Marines -> parents ['World Government']. The entry itself keeps its name and sub."""
    for field, tree in [("affiliations", AFFILIATION_PARENTS), ("occupations", OCCUPATION_PARENTS)]:
        for c in characters:
            for entry in c[field] or []:
                entry["parents"] = parents_of(entry["name"], tree)


DEVIL_FRUIT_STYLE = "Devil Fruit Users"


def add_devil_fruit_style(characters):
    """Fighting with a devil fruit is a fighting style of its own: 'Devil Fruit Users'
    with the class of the fruit below it (Paramecia, Zoan, Logia)."""
    for c in characters:
        classes = [c[f"devil_fruit_class{suffix}"] for suffix in ["", "_2"]]
        for fruit_class in dict.fromkeys(x for x in classes if x):
            entry = {"name": DEVIL_FRUIT_STYLE, "sub": fruit_class, "former": False, "notes": []}
            c["fighting_styles"] = (c["fighting_styles"] or []) + [entry]


# Strength of each kind of relationship; when two characters name each other
# differently (allies and enemies), the stronger kind counts
RELATIONSHIP_KIND_ORDER = ["family", "allies", "enemies", "other"]


def add_relationships(characters, raw):
    """Relationships in both directions: if Vivi names Cobra as family, Cobra also gets
    Vivi as family. Each person once, with the strongest kind."""
    known = {c["name"] for c in characters}
    both = defaultdict(dict)  # name -> person -> kind
    for name, entries in raw.items():
        for entry in entries:
            person, kind = entry["name"], entry["kind"]
            if name not in known or person not in known:
                continue
            for a, b in [(name, person), (person, name)]:
                old = both[a].get(b)
                if old is None or RELATIONSHIP_KIND_ORDER.index(kind) < RELATIONSHIP_KIND_ORDER.index(old):
                    both[a][b] = kind
    for c in characters:
        people = both.get(c["name"], {})
        c["relationships"] = [
            {"name": person, "kind": kind}
            for person, kind in sorted(people.items(), key=lambda item: RELATIONSHIP_KIND_ORDER.index(item[1]))
        ] or None


def singularize_occupations(characters):
    """Turn 'Pirates' into 'Pirate' if the singular occurs elsewhere."""
    all_occupations = {
        entry["name"] for c in characters for entry in c["occupations"] or []
    }

    for c in characters:
        for entry in c["occupations"] or []:
            name = entry["name"]
            # 'Princess' and similar words end with 'ss' but are not plurals
            if not name.endswith("s") or name.endswith("ss"):
                continue
            for singular in [name[:-1], name[:-2]]:
                if singular in all_occupations:
                    entry["name"] = singular
                    break


def add_display_names(characters):
    """A unique name for every character, using the wiki's own disambiguation."""
    name_counts = Counter(c["name"] for c in characters)

    for c in characters:
        name = c["name"]
        page = c["page"] or ""
        page_title = page.split("#")[0].replace("_", " ")

        if name_counts[name] == 1 or page_title == name:
            c["display_name"] = name
        elif page_title.startswith(name + " (") and page_title.endswith(")"):
            # 'Billy (Pirate)': the wiki already adds a distinction
            c["display_name"] = page_title
        else:
            # Shared pages like 'Medaka Mermaid Quintuplets'
            c["display_name"] = f"{name} ({page_title})"

    display_counts = Counter(c["display_name"] for c in characters)
    for display_name, count in display_counts.items():
        if count > 1:
            print(f"Display name still not unique: {display_name!r}")


def order_fields(character):
    """Return the character with its fields in FIELD_ORDER."""
    unexpected = set(character) - set(FIELD_ORDER)
    if unexpected:
        print(f"Fields missing in FIELD_ORDER: {sorted(unexpected)}")
    return {field: character.get(field) for field in FIELD_ORDER}


# --- Main ---


def clean():
    """Build the clean character file from the raw data."""
    characters = load_json(CHARACTERS_FILE, [])
    infoboxes = load_json(INFOBOXES_FILE, {})
    cover_stories = load_json(COVER_STORIES_FILE, {})
    categories = load_json(CATEGORIES_FILE, {})
    trees = load_json(CATEGORY_TREES_FILE, {})
    trees["fighting_styles"] = complete_tree_paths(trees.get("fighting_styles", {}))
    blades = load_json(BLADES_FILE, [])

    merged = [merge_character(c, infoboxes) for c in characters]
    merged = merge_duplicates(merged)

    # Which characters share a page, for fields that name single members
    page_members = {}
    for character in merged:
        page_members.setdefault(character["page"], []).append(character["name"])

    all_names = [character["name"] for character in merged]

    for character in merged:
        clean_numbers(character)
        fix_debut(character)
        fill_filler_episode(character)
        clean_debut_arc(character)
        clean_status(character)
        clean_blood_type(character)
        clean_birthday(character, page_members)
        clean_names(character, page_members)
        clean_devil_fruit(character)
        clean_devil_fruit(character, suffix="_2")
        clean_devil_fruit_names(character)
        clean_devil_fruit_names(character, suffix="_2")
        for field in LIST_FIELDS:
            clean_list_field(character, field)
        for field in PLACE_FIELDS:
            clean_place_field(character, field)
        for field in CAST_FIELDS:
            clean_cast_field(character, field, page_members, all_names)
        for field in DISPLAY_LIST_FIELDS:
            clean_display_list(character, field)
        clean_age(character, page_members)
        clean_height(character)
        clean_bounty(character)
        clean_doriki(character)
        add_category_fields(character, categories, trees)

    add_cover_stories(merged, cover_stories)
    add_named_blades(merged, blades)
    build_place_paths(merged)
    add_devil_fruit_style(merged)
    merge_occupations(merged)
    singularize_occupations(merged)
    split_occupations(merged)
    merge_affiliations(merged)
    unify_case(merged, "affiliations")
    merge_non_canon_sources(merged)
    for field in ["affiliations", "occupations"]:
        drop_unique_entries(merged, field)
    add_group_parents(merged)
    add_relationships(merged, load_json(RELATIONSHIPS_FILE, {}))
    history = load_json(HISTORY_FILE, {})
    for c in merged:
        c["arcs"] = history.get(c["name"]) or None  # the arcs a character takes part in
    add_display_names(merged)
    merged = [order_fields(c) for c in merged]

    save_json(CLEAN_FILE, merged)
    print(f"Saved {len(merged)} characters")


if __name__ == "__main__":
    clean()