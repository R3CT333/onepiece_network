import math
import re
from collections import Counter
from datetime import date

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
DORIKI_FACTOR = 1.15
BIRTHDAY_WIDTH = 30  # days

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
}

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


def group_keys(entries):
    """Every group and sub-group of a character, each counted once."""
    keys = set()
    for entry in entries:
        keys.add((entry["name"], None))
        if entry["sub"]:
            keys.add((entry["name"], entry["sub"]))
    return keys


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
    """

    def __init__(self, characters):
        self.cover_counts = Counter()
        self.token_counts = {field: Counter() for field in TOKEN_FIELDS}
        # Group sizes: all members, current members, current canon members
        self.group_counts = {"all": Counter(), "current": Counter(), "canon": Counter()}
        self.occupation_counts = Counter()
        self.word_counts = Counter()
        self.actor_counts = Counter()
        self.haki_counts = Counter()
        self.antagonist_counts = Counter()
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
            self.occupation_counts.update({e["name"] for e in occupations})
            occupation_words = set()
            for entry in occupations:
                occupation_words |= words(entry["name"])
            self.word_counts.update(occupation_words)

            self.actor_counts.update({e["name"] for e in c["japanese_voice_actors"] or []})
            self.haki_counts.update(c["haki"] or [])
            self.antagonist_counts.update(c["antagonist_sagas"] or [])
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
            "doriki": lambda a, b: self.ratio(a, b, "doriki", DORIKI_FACTOR),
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
        }

    def compare(self, a, b):
        """All feature similarities of two characters. None means: not comparable."""
        return {name: function(a, b) for name, function in self.features.items()}

    def overall(self, a, b):
        """Overall similarity: every match fills its weighted share of what is missing."""
        strengths = []
        for feature, value in self.compare(a, b).items():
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
        return curve(abs(a[field] - b[field]), width, sharpness)

    def ratio(self, a, b, field, factor):
        va, vb = a[field], b[field]
        if not isinstance(va, (int, float)) or not isinstance(vb, (int, float)):
            return None
        if va <= 0 or vb <= 0:
            return None
        return curve(abs(math.log(va / vb)), math.log(factor))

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
        shared = set(a[field]) & set(b[field])
        strengths = [
            size_weight(counts[value], GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT)
            for value in shared
        ]
        return combine(strengths)

    def haki(self, a, b):
        return self.shared_values(a, b, "haki", self.haki_counts)

    def antagonist_sagas(self, a, b):
        return self.shared_values(a, b, "antagonist_sagas", self.antagonist_counts)

    def named_blades(self, a, b):
        if not a["named_blades"] or not b["named_blades"]:
            return None
        pairs = []
        for i, ba in enumerate(a["named_blades"]):
            for j, bb in enumerate(b["named_blades"]):
                if ba["name"] == bb["name"]:
                    # The same blade passed on, like Wado Ichimonji from Kuina to Zoro
                    strength = 1.0
                elif ba["grade"] == bb["grade"] and ba["grade"] not in UNGRADED:
                    count = self.blade_grade_counts[ba["grade"]]
                    strength = BLADE_SAME_GRADE * size_weight(count, GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT)
                else:
                    continue
                if ba["non_canon"] or bb["non_canon"]:
                    strength *= BLADE_NON_CANON_FACTOR
                pairs.append((strength, i, j))
        return combine(best_matches(pairs))

    def cover_stories(self, a, b):
        if not a["cover_stories"] or not b["cover_stories"]:
            return None
        shared = set(a["cover_stories"]) & set(b["cover_stories"])
        strengths = [
            COVER_MATCH_SHARE * size_weight(self.cover_counts[story], COVER_FULL_SIZE, 0.5)
            for story in shared
        ]
        return combine(strengths)

    def tokens(self, a, b, field):
        """Entries with levels (places, races, fighting styles): most specific match counts."""
        if not a[field] or not b[field]:
            return None
        counts = self.token_counts[field]
        pairs = []
        for i, ea in enumerate(a[field]):
            for j, eb in enumerate(b[field]):
                shared = place_tokens(ea) & place_tokens(eb)
                if not shared:
                    continue
                # The most specific shared value is the one with the fewest characters
                count = min(counts[token] for token in shared)
                strength = size_weight(count, GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT)
                if is_flagged(ea) or is_flagged(eb):
                    strength *= FLAGGED_FACTOR
                pairs.append((strength, i, j))
        return combine(best_matches(pairs))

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
                if ea["name"] != eb["name"]:
                    continue
                if ea["sub"] and ea["sub"] == eb["sub"]:
                    count = self.group_size(ea["name"], ea["sub"])
                else:
                    count = self.group_size(ea["name"])
                strength = size_weight(count, AFFILIATION_FULL_SIZE, GROUP_SIZE_EXPONENT)
                if is_flagged(ea) or is_flagged(eb):
                    strength *= FLAGGED_FACTOR
                # A movie or game character's membership only exists outside the story
                if a["canon"] != b["canon"]:
                    strength *= NON_CANON_GROUP_FACTOR
                pairs.append((strength, i, j))
        return combine(best_matches(pairs))

    def occupations(self, a, b):
        if not a["occupations"] or not b["occupations"]:
            return None
        pairs = []
        for i, ea in enumerate(a["occupations"]):
            for j, eb in enumerate(b["occupations"]):
                if ea["name"] == eb["name"]:
                    count = self.occupation_counts[ea["name"]]
                    strength = size_weight(count, GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT)
                else:
                    shared = words(ea["name"]) & words(eb["name"])
                    if not shared:
                        continue
                    count = min(self.word_counts[word] for word in shared)
                    strength = WORD_MATCH_FACTOR * size_weight(
                        count, GROUP_FULL_SIZE, GROUP_SIZE_EXPONENT
                    )
                if is_flagged(ea) or is_flagged(eb):
                    strength *= FLAGGED_FACTOR
                pairs.append((strength, i, j))
        return combine(best_matches(pairs))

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
                strength = size_weight(count, ACTOR_FULL_SIZE, ACTOR_SIZE_EXPONENT)
                # Role variants like 'young' or 'OVA' count half, time spans fully
                if is_role_variant(ea) or is_role_variant(eb) or is_flagged(ea) or is_flagged(eb):
                    strength *= FLAGGED_FACTOR
                pairs.append((strength, i, j))
        return combine(best_matches(pairs))

    def live_action(self, a, b):
        if not a["live_action_actors"] or not b["live_action_actors"]:
            return None
        return 1.0