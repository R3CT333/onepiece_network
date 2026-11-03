import math
import os
import re
import sys
from multiprocessing import Pool
from collections import Counter
from datetime import date

import numpy as np

from cleaner import CLEAN_FILE, DEVIL_FRUIT_STYLE
from places import SEA_LEVELS
from scraper import load_json

# --- Settings: shape of the curve for numbers ---

CURVE_SHARPNESS = 1.75  # 2 = flat bell, 1 = sharp peak
CURVE_SCALE = 0.75

# --- Settings: widths of the numeric comparisons ---

CHAPTER_WIDTH = 40  # chapters
EPISODE_WIDTH = 40  # episodes
DEBUT_SHARPNESS = 1.0  # chapter and episode: small distances already count
YEAR_WIDTH = 3  # years
AGE_OFFSET = 10  # added to both ages before comparing their ratio
AGE_WIDTH = 0.45  # on the ratio scale, gives 19 vs 29 about 0.70
HEIGHT_FACTOR = 1.5
BOUNTY_FACTOR = 3
DORIKI_FACTOR = 1.2
DORIKI_SHARPNESS = 1.0  # like chapters: a longer tail keeps distant values faintly connected
BIRTHDAY_WIDTH = 30  # days

# --- Settings: precomputed graph ---

GRAPH_FILE = "data/similarity_graph.npz"
TOP_K = 250  # strongest bands kept per character and mode
WORKERS = None  # processor cores used for building the graph; None: all of them
MIN_SIMILARITY = 0.01  # weaker bands are practically slack and dropped

# Single modes that are not shown, only used in the overall similarity
SKIPPED_SINGLE_MODES = {"doriki", "relationships"}  # relationships: too sparse for islands of their own

# Single modes that are plain, independent categories: no bands, every character is pulled
# to the centre of its group instead. Gender and blood type keep their bands, because
# their sub types are partly similar to each other. Mode -> function giving the group of a character (None: no data)
GROUP_MODES = {
    "canon": lambda c: "canon" if c["canon"] else "non-canon",
    "status": lambda c: c["status"],
    "debut_part": lambda c: c["debut_part"],
    "debut_saga": lambda c: c["debut_saga"],
    "debut_arc": lambda c: c["debut_arc"],
    "live_action": lambda c: "live action" if c["live_action_actors"] else None,
}

# Number modes: every character keeps bands to at least a few nearest neighbours,
# so that the chain from small to large does not break at its sparse ends
# Chapter 0 and episode 0 came out together with the movie Strong World in December 2009
ZERO_RELEASE_POSITION = {"chapter": 568, "episode": 430}

NUMBER_MODES = ["chapter", "episode", "year", "age", "height", "bounty", "doriki", "birthday"]
MIN_PARTNERS = 3
FORCED_SIMILARITY = 0.5  # strength of such a forced band

# Single modes with very uneven numbers: compared by their position in the sorted order
# (0 = smallest, 1 = largest) instead of their value, so the chain is equally strong everywhere
RANK_MODES = ["age", "height", "bounty"]
RANK_WIDTH = 0.05  # share of the order: characters this far apart are still clearly similar

# Fields that show whether a character has data for a mode (any of them filled is enough)
FEATURE_DATA_FIELDS = {
    "status": ["status"],
    "debut_part": ["debut_part"],
    "debut_saga": ["debut_saga"],
    "debut_arc": ["debut_arc"],
    "chapter": ["chapter"],
    "episode": ["episode"],
    "year": ["year"],
    "gender": ["gender"],
    "races": ["races"],
    "age": ["age"],
    "height": ["height"],
    "blood_type": ["blood_type"],
    "birthday": ["birthday_month"],
    "bounty": ["bounty"],
    "doriki": ["doriki"],
    "haki": ["haki"],
    "fighting_styles": ["fighting_styles"],
    "named_blades": ["named_blades"],
    "devil_fruit": ["devil_fruit_class"],
    "origin": ["origin"],
    "residences": ["residences"],
    "affiliations": ["affiliations"],
    "occupations": ["occupations"],
    "cover_stories": ["cover_stories"],
    "antagonist_sagas": ["antagonist_sagas"],
    "non_canon_origin": ["non_canon_type"],
    "voice_actors": ["japanese_voice_actors"],
    "relationships": ["relationships"],
    "appearances": ["arcs"],
    "live_action": ["live_action_actors"],
}

# --- Settings: categories and special values ---

UNKNOWN_BOUNTY_SIMILARITY = 0.5
UNKNOWN_FRUIT_SIMILARITY = 0.5

BLOOD_SAME_BASE = 0.7
BLOOD_SAME_EXTRA = 0.3

GENDER_SAME_BUT_TRANSGENDER_DIFFERS = 0.8
GENDER_BOTH_TRANSGENDER = 0.5

FRUIT_SAME_ALL = 1.0
FRUIT_SAME_SUBTYPE = 0.8
FRUIT_SAME_CLASS = 0.5
FRUIT_BOTH_ARTIFICIAL = 0.2
FRUIT_SAME_BASE_BONUS = 0.2
FRUIT_BOTH_AWAKENED_BONUS = 0.2

NON_CANON_SAME_SOURCE = 1.0
NON_CANON_SAME_TYPE = 0.2

BLADE_SAME_GRADE = 0.5
BLADE_NON_CANON_FACTOR = 0.5
UNGRADED = {"Unknown Grade", "No Grade"}
BLADE_OWNER_SIMILARITY = 0.1  # single mode: two blade owners without a shared grade

# --- Settings: lists (cover stories, places, groups, jobs, actors) ---

COVER_MATCH_SHARE = 0.5  # one shared small story fills half of the rest
COVER_FULL_SIZE = 10  # stories up to this many characters count fully
GROUP_FULL_SIZE = 5  # places, races, fighting styles, occupations, haki, antagonists
AFFILIATION_FULL_SIZE = 12  # crews up to this size count fully
GROUP_SIZE_EXPONENT = 0.5  # 'sanft'
ACTOR_FULL_SIZE = 2
ACTOR_SIZE_EXPONENT = 0.25  # 'sehr sanft'
FLAGGED_FACTOR = 0.5  # former, notes or role variants
WORD_MATCH_FACTOR = 0.5  # occupations that only share a word
NON_CANON_GROUP_FACTOR = 0.2  # canon and non-canon character sharing a group
PARTIAL_MATCH_SIMILARITY = 0.5  # single modes: entries that only share a broader level
# Single modes: entries that only share their top group (a sea, Paradise / New World,
# World Government ...) get no band; the top group holds them together instead
TOP_GROUP_MODES = ["origin", "residences", "affiliations", "occupations"]

STOPWORDS = {"of", "the", "and", "a", "an", "to", "in", "on", "for", "at"}

# Fields compared like places: the most specific shared entry counts, by its size
TOKEN_FIELDS = ["origin", "residences", "races", "fighting_styles"]

# --- Settings: overall similarity ---

# How much a full match of each feature can fill of what is still missing
OVERALL_WEIGHTS = {
    "canon": 0.03,
    "status": 0.05,
    "debut_part": 0.03,
    "debut_saga": 0.04,
    "debut_arc": 0.06,
    "chapter": 0.07,
    "episode": 0.07,
    "year": 0.01,
    "gender": 0.05,
    "races": 0.30,
    "age": 0.10,
    "height": 0.08,
    "blood_type": 0.05,
    "birthday": 0.03,
    "bounty": 0.15,
    "doriki": 0.15,
    "haki": 0.15,
    "fighting_styles": 0.25,
    "devil_fruit": 0.15,
    "origin": 0.25,
    "residences": 0.30,
    "affiliations": 0.50,
    "occupations": 0.30,
    "cover_stories": 0.05,
    "antagonist_sagas": 0.20,
    "non_canon_origin": 0.40,
    "voice_actors": 0.10,
    "live_action": 0.05,
    "named_blades": 0.2,
    "relationships": 0.25,
    "appearances": 0.25,
}

# Strength of a relationship by its kind
RELATIONSHIP_WEIGHTS = {"family": 1.0, "allies": 0.6, "enemies": 0.3, "other": 0.15}

# Categories whose shared value counts less the more common it is (overall only)
RARITY_FIELDS = ["canon", "status", "debut_part", "debut_saga", "debut_arc", "blood_type", "gender"]
RARITY_FULL_SIZE = 20
RARITY_EXPONENT = 0.25


# --- Helpers ---


def curve(distance, width, sharpness=CURVE_SHARPNESS):
    """Similarity from a distance: 1 at 0, falling softly towards 0."""
    x = distance / width
    return math.exp(-CURVE_SCALE * x ** sharpness)


def size_weight(count, full_size, exponent):
    """1 for small groups, smaller for bigger groups."""
    if count <= full_size:
        return 1.0
    return (full_size / count) ** exponent


def combine(strengths):
    """Several matches: each one fills its share of what is still missing."""
    remaining = 1.0
    for strength in strengths:
        remaining *= 1 - strength
    return 1 - remaining


def best_matches(pairs):
    """From (strength, i, j) pairs pick the strongest, using every entry only once."""
    used_a = set()
    used_b = set()
    chosen = []
    for strength, i, j in sorted(pairs, reverse=True):
        if strength <= 0:
            break
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        chosen.append(strength)
    return chosen


def is_flagged(entry):
    """Former entries and entries with notes count only half."""
    return entry["former"] or bool(entry["notes"])


def is_role_variant(entry):
    """'young' or 'OVA' is a role variant; '2005 - 2024' is only a time span."""
    return entry["sub"] is not None and not re.search(r"\d", entry["sub"])


def place_tokens(entry):
    """All places named in an entry: 'Wano Country' with 'Amigasa Village, Kuri'."""
    tokens = {entry["name"]}
    for part in (entry["sub"] or "").split(","):
        if part.strip():
            tokens.add(part.strip())
    return tokens


def debut_position(character, field):
    """Chapter or episode as a position in time. Chapter 0 and episode 0 (the Strong World
    specials) came out late in 2009, so they count as the chapter / episode of that time."""
    value = character[field]
    if field in ZERO_RELEASE_POSITION and value == 0:
        return ZERO_RELEASE_POSITION[field]
    return value


def group_keys(entries):
    """Every group, sub-group and parent group of a character, each counted once."""
    keys = set()
    for entry in entries:
        keys.add((entry["name"], None))
        if entry["sub"]:
            keys.add((entry["name"], entry["sub"]))
        keys.update((parent, None) for parent in entry.get("parents", []))
    return keys


def group_chain(entry):
    """A group with all groups above it: SWORD -> ['World Government', 'Marines', 'SWORD']."""
    return entry.get("parents", []) + [entry["name"]]


def shared_parent(ea, eb):
    """The most specific group above both entries, not counting the top group (which only
    pulls as a whole, like a sea), or None. Marines and CP9 share only the World Government."""
    chain_a, chain_b = group_chain(ea), group_chain(eb)
    shared = [group for group in chain_a[1:] if group in chain_b[1:]]
    return shared[-1] if shared else None


def words(text):
    """The meaningful words of an occupation, in lower case."""
    return {
        word for word in re.findall(r"[a-z]+", text.lower())
        if word not in STOPWORDS and len(word) > 1
    }


def day_of_year(month, day):
    """1 to 366, or None for an impossible date."""
    try:
        return date(2000, month, day).timetuple().tm_yday
    except ValueError:
        return None


def devil_fruits(character):
    """The character's fruits as small dicts, the second one if there is one."""
    fruits = []
    for suffix in ["", "_2"]:
        fruit_class = character["devil_fruit_class" + suffix]
        if fruit_class is None:
            continue
        name = character["devil_fruit_name" + suffix]
        fruits.append({
            "class": fruit_class,
            "subtype": character["devil_fruit_subtype" + suffix],
            "artificial": character["devil_fruit_artificial" + suffix],
            "base": name.split(",")[0].strip() if name else None,
        })
    return fruits


# --- The comparisons ---


class Similarity:
    """Compares two characters feature by feature.

    Counts over all characters (how many share a place, a group, a voice actor ...)
    are computed once here, so every comparison afterwards is fast.
    With size_weighting off (single modes), big groups count as much as small ones,
    and lists are compared by the share of matching entries.
    """

    def __init__(self, characters, size_weighting=True):
        self.size_weighting = size_weighting
        self.cover_counts = Counter()
        self.token_counts = {field: Counter() for field in TOKEN_FIELDS}
        # Group sizes: all members, current members, current canon members
        self.group_counts = {"all": Counter(), "current": Counter(), "canon": Counter()}
        self.occupation_counts = Counter()
        self.word_counts = Counter()
        self.actor_counts = Counter()
        self.haki_counts = Counter()
        self.antagonist_counts = Counter()
        self.arc_counts = Counter()
        self.blade_grade_counts = Counter()
        self.category_counts = {field: Counter() for field in RARITY_FIELDS}
        self.transgender_count = 0

        for c in characters:
            self.cover_counts.update(set(c["cover_stories"] or []))

            for field, counts in self.token_counts.items():
                tokens = set()
                for entry in c[field] or []:
                    tokens |= place_tokens(entry)
                counts.update(tokens)

            affiliations = c["affiliations"] or []
            current = [e for e in affiliations if not is_flagged(e)]
            self.group_counts["all"].update(group_keys(affiliations))
            self.group_counts["current"].update(group_keys(current))
            if c["canon"]:
                self.group_counts["canon"].update(group_keys(current))

            occupations = c["occupations"] or []
            self.occupation_counts.update({g for e in occupations for g in group_chain(e)})
            occupation_words = set()
            for entry in occupations:
                occupation_words |= words(entry["name"])
            self.word_counts.update(occupation_words)

            self.actor_counts.update({e["name"] for e in c["japanese_voice_actors"] or []})
            self.haki_counts.update(c["haki"] or [])
            self.antagonist_counts.update(c["antagonist_sagas"] or [])
            self.arc_counts.update(c["arcs"] or [])
            self.blade_grade_counts.update({b["grade"] for b in c["named_blades"] or []})

            for field, counts in self.category_counts.items():
                if c[field] is not None:
                    counts[c[field]] += 1
            if c["transgender"]:
                self.transgender_count += 1

        # Every feature: name -> function comparing two characters
        self.features = {
            "canon": self.canon,
            "status": lambda a, b: self.category(a, b, "status"),
            "debut_part": lambda a, b: self.category(a, b, "debut_part"),
            "debut_saga": lambda a, b: self.category(a, b, "debut_saga"),
            "debut_arc": lambda a, b: self.category(a, b, "debut_arc"),
            "chapter": lambda a, b: self.distance(a, b, "chapter", CHAPTER_WIDTH, DEBUT_SHARPNESS),
            "episode": lambda a, b: self.distance(a, b, "episode", EPISODE_WIDTH, DEBUT_SHARPNESS),
            "year": lambda a, b: self.distance(a, b, "year", YEAR_WIDTH),
            "gender": self.gender,
            "races": lambda a, b: self.tokens(a, b, "races"),
            "age": self.age,
            "height": lambda a, b: self.ratio(a, b, "height", HEIGHT_FACTOR),
            "blood_type": self.blood_type,
            "birthday": self.birthday,
            "bounty": self.bounty,
            "doriki": lambda a, b: self.ratio(a, b, "doriki", DORIKI_FACTOR, DORIKI_SHARPNESS),
            "haki": self.haki,
            "fighting_styles": lambda a, b: self.tokens(a, b, "fighting_styles"),
            "named_blades": self.named_blades,
            "devil_fruit": self.devil_fruit,
            "origin": lambda a, b: self.tokens(a, b, "origin"),
            "residences": lambda a, b: self.tokens(a, b, "residences"),
            "affiliations": self.affiliations,
            "occupations": self.occupations,
            "cover_stories": self.cover_stories,
            "antagonist_sagas": self.antagonist_sagas,
            "non_canon_origin": self.non_canon_origin,
            "voice_actors": self.voice_actors,
            "live_action": self.live_action,
            "relationships": self.relationships,
            "appearances": lambda a, b: self.shared_values(a, b, "arcs", self.arc_counts),
        }

    def compare(self, a, b):
        """All feature similarities of two characters. None means: not comparable."""
        return {name: function(a, b) for name, function in self.features.items()}

    def overall(self, a, b, values=None):
        """Overall similarity: every match fills its weighted share of what is missing."""
        if values is None:
            values = self.compare(a, b)
        strengths = []
        for feature, value in values.items():
            if value is None:
                continue
            strength = OVERALL_WEIGHTS[feature] * value
            if feature in RARITY_FIELDS:
                strength *= self.rarity(feature, a, b)
            strengths.append(strength)
        return combine(strengths)

    def rarity(self, field, a, b):
        """Shared common values count less: 'both alive' says little, 'both Okama' a lot."""
        if field == "gender":
            if a["gender"] == b["gender"]:
                count = self.category_counts["gender"][a["gender"]]
            elif a["transgender"] and b["transgender"]:
                count = self.transgender_count
            else:
                return 1.0
        elif a[field] is not None and a[field] == b[field]:
            count = self.category_counts[field][a[field]]
        else:
            return 1.0
        return size_weight(count, RARITY_FULL_SIZE, RARITY_EXPONENT)

    def weight(self, count, full_size, exponent):
        """Size weight of a group, or always 1 when size weighting is switched off."""
        if not self.size_weighting:
            return 1.0
        return size_weight(count, full_size, exponent)

    def parent_strength(self, count, full_size):
        """Two different groups below a common one: in single modes a partial match,
        in the overall mode weighted by the size of the common group."""
        if self.size_weighting:
            return size_weight(count, full_size, GROUP_SIZE_EXPONENT)
        return PARTIAL_MATCH_SIMILARITY

    def aggregate(self, strengths, size_a, size_b):
        """Several matches. Overall: each fills its share of the rest, so a few strong
        matches are enough. Single modes: the share of entries that match, so that two
        Longarms (Longarm + Human) are closer than a Longarm and a plain Human."""
        if self.size_weighting:
            return combine(strengths)
        return sum(strengths) / max(size_a, size_b)

    # --- Categories ---

    def canon(self, a, b):
        return 1.0 if a["canon"] == b["canon"] else 0.0

    def category(self, a, b, field):
        if a[field] is None or b[field] is None:
            return None
        return 1.0 if a[field] == b[field] else 0.0

    def gender(self, a, b):
        if a["gender"] is None or b["gender"] is None:
            return None
        if a["gender"] == b["gender"]:
            if a["transgender"] == b["transgender"]:
                return 1.0
            return GENDER_SAME_BUT_TRANSGENDER_DIFFERS
        if a["transgender"] and b["transgender"]:
            return GENDER_BOTH_TRANSGENDER
        return 0.0

    # --- Numbers ---

    def distance(self, a, b, field, width, sharpness=CURVE_SHARPNESS):
        if a[field] is None or b[field] is None:
            return None
        return curve(abs(debut_position(a, field) - debut_position(b, field)), width, sharpness)

    def ratio(self, a, b, field, factor, sharpness=CURVE_SHARPNESS):
        va, vb = a[field], b[field]
        if not isinstance(va, (int, float)) or not isinstance(vb, (int, float)):
            return None
        if va <= 0 or vb <= 0:
            return None
        return curve(abs(math.log(va / vb)), math.log(factor), sharpness)

    def age(self, a, b):
        if a["age"] is None or b["age"] is None:
            return None
        distance = abs(math.log((a["age"] + AGE_OFFSET) / (b["age"] + AGE_OFFSET)))
        return curve(distance, AGE_WIDTH)

    def bounty(self, a, b):
        va, vb = a["bounty"], b["bounty"]
        if va is None or vb is None:
            return None
        if va == "Unknown" and vb == "Unknown":
            return UNKNOWN_BOUNTY_SIMILARITY
        if va == "Unknown" or vb == "Unknown":
            return None
        return self.ratio(a, b, "bounty", BOUNTY_FACTOR)

    def birthday(self, a, b):
        if a["birthday_month"] is None or b["birthday_month"] is None:
            return None
        day_a = day_of_year(a["birthday_month"], a["birthday_day"])
        day_b = day_of_year(b["birthday_month"], b["birthday_day"])
        if day_a is None or day_b is None:
            return None
        difference = abs(day_a - day_b)
        difference = min(difference, 366 - difference)  # the year is a circle
        return curve(difference, BIRTHDAY_WIDTH)

    # --- Blood type and devil fruit ---

    def blood_type(self, a, b):
        if a["blood_type"] is None or b["blood_type"] is None:
            return None
        same_extra = a["blood_type_extra"] == b["blood_type_extra"]
        if a["blood_type"] == b["blood_type"]:
            return 1.0 if same_extra else BLOOD_SAME_BASE
        if same_extra and a["blood_type_extra"] is not None:
            return BLOOD_SAME_EXTRA
        return 0.0

    def compare_fruits(self, fa, fb):
        if fa["class"] == "Unknown" or fb["class"] == "Unknown":
            if fa["class"] == fb["class"]:
                return UNKNOWN_FRUIT_SIMILARITY
            return None

        if fa["class"] == fb["class"]:
            if fa["subtype"] == fb["subtype"]:
                if fa["artificial"] == fb["artificial"]:
                    value = FRUIT_SAME_ALL
                else:
                    value = FRUIT_SAME_SUBTYPE
            else:
                value = FRUIT_SAME_CLASS
        elif fa["artificial"] and fb["artificial"]:
            value = FRUIT_BOTH_ARTIFICIAL
        else:
            value = 0.0

        if fa["base"] and fa["base"] == fb["base"]:
            value = min(1.0, value + FRUIT_SAME_BASE_BONUS)
        return value

    def devil_fruit(self, a, b):
        fruits_a, fruits_b = devil_fruits(a), devil_fruits(b)
        values = [
            self.compare_fruits(fa, fb)
            for fa in fruits_a
            for fb in fruits_b
        ]
        values = [v for v in values if v is not None]
        if not values:
            return None
        value = max(values)
        if a["devil_fruit_awakened"] and b["devil_fruit_awakened"]:
            value = min(1.0, value + FRUIT_BOTH_AWAKENED_BONUS)
        return value

    # --- Non-canon origin ---

    def non_canon_origin(self, a, b):
        if a["non_canon_type"] is None or b["non_canon_type"] is None:
            return None
        source_a, source_b = a["non_canon_source"], b["non_canon_source"]
        if source_a is not None and source_a == source_b:
            return NON_CANON_SAME_SOURCE
        if a["non_canon_type"] == b["non_canon_type"]:
            return NON_CANON_SAME_TYPE
        return 0.0

    # --- Lists ---

    def shared_values(self, a, b, field, counts):
        """Plain lists like haki or sagas: every shared value counts by its size."""
        if not a[field] or not b[field]:
            return None
        values_a, values_b = set(a[field]), set(b[field])
        strengths = [
            self.weight(counts[value], GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT)
            for value in values_a & values_b
        ]
        return self.aggregate(strengths, len(values_a), len(values_b))

    def haki(self, a, b):
        if self.size_weighting:
            return self.shared_values(a, b, "haki", self.haki_counts)
        if not a["haki"] or not b["haki"]:
            return None
        # Single mode: rare kinds weigh more, so Conqueror's Haki and the Voice of All
        # Things separate clearly from the common Armament and Observation Haki
        haki_a, haki_b = set(a["haki"]), set(b["haki"])

        def weight(kind):
            return 1 / math.sqrt(self.haki_counts[kind])

        shared = sum(weight(kind) for kind in haki_a & haki_b)
        total = sum(weight(kind) for kind in haki_a | haki_b)
        return shared / total

    def antagonist_sagas(self, a, b):
        return self.shared_values(a, b, "antagonist_sagas", self.antagonist_counts)

    def named_blades(self, a, b):
        if not a["named_blades"] or not b["named_blades"]:
            return None
        if not self.size_weighting:
            return self.blade_grades(a, b)
        pairs = []
        for i, ba in enumerate(a["named_blades"]):
            for j, bb in enumerate(b["named_blades"]):
                if ba["name"] == bb["name"]:
                    # The same blade passed on, like Wado Ichimonji from Kuina to Zoro
                    strength = 1.0
                elif ba["grade"] == bb["grade"] and ba["grade"] not in UNGRADED:
                    count = self.blade_grade_counts[ba["grade"]]
                    strength = BLADE_SAME_GRADE * self.weight(count, GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT)
                else:
                    continue
                if ba["non_canon"] or bb["non_canon"]:
                    strength *= BLADE_NON_CANON_FACTOR
                pairs.append((strength, i, j))
        return self.aggregate(best_matches(pairs), len(a["named_blades"]), len(b["named_blades"]))

    def blade_grades(self, a, b):
        """Single mode: the same blade (Wado Ichimonji of Kuina and Zoro) counts fully,
        otherwise the share of grades both have; owners without a shared grade stay loosely
        together."""
        names_a = {blade["name"] for blade in a["named_blades"]}
        names_b = {blade["name"] for blade in b["named_blades"]}
        if names_a & names_b:
            return 1.0
        grades_a = {blade["grade"] for blade in a["named_blades"]}
        grades_b = {blade["grade"] for blade in b["named_blades"]}
        shared = len(grades_a & grades_b) / len(grades_a | grades_b)
        return max(shared, BLADE_OWNER_SIMILARITY)

    def relationships(self, a, b):
        """A direct relationship between the two, by its kind: family counts most."""
        if not a["relationships"] or not b["relationships"]:
            return None
        for entry in a["relationships"]:
            if entry["name"] == b["name"]:
                return RELATIONSHIP_WEIGHTS[entry["kind"]]
        return 0.0

    def cover_stories(self, a, b):
        if not a["cover_stories"] or not b["cover_stories"]:
            return None
        stories_a, stories_b = set(a["cover_stories"]), set(b["cover_stories"])
        strengths = []
        for story in stories_a & stories_b:
            if self.size_weighting:
                count = self.cover_counts[story]
                strengths.append(COVER_MATCH_SHARE * size_weight(count, COVER_FULL_SIZE, 0.5))
            else:
                strengths.append(1.0)
        return self.aggregate(strengths, len(stories_a), len(stories_b))

    def tokens(self, a, b, field):
        """Entries with levels (places, races, fighting styles): most specific match counts."""
        if not a[field] or not b[field]:
            return None
        if field == "fighting_styles" and self.size_weighting:
            # Overall mode: devil fruits are compared as a feature of their own already
            a = {field: [e for e in a[field] if e["name"] != DEVIL_FRUIT_STYLE]}
            b = {field: [e for e in b[field] if e["name"] != DEVIL_FRUIT_STYLE]}
            if not a[field] or not b[field]:
                return None
        counts = self.token_counts[field]
        pairs = []
        for i, ea in enumerate(a[field]):
            for j, eb in enumerate(b[field]):
                tokens_a, tokens_b = place_tokens(ea), place_tokens(eb)
                shared = tokens_a & tokens_b
                if not shared:
                    continue
                if self.size_weighting:
                    # The most specific shared value is the one with the fewest characters
                    count = min(counts[token] for token in shared)
                    strength = size_weight(count, GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT)
                elif tokens_a == tokens_b:
                    strength = 1.0  # exactly the same, like Clones and Clones
                elif shared <= SEA_LEVELS:
                    continue  # only the same sea, like Wano and Dressrosa: the sea group pulls
                else:
                    strength = PARTIAL_MATCH_SIMILARITY  # only a broader level, like Clones and Cyborgs
                if is_flagged(ea) or is_flagged(eb):
                    strength *= FLAGGED_FACTOR
                pairs.append((strength, i, j))
        return self.aggregate(best_matches(pairs), len(a[field]), len(b[field]))

    def group_size(self, name, sub=None):
        """Size of a group: its current canon members, else current, else all members."""
        key = (name, sub)
        for kind in ["canon", "current", "all"]:
            if self.group_counts[kind][key] > 0:
                return self.group_counts[kind][key]
        return 1

    def affiliations(self, a, b):
        if not a["affiliations"] or not b["affiliations"]:
            return None
        pairs = []
        for i, ea in enumerate(a["affiliations"]):
            for j, eb in enumerate(b["affiliations"]):
                if ea["name"] == eb["name"]:
                    if ea["sub"] and ea["sub"] == eb["sub"]:
                        count = self.group_size(ea["name"], ea["sub"])
                    else:
                        count = self.group_size(ea["name"])
                    strength = self.weight(count, AFFILIATION_FULL_SIZE, GROUP_SIZE_EXPONENT)
                else:
                    # Different groups below a common one, like Kouzuki and Kurozumi in Wano
                    parent = shared_parent(ea, eb)
                    if parent is None:
                        continue
                    strength = self.parent_strength(self.group_size(parent), AFFILIATION_FULL_SIZE)
                if is_flagged(ea) or is_flagged(eb):
                    strength *= FLAGGED_FACTOR
                # A movie or game character's membership only exists outside the story.
                # Only in the overall mode: in the single mode all Marines are just Marines
                if self.size_weighting and a["canon"] != b["canon"]:
                    strength *= NON_CANON_GROUP_FACTOR
                pairs.append((strength, i, j))
        return self.aggregate(best_matches(pairs), len(a["affiliations"]), len(b["affiliations"]))

    def occupations(self, a, b):
        if not a["occupations"] or not b["occupations"]:
            return None
        pairs = []
        for i, ea in enumerate(a["occupations"]):
            for j, eb in enumerate(b["occupations"]):
                parent = shared_parent(ea, eb)
                if ea["name"] == eb["name"]:
                    count = self.occupation_counts[ea["name"]]
                    strength = self.weight(count, GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT)
                elif parent is not None:
                    # Different jobs below a common one, like Chef and Head Chef
                    strength = self.parent_strength(self.occupation_counts[parent], GROUP_FULL_SIZE)
                elif group_chain(ea)[0] == group_chain(eb)[0]:
                    continue  # only the same top group, like Cook and Waiter: it pulls as a whole
                else:
                    shared = words(ea["name"]) & words(eb["name"])
                    if not shared:
                        continue
                    count = min(self.word_counts[word] for word in shared)
                    strength = WORD_MATCH_FACTOR * self.weight(
                        count, GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT
                    )
                if is_flagged(ea) or is_flagged(eb):
                    strength *= FLAGGED_FACTOR
                pairs.append((strength, i, j))
        return self.aggregate(best_matches(pairs), len(a["occupations"]), len(b["occupations"]))

    def voice_actors(self, a, b):
        actors_a, actors_b = a["japanese_voice_actors"], b["japanese_voice_actors"]
        if not actors_a or not actors_b:
            return None
        pairs = []
        for i, ea in enumerate(actors_a):
            for j, eb in enumerate(actors_b):
                if ea["name"] != eb["name"]:
                    continue
                count = self.actor_counts[ea["name"]]
                strength = self.weight(count, ACTOR_FULL_SIZE, ACTOR_SIZE_EXPONENT)
                # Role variants like 'young' or 'OVA' count half, time spans fully
                if is_role_variant(ea) or is_role_variant(eb) or is_flagged(ea) or is_flagged(eb):
                    strength *= FLAGGED_FACTOR
                pairs.append((strength, i, j))
        return self.aggregate(best_matches(pairs), len(actors_a), len(actors_b))

    def live_action(self, a, b):
        if not a["live_action_actors"] or not b["live_action_actors"]:
            return None
        return 1.0


# --- Precomputing the graph for the simulation ---


def has_data(character, feature):
    """True if the character has any value for this feature."""
    fields = FEATURE_DATA_FIELDS.get(feature)
    if fields is None:
        return True  # features like canon always have a value
    return any(character[field] not in (None, [], "") for field in fields)


def number_value(character, mode):
    """The plain number of a character in a rank mode, or NaN ('Unknown' bounty included)."""
    value = character[mode]
    return float(value) if isinstance(value, (int, float)) else np.nan


def rank_positions(values, rng):
    """Position of every value in the sorted order, from 0 (smallest) to 1 (largest).

    Equal values get consecutive positions in random order, so that a common value
    like age 25 does not become a closed group but stays part of the chain.
    Missing values (NaN) stay NaN.
    """
    positions = np.full(len(values), np.nan)
    valid = np.where(~np.isnan(values))[0]
    if len(valid) < 2:
        return positions

    # Sort by value; among equal values by a random number
    order = np.lexsort((rng.random(len(valid)), values[valid]))
    positions[valid[order]] = np.arange(len(valid)) / (len(valid) - 1)
    return positions


def strongest(row, top_k, minimum, rng, min_partners=0):
    """The top_k strongest bands of a row that reach the minimum, as (indices, values).

    Among equal values the choice is random, otherwise every character would pick
    the same partners (the last ones in the list). With min_partners, that many of
    the closest partners are always kept, even if they are below the minimum; their
    bands get FORCED_SIMILARITY.
    """
    valid = np.where(~np.isnan(row))[0]
    if len(valid) == 0:
        return valid, row[valid]

    jitter = rng.random(len(valid)) * 1e-6  # tiny, only breaks ties
    order = valid[np.argsort(row[valid] + jitter)[::-1]][:top_k]

    count = max(int((row[order] >= minimum).sum()), min(min_partners, len(order)))
    chosen = order[:count]
    values = row[chosen].copy()
    values[values < minimum] = FORCED_SIMILARITY
    return chosen, values


def merge_directions(rows, cols, values, n):
    """Turn bands i->j and j->i into one band per pair."""
    first = np.minimum(rows, cols)
    second = np.maximum(rows, cols)
    keys = first.astype(np.int64) * n + second
    _, unique_index = np.unique(keys, return_index=True)
    return first[unique_index], second[unique_index], values[unique_index]


def group_numbers(labels):
    """Turn group labels into numbers 0, 1, 2 ...; None (no data) gets its own number too."""
    numbers = {}
    return np.array([numbers.setdefault(label, len(numbers)) for label in labels], dtype=np.int32)


def top_group(entry):
    """The highest group of an entry: the sea of a place, the top of a group tree."""
    return group_chain(entry)[0]


def top_memberships(characters, field):
    """Which characters belong to which top group (sea, World Government ...), for a pull.

    A character can belong to several (born in the East Blue, living in the Grand Line);
    then each membership gets an equal share. Returns three arrays: character, group
    number and weight of every membership."""
    tops = {}
    members, numbers, weights = [], [], []
    for index, character in enumerate(characters):
        own = list(dict.fromkeys(top_group(entry) for entry in character[field] or []))
        for top in own:
            members.append(index)
            numbers.append(tops.setdefault(top, len(tops)))
            weights.append(1 / len(own))
    return (
        np.array(members, dtype=np.int32),
        np.array(numbers, dtype=np.int32),
        np.array(weights, dtype=np.float32),
    )


# Data every worker process needs; filled once per process by init_worker
_worker = {}


def init_worker(characters, band_modes, ranks, missing):
    """Runs once in every worker process: keep the shared data and build the comparers."""
    _worker["characters"] = characters
    _worker["band_modes"] = band_modes
    _worker["ranks"] = ranks
    _worker["missing"] = missing
    _worker["weighted"] = Similarity(characters) if "overall" in band_modes else None
    _worker["similarity"] = Similarity(characters, size_weighting=False)
    _worker["unknown_bounty"] = np.array([c["bounty"] == "Unknown" for c in characters])


def character_bands(i):
    """The strongest bands of character i in every band mode: mode -> (partners, values).
    Runs in a worker process, many characters at the same time."""
    characters = _worker["characters"]
    band_modes = _worker["band_modes"]
    ranks, missing = _worker["ranks"], _worker["missing"]
    n = len(characters)
    a = characters[i]
    rng = np.random.default_rng((1, i))  # own random numbers per character, same every run

    # Single modes compared feature by feature; rank modes are filled in below
    features = _worker["similarity"].features
    compared = [m for m in band_modes if m != "overall" and m not in ranks]
    rows = {mode: np.full(n, np.nan, dtype=np.float32) for mode in band_modes}
    for j, b in enumerate(characters):
        if i == j:
            continue
        for mode in compared:
            value = features[mode](a, b)
            if value is not None:
                rows[mode][j] = value
        if "overall" in rows:
            rows["overall"][j] = _worker["weighted"].overall(a, b)

    # Rank modes: the distance in the sorted order instead of the values
    for mode, positions in ranks.items():
        if np.isnan(positions[i]):
            continue
        both = ~np.isnan(positions)
        both[i] = False
        distance = np.abs(positions[both] - positions[i]) / RANK_WIDTH
        rows[mode][both] = np.exp(-CURVE_SCALE * distance ** CURVE_SHARPNESS)

    # Bounty 'Unknown' is its own group in the single mode
    if "bounty" in rows and _worker["unknown_bounty"][i]:
        others = _worker["unknown_bounty"].copy()
        others[i] = False
        rows["bounty"][others] = 1.0

    result = {}
    for mode, row in rows.items():
        if mode != "overall" and missing[mode][i]:
            continue  # held together by its 'no data' group, no bands needed
        min_partners = MIN_PARTNERS if mode in NUMBER_MODES else 0
        result[mode] = strongest(row, TOP_K, MIN_SIMILARITY, rng, min_partners)
    return result


def build_graph(characters, only_modes=None):
    """Compare every pair once per side, keep the strongest bands of every mode, save them.

    Plain category modes get no bands, only a group number per character. In the other
    single modes, characters without data form a group as well instead of using bands.
    The characters are spread over all processor cores. With only_modes, just these
    modes are computed again; all others are taken over from the saved graph.
    """
    single_modes = [
        f for f in Similarity(characters, size_weighting=False).features
        if f not in SKIPPED_SINGLE_MODES
    ]
    all_modes = ["overall"] + single_modes
    selected = all_modes if not only_modes else only_modes
    unknown = [mode for mode in selected if mode not in all_modes]
    if unknown:
        sys.exit(f"Unknown modes: {unknown}. Possible: {', '.join(all_modes)}")
    band_modes = [m for m in selected if m not in GROUP_MODES]
    n = len(characters)
    rng = np.random.default_rng(1)

    # Groups and 'no data' of every single mode (fast, always for all modes)
    groups, missing = {}, {}
    for mode in single_modes:
        if mode in GROUP_MODES:
            labels = [GROUP_MODES[mode](c) for c in characters]
            missing[mode] = np.array([label is None for label in labels])
            groups[mode] = group_numbers(labels)
        else:
            missing[mode] = np.array([not has_data(c, mode) for c in characters])
            groups[mode] = np.where(missing[mode], 0, -1).astype(np.int32)  # -1: no group

    # Rank modes: every character's position in the sorted order of that number
    ranks = {
        mode: rank_positions(np.array([number_value(c, mode) for c in characters]), rng)
        for mode in RANK_MODES if mode in band_modes
    }

    edges = {mode: ([], [], []) for mode in band_modes}
    workers = WORKERS or os.cpu_count()
    print(f"Comparing {n} characters in {len(band_modes)} band modes on {workers} cores")
    with Pool(workers, initializer=init_worker, initargs=(characters, band_modes, ranks, missing)) as pool:
        for i, result in enumerate(pool.imap(character_bands, range(n), chunksize=8)):
            for mode, (best, best_values) in result.items():
                mode_rows, mode_cols, mode_values = edges[mode]
                mode_rows.extend([i] * len(best))
                mode_cols.extend(best.tolist())
                mode_values.extend(best_values.tolist())
            if (i + 1) % 100 == 0:
                print(f"{i + 1}/{n} characters done")

    # Only some modes: start from the saved graph and replace those modes
    arrays = {}
    if only_modes:
        saved = np.load(GRAPH_FILE)
        if [str(name) for name in saved["names"]] != [c["display_name"] for c in characters]:
            sys.exit("The characters changed since the last full run: run without modes first.")
        arrays = {key: saved[key] for key in saved.files}
    arrays["names"] = np.array([c["display_name"] for c in characters])

    for mode in all_modes:
        if mode in groups:
            arrays[f"{mode}__groups"] = groups[mode]
            arrays[f"{mode}__missing"] = missing[mode]  # for placing 'no data' aside
        if mode in TOP_GROUP_MODES:
            top_members, top_numbers, top_weights = top_memberships(characters, mode)
            arrays[f"{mode}__top_members"] = top_members
            arrays[f"{mode}__top_numbers"] = top_numbers
            arrays[f"{mode}__top_weights"] = top_weights
        if mode not in selected:
            continue
        mode_rows, mode_cols, mode_values = edges.get(mode, ([], [], []))
        r, c, v = merge_directions(
            np.array(mode_rows, dtype=np.int32),
            np.array(mode_cols, dtype=np.int32),
            np.array(mode_values, dtype=np.float32),
            n,
        )
        arrays[f"{mode}__rows"] = r
        arrays[f"{mode}__cols"] = c
        arrays[f"{mode}__values"] = v
        group_count = len(set(groups[mode].tolist()) - {-1}) if mode in groups else 0
        print(f"{mode:18} {len(v):8} bands  {group_count:4} groups")

    if only_modes and "overall" not in selected:
        print("Note: the overall mode was not computed again and may be out of date.")
    np.savez_compressed(GRAPH_FILE, **arrays)
    print(f"Saved graph to {GRAPH_FILE}")


if __name__ == "__main__":
    # python similarity.py                     -> everything
    # python similarity.py origin residences   -> only these modes, the rest stays
    build_graph(load_json(CLEAN_FILE, []), sys.argv[1:])