import math

import numpy as np
import pygame
from pygame import gfxdraw

from arcs import ARCS
from cleaner import MONTHS

WIDTH, HEIGHT = 1400, 900  # start size of the window, it can be resized freely
BACKGROUND = (15, 15, 25)
TEXT_COLOR = (230, 230, 230)
DIM_TEXT_COLOR = (150, 150, 170)
DETAIL_COLOR = (180, 200, 255)
LABEL_BACKGROUND = (0, 0, 0)
HELP_BACKGROUND = (0, 0, 0, 210)  # last value: transparency, 0 invisible to 255 solid
LEGEND_BACKGROUND = (0, 0, 0, 190)
LEGEND_SELECTED_BACKGROUND = (0, 90, 80, 230)
FILTER_BACKGROUND = (40, 40, 60, 230)
BUTTON_COLOR = (60, 60, 80)
MATCH_COLOR = (255, 220, 0)
SEARCH_COLOR = (255, 255, 255)
SEARCH_LIST_BACKGROUND = (0, 0, 0, 210)
SEARCH_CURRENT_BACKGROUND = (70, 70, 100, 230)
MAX_SEARCH_LIST = 8  # matches shown in the list above the search line
LEGEND_COLOR = (0, 220, 180)
SELECTED_COLOR = (255, 255, 255)
BAND_COLOR = (170, 170, 190)
POINT_SIZE_SHARE = 0.5  # point radius as a share of the minimum distance: circles just touch
MIN_POINT_RADIUS = 2  # pixels: points never get smaller than this (1 looks square)
RING_GAP = 4  # pixels between a point and its highlight ring
HOVER_DISTANCE = 8  # pixels: how close the mouse must be to show a name
CLICK_DISTANCE = 5  # pixels: a press and release closer than this is a click, not a drag
MAX_DETAIL_LENGTH = 90  # characters: longer values are cut off
START_ZOOM = 0.4
ZOOM_STEP = 1.1  # one wheel step zooms by this factor
FIT_PERCENTILE = 2  # ignore the outermost 2 % of points on each side when fitting
FIT_MARGIN = 0.9  # use 90 % of the window, leave a small border

LEGEND_TOP = 60  # pixels from the top of the window
LEGEND_WIDTH = 290
LEGEND_ROW = 18  # pixels per line
LEGEND_SCROLL_STEP = 3  # lines per wheel step
LEGEND_HEADER_ROWS = 2  # title line and filter line
MAX_LEGEND_LABEL = 34  # characters: longer values are cut off
LEGEND_INDENT = 12  # pixels per level in tree legends
LEGEND_ARROW_WIDTH = 14  # clicks left of the name (on the +/-) open or close a level
NO_DATA = "no data"

HELP_LINES = [
    ("Left / Right", "switch mode"),
    ("Mouse wheel", "zoom (or scroll legend)"),
    ("Drag", "move the view"),
    ("F", "fit into window"),
    ("F11", "fullscreen on / off"),
    ("Click point", "select, show bands"),
    ("Click empty", "clear selection"),
    ("Click legend", "highlight a value"),
    ("Click filter", "type to filter legend"),
    ("L", "show / hide legend"),
    ("Enter", "search / select match"),
    ("Up / Down", "step through matches"),
    ("Esc", "close search / quit"),
    ("Q / A", "attraction up / down"),
    ("W / S", "repulsion up / down"),
    ("E / D", "contrast up / down"),
    ("T / G", "min distance up / down"),
    ("U / J", "gravity up / down"),
    ("I / K", "repulsion balance up / down"),
    ("O / P", "group balance up / down"),
    ("N / M", "top group pull up / down"),
    ("R", "reheat, let points move again"),
    ("X / Shuffle", "mix all points, sort anew"),
    ("H", "show / hide help"),
]

SAGA_COLORS = {
    "East Blue": (66, 135, 245),
    "Arabasta": (245, 197, 66),
    "Sky Island": (120, 220, 120),
    "Water 7": (40, 60, 200),
    "Thriller Bark": (150, 70, 200),
    "Summit War": (200, 200, 200),
    "Fish-Man Island": (60, 200, 220),
    "Dressrosa": (240, 120, 220),
    "Whole Cake Island": (255, 140, 180),
    "Wano Country": (230, 50, 60),
    "Final": (255, 255, 255),
}
NON_CANON_COLOR = (80, 80, 80)
NO_SAGA_COLOR = (140, 140, 140)


def color_for(character):
    """Point colour: debut saga for canon characters, grey for the rest."""
    if not character["canon"]:
        return NON_CANON_COLOR
    return SAGA_COLORS.get(character["debut_saga"], NO_SAGA_COLOR)


# --- Shared helpers for labels ---


def most_specific_names(entries):
    """Only the most specific level of each entry: 'Clones' instead of
    'Characters Created by Science (Clones)', 'Swordsmen' instead of the whole path."""
    names = []
    for entry in entries or []:
        name = entry["sub"].split(", ")[-1] if entry["sub"] else entry["name"]
        if name not in names:
            names.append(name)
    return names


def entry_names(entries):
    """The names of all entries, each once: 'Straw Hat Pirates', 'Shimotsuki Family' ..."""
    return list(dict.fromkeys(entry["name"] for entry in entries or []))


def fruit_kinds(character):
    """'Mythical Zoan', 'Artificial Zoan', 'Logia' ... for each of the character's fruits."""
    kinds = []
    for suffix in ["", "_2"]:
        if character["devil_fruit_class" + suffix] is None:
            continue
        kind = character["devil_fruit_class" + suffix]
        if character["devil_fruit_subtype" + suffix]:
            kind = f"{character['devil_fruit_subtype' + suffix]} {kind}"
        if character["devil_fruit_artificial" + suffix]:
            kind = f"Artificial {kind}"
        kinds.append(kind)
    return kinds


# --- What a character's value in the current mode looks like ---


def format_entries(entries):
    """'Straw Hat Pirates, Dadan Family (former)' from a list of entries."""
    parts = []
    for entry in entries or []:
        text = entry["name"]
        if entry.get("sub"):
            text += f" ({entry['sub']})"
        if entry.get("former"):
            text += " [former]"
        parts.append(text)
    return ", ".join(parts)


def format_number(value, unit="", qualifier=None):
    """'3,000,000,000', '174 cm', '30+' ..."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    text = f"{value:,}" if isinstance(value, int) else f"{value:,.1f}"
    if qualifier:
        text += f" ({qualifier})"
    return f"{text}{unit}"


def format_birthday(character):
    if character["birthday_month"] is None:
        return None
    text = f"{MONTHS[character['birthday_month'] - 1]} {character['birthday_day']}"
    if character["birthday_note"]:
        text += f" ({character['birthday_note']})"
    return text


def format_gender(character):
    if character["gender"] is None:
        return None
    return character["gender"] + (", transgender" if character["transgender"] else "")


def format_blood_type(character):
    if character["blood_type"] is None:
        return None
    extra = character["blood_type_extra"]
    return character["blood_type"] + (f" ({extra})" if extra else "")


def format_bounty(character):
    text = format_number(character["bounty"], qualifier=character["bounty_qualifier"])
    if text and character["bounty_is_equivalent"]:
        text += " (Marine equivalent)"
    return text


def format_most_specific(entries):
    return ", ".join(most_specific_names(entries)) or None


def format_devil_fruit(character):
    parts = []
    for suffix, kind in zip(["", "_2"], fruit_kinds(character)):
        name = character["devil_fruit_english_name" + suffix] or "unnamed"
        parts.append(f"{name} ({kind})")
    text = ", ".join(parts)
    if text and character["devil_fruit_awakened"]:
        text += ", awakened"
    return text or None


def format_blades(character):
    blades = character["named_blades"] or []
    return ", ".join(f"{b['name']} ({b['grade']})" for b in blades) or None


def format_non_canon(character):
    if character["non_canon_type"] is None:
        return None
    source = character["non_canon_source"]
    return character["non_canon_type"] + (f": {source}" if source else "")


def join(values):
    return ", ".join(values) if values else None


# Mode -> (label, function giving the character's value as text)
MODE_DETAILS = {
    "canon": ("Canon", lambda c: "canon" if c["canon"] else "non-canon"),
    "status": ("Status", lambda c: c["status"]),
    "debut_part": ("Part", lambda c: c["debut_part"]),
    "debut_saga": ("Saga", lambda c: c["debut_saga"]),
    "debut_arc": ("Arc", lambda c: c["debut_arc"]),
    "chapter": ("Chapter", lambda c: format_number(c["chapter"])),
    "episode": ("Episode", lambda c: format_number(c["episode"])),
    "year": ("Year", lambda c: str(c["year"]) if c["year"] else None),
    "gender": ("Gender", format_gender),
    "races": ("Race", lambda c: format_most_specific(c["races"])),
    "age": ("Age", lambda c: format_number(c["age"], qualifier=c["age_qualifier"])),
    "height": ("Height", lambda c: format_number(c["height"], " cm", c["height_qualifier"])),
    "blood_type": ("Blood type", format_blood_type),
    "birthday": ("Birthday", format_birthday),
    "bounty": ("Bounty", format_bounty),
    "doriki": ("Doriki", lambda c: format_number(c["doriki"])),
    "haki": ("Haki", lambda c: join(c["haki"])),
    "fighting_styles": ("Fighting style", lambda c: format_most_specific(c["fighting_styles"])),
    "named_blades": ("Blades", format_blades),
    "devil_fruit": ("Devil fruit", format_devil_fruit),
    "origin": ("Origin", lambda c: format_entries(c["origin"]) or None),
    "residences": ("Residences", lambda c: format_entries(c["residences"]) or None),
    "affiliations": ("Affiliations", lambda c: format_entries(c["affiliations"]) or None),
    "occupations": ("Occupations", lambda c: format_entries(c["occupations"]) or None),
    "cover_stories": ("Cover stories", lambda c: join(c["cover_stories"])),
    "appearances": ("Appearances", lambda c: (join(c["arcs"][:6]) + (" ..." if len(c["arcs"]) > 6 else "")) if c["arcs"] else None),
    "antagonist_sagas": ("Antagonist in", lambda c: join(c["antagonist_sagas"])),
    "non_canon_origin": ("Non-canon origin", format_non_canon),
    "voice_actors": ("Voice actors", lambda c: format_entries(c["japanese_voice_actors"]) or None),
    "relationships": ("Relationships", lambda c: ", ".join(
        f"{e['name']} ({e['kind']})" for e in (c["relationships"] or [])[:6]
    ) + (" ..." if len(c["relationships"] or []) > 6 else "") or None),
    "live_action": ("Live action", lambda c: format_entries(c["live_action_actors"]) or None),
}


def describe(character, mode):
    """'Status: Deceased' for the current mode, or None in modes without a single value."""
    if mode not in MODE_DETAILS:
        return None
    label, function = MODE_DETAILS[mode]
    value = function(character) or NO_DATA
    text = f"{label}: {value}"
    if len(text) > MAX_DETAIL_LENGTH:
        text = text[:MAX_DETAIL_LENGTH - 3] + "..."
    return text


# --- Legend: which values exist in a mode, numbers grouped into ranges ---

# Ranges as (upper limit, label), in their natural order
AGE_BINS = [
    (10, "0-9"), (20, "10-19"), (30, "20-29"), (40, "30-39"), (50, "40-49"),
    (60, "50-59"), (80, "60-79"), (100, "80-99"), (200, "100-199"), (math.inf, "200+"),
]
HEIGHT_BINS = [
    (100, "under 1 m"), (150, "1 - 1.5 m"), (170, "1.5 - 1.7 m"), (190, "1.7 - 1.9 m"),
    (250, "1.9 - 2.5 m"), (500, "2.5 - 5 m"), (1000, "5 - 10 m"), (math.inf, "over 10 m"),
]
BOUNTY_BINS = [
    (1e6, "under 1 M"), (1e7, "1 - 10 M"), (1e8, "10 - 100 M"), (5e8, "100 - 500 M"),
    (1e9, "500 M - 1 B"), (3e9, "1 - 3 B"), (math.inf, "over 3 B"),
]
DORIKI_BINS = [(100, "under 100"), (1000, "100 - 999"), (3000, "1,000 - 2,999"), (math.inf, "3,000+")]

BINNED_MODES = {"age": AGE_BINS, "height": HEIGHT_BINS, "bounty": BOUNTY_BINS, "doriki": DORIKI_BINS}


def bin_label(value, bins):
    """The label of the range a number falls into."""
    for upper, label in bins:
        if value < upper:
            return label
    return bins[-1][1]


def hundreds(value):
    """Chapter 437 -> '400-499'."""
    start = (value // 100) * 100
    return f"{max(start, 1)}-{start + 99}"


def number_bin(character, mode):
    value = character[mode]
    if not isinstance(value, (int, float)):
        return []
    return [bin_label(value, BINNED_MODES[mode])]


def bounty_bin(character):
    if character["bounty"] == "Unknown":
        return ["Unknown"]
    return number_bin(character, "bounty")


def single(field):
    """Legend function for a field with one plain value."""
    return lambda c: [str(c[field])] if c[field] is not None else []


# Mode -> function giving the legend values of a character (a list, may be empty)
LEGEND_LABELS = {
    "canon": lambda c: ["canon" if c["canon"] else "non-canon"],
    "status": single("status"),
    "debut_part": single("debut_part"),
    "debut_saga": single("debut_saga"),
    "debut_arc": single("debut_arc"),
    "chapter": lambda c: [hundreds(c["chapter"])] if c["chapter"] is not None else [],
    "episode": lambda c: [hundreds(c["episode"])] if c["episode"] is not None else [],
    "year": single("year"),
    "gender": lambda c: ([c["gender"]] if c["gender"] else []) + (["transgender"] if c["transgender"] else []),
    "races": lambda c: most_specific_names(c["races"]),
    "age": lambda c: number_bin(c, "age"),
    "height": lambda c: number_bin(c, "height"),
    "blood_type": single("blood_type"),
    "birthday": lambda c: [MONTHS[c["birthday_month"] - 1]] if c["birthday_month"] else [],
    "bounty": bounty_bin,
    "doriki": lambda c: number_bin(c, "doriki"),
    "haki": lambda c: list(c["haki"] or []),
    "fighting_styles": lambda c: most_specific_names(c["fighting_styles"]),
    "named_blades": lambda c: list(dict.fromkeys(b["grade"] for b in c["named_blades"] or [])),
    "devil_fruit": fruit_kinds,
    "origin": lambda c: entry_names(c["origin"]),
    "residences": lambda c: entry_names(c["residences"]),
    "affiliations": lambda c: entry_names(c["affiliations"]),
    "occupations": lambda c: entry_names(c["occupations"]),
    "cover_stories": lambda c: list(c["cover_stories"] or []),
    "antagonist_sagas": lambda c: list(c["antagonist_sagas"] or []),
    "non_canon_origin": lambda c: [c["non_canon_source"] or c["non_canon_type"]] if c["non_canon_type"] else [],
    "voice_actors": lambda c: entry_names(c["japanese_voice_actors"]),
    "relationships": lambda c: list(dict.fromkeys(e["kind"] for e in c["relationships"] or [])),
    "live_action": lambda c: ["has live-action actor"] if c["live_action_actors"] else [],
}


# Saga of every arc, for the arc legend: Saga > Arc; movies and specials go to 'Non-Canon'
ARC_SAGAS = {entry["name"]: f"{entry['saga']} Saga" for entry in ARCS}


def entry_path(entry):
    """'Grand Line (Paradise, Water 7)' -> ('Grand Line', 'Paradise', 'Water 7');
    groups start with their parents: ('World Government', 'Marines', 'G-5')."""
    parts = [part.strip() for part in (entry["sub"] or "").split(",") if part.strip()]
    return tuple(entry.get("parents", []) + [entry["name"]] + parts)


# Modes whose values form a tree: mode -> function giving the paths of a character.
# The legend shows them as levels to open and close; a level counts everyone below it.
TREE_LEGENDS = {
    "origin": lambda c: [entry_path(entry) for entry in c["origin"] or []],
    "residences": lambda c: [entry_path(entry) for entry in c["residences"] or []],
    "affiliations": lambda c: [entry_path(entry) for entry in c["affiliations"] or []],
    "races": lambda c: [entry_path(entry) for entry in c["races"] or []],
    "fighting_styles": lambda c: [entry_path(entry) for entry in c["fighting_styles"] or []],
    "appearances": lambda c: [(ARC_SAGAS.get(arc, "Non-Canon"), arc) for arc in c["arcs"] or []],
    "occupations": lambda c: [entry_path(entry) for entry in c["occupations"] or []],
}


def legend_label(key):
    """The text of a legend entry: tree entries are paths, the last place is shown."""
    return key[-1] if isinstance(key, tuple) else key


def legend_order(mode, members):
    """Legend entries (label, count): numbers and months in natural order,
    everything else by frequency. 'no data' always comes last."""
    items = [(label, len(indices)) for label, indices in members.items() if label != NO_DATA]

    if mode in BINNED_MODES:
        order = [label for _, label in BINNED_MODES[mode]] + ["Unknown"]
        items.sort(key=lambda item: order.index(item[0]))
    elif mode in ("chapter", "episode", "year"):
        items.sort(key=lambda item: int(item[0].split("-")[0]))
    elif mode == "birthday":
        items.sort(key=lambda item: MONTHS.index(item[0]))
    else:
        items.sort(key=lambda item: (-item[1], item[0]))

    if NO_DATA in members:
        items.append((NO_DATA, len(members[NO_DATA])))
    return items


class Renderer:
    """Draws the points of the simulation and handles zoom, panning, search, selection and legend."""

    def __init__(self, names, colors, characters):
        pygame.init()
        self.window_size = (WIDTH, HEIGHT)
        self.fullscreen = False
        self.screen = pygame.display.set_mode(self.window_size, pygame.RESIZABLE)
        pygame.display.set_caption("One Piece Network")
        self.small_font = pygame.font.SysFont("arial", 13)
        self.font = pygame.font.SysFont("arial", 16)
        self.big_font = pygame.font.SysFont("arial", 22, bold=True)

        self.names = names
        self.lower_names = [name.lower() for name in names]
        self.colors = colors
        self.characters = characters

        self.zoom = START_ZOOM
        self.offset = np.array([WIDTH / 2, HEIGHT / 2])
        self.auto_fit = True
        self.dragging = False
        self.press_position = None
        self.screen_positions = None
        self.point_radius = MIN_POINT_RADIUS

        self.search_active = False
        self.search_text = ""
        self.search_index = 0  # which match is the current one
        self.selected = None
        self.show_help = False
        self.shuffle_requested = False  # set by the shuffle button, handled in main

        self.show_legend = True
        self.legend_mode = None
        self.legend_items = []  # (key, count) in display order; a key is a label or a path
        self.legend_members = {}  # key -> indices of the characters with that value
        self.legend_children = {}  # tree legends: path -> paths one level below
        self.legend_expanded = set()  # tree legends: open paths
        self.legend_scroll = 0
        self.legend_selected = None
        self.legend_search_active = False
        self.legend_filter = ""

    # --- Window ---

    @property
    def width(self):
        return self.screen.get_width()

    @property
    def height(self):
        return self.screen.get_height()

    def shuffle_button(self):
        """The shuffle button, left of the help button."""
        return pygame.Rect(self.width - 220, 10, 100, 30)

    def help_button(self):
        """The help button, always in the top right corner of the current window."""
        return pygame.Rect(self.width - 110, 10, 100, 30)

    def toggle_fullscreen(self):
        """Switch between fullscreen and a resizable window."""
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            self.window_size = self.screen.get_size()  # remember it for switching back
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode(self.window_size, pygame.RESIZABLE)

    # --- Legend ---

    def update_legend(self, mode):
        """Collect the values of the current mode, once per mode switch."""
        if mode == self.legend_mode:
            return
        self.legend_mode = mode
        self.legend_scroll = 0
        self.legend_selected = None
        self.legend_filter = ""
        self.legend_search_active = False
        self.legend_members = {}
        self.legend_children = {}
        self.legend_expanded = set()

        if mode in TREE_LEGENDS:
            self.build_tree_legend(TREE_LEGENDS[mode])
            return

        function = LEGEND_LABELS.get(mode)
        if function is None:
            self.legend_items = []
            return

        for index, character in enumerate(self.characters):
            labels = function(character) or [NO_DATA]
            for label in dict.fromkeys(labels):  # each value once per character
                self.legend_members.setdefault(label, []).append(index)
        self.legend_items = legend_order(mode, self.legend_members)

    def build_tree_legend(self, function):
        """Every level of every path is an entry: a character in 'Grand Line > Paradise >
        Water 7' counts for all three. Entries below a level are sorted by size."""
        members = {}
        for index, character in enumerate(self.characters):
            nodes = set()
            for path in function(character):
                nodes.update(path[:depth] for depth in range(1, len(path) + 1))
            for node in nodes or {NO_DATA}:
                members.setdefault(node, []).append(index)
        self.legend_members = members

        children = {}
        for node in members:
            if isinstance(node, tuple) and len(node) > 1:
                children.setdefault(node[:-1], []).append(node)
        order = lambda node: (-len(members[node]), legend_label(node))
        self.legend_children = {parent: sorted(kids, key=order) for parent, kids in children.items()}
        roots = sorted((node for node in members if isinstance(node, tuple) and len(node) == 1), key=order)

        # All entries in tree order: each level followed by everything below it
        items = []

        def add(node):
            items.append((node, len(members[node])))
            for child in self.legend_children.get(node, []):
                add(child)

        for root in roots:
            add(root)
        if NO_DATA in members:
            items.append((NO_DATA, len(members[NO_DATA])))
        self.legend_items = items

    def is_tree_legend(self):
        return self.legend_mode in TREE_LEGENDS

    def filtered_legend(self):
        """The legend entries to show. Plain legends: those containing the filter text.
        Tree legends: the open levels, or with a filter the matches and their parents."""
        text = self.legend_filter.lower().strip()
        if not self.is_tree_legend():
            if not text:
                return self.legend_items
            return [item for item in self.legend_items if text in item[0].lower()]

        if text:
            shown = set()
            for key, _ in self.legend_items:
                if text in legend_label(key).lower():
                    if isinstance(key, tuple):
                        shown.update(key[:depth] for depth in range(1, len(key) + 1))
                    else:
                        shown.add(key)
            return [item for item in self.legend_items if item[0] in shown]

        # Without a filter: a level is shown if all levels above it are open
        return [
            (key, count) for key, count in self.legend_items
            if not isinstance(key, tuple)
            or all(key[:depth] in self.legend_expanded for depth in range(1, len(key)))
        ]

    def legend_visible_rows(self):
        """How many legend values fit into the window."""
        return max(1, (self.height - LEGEND_TOP - 60) // LEGEND_ROW - LEGEND_HEADER_ROWS)

    def legend_rect(self):
        """The area of the legend panel, or None if there is no legend."""
        if not self.show_legend or not self.legend_items:
            return None
        rows = min(self.legend_visible_rows(), len(self.filtered_legend())) + LEGEND_HEADER_ROWS
        return pygame.Rect(10, LEGEND_TOP, LEGEND_WIDTH, rows * LEGEND_ROW + 10)

    def legend_click(self, position):
        """Click on the filter line: start typing. Click on a value: (un)select it."""
        rect = self.legend_rect()
        row = (position[1] - rect.y - 5) // LEGEND_ROW
        if row == 1:
            self.legend_search_active = True
            return
        index = self.legend_scroll + row - LEGEND_HEADER_ROWS
        items = self.filtered_legend()
        if row >= LEGEND_HEADER_ROWS and index < len(items):
            key = items[index][0]
            # In tree legends, a click on the +/- opens or closes the level
            if key in self.legend_children:
                arrow_end = 10 + (len(key) - 1) * LEGEND_INDENT + LEGEND_ARROW_WIDTH
                if position[0] - rect.x < arrow_end:
                    self.legend_expanded ^= {key}
                    # Closing a level can leave the scroll position behind the end
                    most = max(0, len(self.filtered_legend()) - self.legend_visible_rows())
                    self.legend_scroll = min(self.legend_scroll, most)
                    return
            self.legend_selected = None if key == self.legend_selected else key

    def handle_legend_search_event(self, event):
        """Typing into the legend filter. Enter keeps the filter, Esc clears it."""
        if event.type == pygame.TEXTINPUT:
            self.legend_filter += event.text
            self.legend_scroll = 0
        elif event.key == pygame.K_BACKSPACE:
            self.legend_filter = self.legend_filter[:-1]
            self.legend_scroll = 0
        elif event.key == pygame.K_RETURN:
            self.legend_search_active = False
        elif event.key == pygame.K_ESCAPE:
            self.legend_filter = ""
            self.legend_search_active = False
        return True

    # --- Camera ---

    def to_screen(self, positions):
        """Simulation coordinates -> pixel coordinates on the screen."""
        return positions * self.zoom + self.offset

    def fit(self, positions):
        """Zoom and move the camera so that (almost) all points fit into the window."""
        low = np.percentile(positions, FIT_PERCENTILE, axis=0)
        high = np.percentile(positions, 100 - FIT_PERCENTILE, axis=0)
        size = np.maximum(high - low, 1.0)
        self.zoom = FIT_MARGIN * min(self.width / size[0], self.height / size[1])
        center = (low + high) / 2
        self.offset = np.array([self.width / 2, self.height / 2]) - center * self.zoom

    # --- Input ---

    def handle_event(self, event):
        """React to mouse and keyboard. Returns True if the event was used here."""
        if event.type == pygame.VIDEORESIZE:
            # The window was resized by dragging its border; pygame adapts the screen itself
            return True

        if self.legend_search_active and event.type in (pygame.TEXTINPUT, pygame.KEYDOWN):
            return self.handle_legend_search_event(event)

        if self.search_active and event.type in (pygame.TEXTINPUT, pygame.KEYDOWN):
            return self.handle_search_event(event)

        if event.type == pygame.MOUSEWHEEL:
            mouse = pygame.mouse.get_pos()
            legend = self.legend_rect()
            if legend and legend.collidepoint(mouse):
                # Over the legend: scroll it instead of zooming
                most = max(0, len(self.filtered_legend()) - self.legend_visible_rows())
                self.legend_scroll = min(most, max(0, self.legend_scroll - event.y * LEGEND_SCROLL_STEP))
                return True

            self.auto_fit = False
            factor = ZOOM_STEP if event.y > 0 else 1 / ZOOM_STEP
            mouse = np.array(mouse)
            # Keep the point under the mouse in place while zooming
            self.offset = mouse + (self.offset - mouse) * factor
            self.zoom *= factor
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.dragging = True
            self.press_position = np.array(event.pos)
            return True

        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False
            if self.press_position is None:
                return True
            moved = np.linalg.norm(np.array(event.pos) - self.press_position)
            if moved < CLICK_DISTANCE:
                legend = self.legend_rect()
                if legend and legend.collidepoint(event.pos):
                    self.legend_click(event.pos)
                elif self.help_button().collidepoint(event.pos):
                    self.show_help = not self.show_help
                elif self.shuffle_button().collidepoint(event.pos):
                    self.shuffle_requested = True
                else:
                    # A click: select the point under the mouse, or clear the selection
                    self.selected = self.hovered()
                    if self.search_active and self.selected is not None:
                        self.search_active = False
            return True

        if event.type == pygame.MOUSEMOTION and self.dragging:
            self.auto_fit = False
            self.offset = self.offset + np.array(event.rel)
            return True

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_f:
                self.auto_fit = True
                return True
            if event.key == pygame.K_F11:
                self.toggle_fullscreen()
                return True
            if event.key == pygame.K_h:
                self.show_help = not self.show_help
                return True
            if event.key == pygame.K_x:
                self.shuffle_requested = True
                return True
            if event.key == pygame.K_l:
                self.show_legend = not self.show_legend
                return True
            if event.key == pygame.K_RETURN:
                self.search_active = True
                self.search_text = ""
                self.search_index = 0
                return True

        return False

    def handle_search_event(self, event):
        """Typing into the search field. Up/Down step through the matches, Enter selects."""
        if event.type == pygame.TEXTINPUT:
            self.search_text += event.text
            self.search_index = 0
            return True

        matches = self.matches()
        if event.key == pygame.K_BACKSPACE:
            self.search_text = self.search_text[:-1]
            self.search_index = 0
        elif event.key in (pygame.K_DOWN, pygame.K_TAB) and matches:
            self.search_index = (self.search_index + 1) % len(matches)
        elif event.key == pygame.K_UP and matches:
            self.search_index = (self.search_index - 1) % len(matches)
        elif event.key == pygame.K_RETURN:
            if matches:
                self.selected = matches[self.search_index]
            self.search_active = False
        elif event.key == pygame.K_ESCAPE:
            self.search_active = False
        return True

    def matches(self):
        """Indices of all characters whose name contains the search text, best first:
        exact name, then names starting with the text, then a word starting with it."""
        text = self.search_text.lower().strip()
        if not text:
            return []

        def rank(index):
            name = self.lower_names[index]
            if name == text:
                return 0
            if name.startswith(text):
                return 1
            if (" " + text) in (" " + name):
                return 2
            return 3

        found = [i for i, name in enumerate(self.lower_names) if text in name]
        return sorted(found, key=lambda i: (rank(i), self.lower_names[i]))

    def current_match(self, matches):
        """The match the arrow keys point at, or None."""
        if not matches:
            return None
        return matches[min(self.search_index, len(matches) - 1)]

    def hovered(self):
        """Index of the point under the mouse, or None."""
        if self.screen_positions is None:
            return None
        mouse = np.array(pygame.mouse.get_pos())
        distances = np.linalg.norm(self.screen_positions - mouse, axis=1)
        index = int(np.argmin(distances))
        reach = max(HOVER_DISTANCE, self.point_radius)  # big points can be hit anywhere
        return index if distances[index] <= reach else None

    # --- Drawing ---

    def draw_point(self, x, y, radius, color):
        """A smooth, filled circle."""
        gfxdraw.filled_circle(self.screen, x, y, radius, color)
        gfxdraw.aacircle(self.screen, x, y, radius, color)

    def draw_ring(self, x, y, radius, color):
        """A smooth ring around a point, drawn twice for a thicker line."""
        gfxdraw.aacircle(self.screen, x, y, radius, color)
        gfxdraw.aacircle(self.screen, x, y, radius + 1, color)

    def draw_label(self, index, x, y, mode):
        """The name in large letters, and the value of the current mode below it."""
        name = self.big_font.render(self.names[index], True, TEXT_COLOR)
        detail_text = describe(self.characters[index], mode)
        detail = self.font.render(detail_text, True, DETAIL_COLOR) if detail_text else None

        width = max(name.get_width(), detail.get_width() if detail else 0)
        height = name.get_height() + (detail.get_height() if detail else 0)
        offset = self.point_radius + 8
        box = pygame.Rect(int(x) + offset, int(y) - 12, width, height).inflate(10, 6)

        pygame.draw.rect(self.screen, LABEL_BACKGROUND, box)
        self.screen.blit(name, (box.x + 5, box.y + 3))
        if detail:
            self.screen.blit(detail, (box.x + 5, box.y + 3 + name.get_height()))

    def draw_bands(self, partners):
        """Lines from the selected character to its strongest partners, thicker = stronger."""
        x0, y0 = self.screen_positions[self.selected]
        for partner, value in partners:
            x, y = self.screen_positions[partner]
            width = 1 + int(value * 4)
            pygame.draw.line(self.screen, BAND_COLOR, (int(x0), int(y0)), (int(x), int(y)), width)

    def draw_partner_names(self, partners):
        """Small names with similarity next to the partners of the selected character."""
        offset = self.point_radius + 4
        for partner, value in partners:
            x, y = self.screen_positions[partner]
            text = f"{self.names[partner]} {value:.2f}"
            label = self.small_font.render(text, True, TEXT_COLOR)
            self.screen.blit(label, (int(x) + offset, int(y) - 6))

    def draw_legend(self):
        """The values of the current mode with their counts, filterable, scrollable, clickable."""
        rect = self.legend_rect()
        if rect is None:
            return

        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        panel.fill(LEGEND_BACKGROUND)
        items = self.filtered_legend()

        if self.is_tree_legend():
            title = f"{len(self.legend_items)} values (+ opens, name highlights)"
        else:
            title = f"{len(items)} of {len(self.legend_items)} values (click to highlight)"
        panel.blit(self.small_font.render(title, True, DIM_TEXT_COLOR), (10, 5))

        # Filter line
        y = 5 + LEGEND_ROW
        if self.legend_search_active:
            pygame.draw.rect(panel, FILTER_BACKGROUND, (0, y - 1, rect.width, LEGEND_ROW))
            text, color = f"Filter: {self.legend_filter}_", MATCH_COLOR
        elif self.legend_filter:
            text, color = f"Filter: {self.legend_filter}", MATCH_COLOR
        else:
            text, color = "Filter: click and type", DIM_TEXT_COLOR
        panel.blit(self.small_font.render(text, True, color), (10, y))

        visible = items[self.legend_scroll:self.legend_scroll + self.legend_visible_rows()]
        tree = self.is_tree_legend()
        for row, (key, count) in enumerate(visible):
            y = 5 + (row + LEGEND_HEADER_ROWS) * LEGEND_ROW
            if key == self.legend_selected:
                pygame.draw.rect(panel, LEGEND_SELECTED_BACKGROUND, (0, y - 1, rect.width, LEGEND_ROW))
            label = legend_label(key)
            x = 10
            if tree and isinstance(key, tuple):
                x += (len(key) - 1) * LEGEND_INDENT
                if key in self.legend_children:
                    opened = key in self.legend_expanded or bool(self.legend_filter.strip())
                    sign = self.small_font.render("-" if opened else "+", True, DIM_TEXT_COLOR)
                    panel.blit(sign, (x, y))
                x += LEGEND_ARROW_WIDTH
            limit = MAX_LEGEND_LABEL - (x - 10) // 7  # deeper levels have less room
            text = label if len(label) <= limit else label[:limit - 3] + "..."
            color = DIM_TEXT_COLOR if key == NO_DATA else TEXT_COLOR
            panel.blit(self.small_font.render(text, True, color), (x, y))
            number = self.small_font.render(str(count), True, DIM_TEXT_COLOR)
            panel.blit(number, (rect.width - number.get_width() - 10, y))

        # A hint that there is more to scroll
        if self.legend_scroll + len(visible) < len(items):
            more = self.small_font.render("scroll for more", True, DIM_TEXT_COLOR)
            panel.blit(more, (rect.width - more.get_width() - 10, 5 + LEGEND_ROW))

        self.screen.blit(panel, rect.topleft)

    def draw_search(self, matches, current):
        """The search line at the bottom and a list of matches above it, current one marked."""
        position = matches.index(current) + 1 if current is not None else 0
        text = (
            f"Search: {self.search_text}_   ({position}/{len(matches)}, "
            "Up/Down: switch, Enter: select, Esc: close)"
        )
        self.screen.blit(self.big_font.render(text, True, SEARCH_COLOR), (10, self.height - 40))

        if not matches:
            return

        # Show a window of the list around the current match
        index = matches.index(current)
        first = max(0, min(index - MAX_SEARCH_LIST // 2, len(matches) - MAX_SEARCH_LIST))
        shown = matches[first:first + MAX_SEARCH_LIST]

        line_height = 20
        panel = pygame.Surface((360, 10 + line_height * len(shown)), pygame.SRCALPHA)
        panel.fill(SEARCH_LIST_BACKGROUND)
        for row, match in enumerate(shown):
            y = 5 + row * line_height
            if match == current:
                pygame.draw.rect(panel, SEARCH_CURRENT_BACKGROUND, (0, y - 1, 360, line_height))
            panel.blit(self.font.render(self.names[match], True, SEARCH_COLOR), (10, y))
        self.screen.blit(panel, (10, self.height - 50 - panel.get_height()))

    def draw_help(self):
        """The shuffle and help buttons, and a small list of controls on the right side if open."""
        shuffle = self.shuffle_button()
        pygame.draw.rect(self.screen, BUTTON_COLOR, shuffle, border_radius=6)
        label = self.font.render("Shuffle (X)", True, TEXT_COLOR)
        self.screen.blit(label, label.get_rect(center=shuffle.center))

        button = self.help_button()
        pygame.draw.rect(self.screen, BUTTON_COLOR, button, border_radius=6)
        label = self.font.render("? Help (H)", True, TEXT_COLOR)
        self.screen.blit(label, label.get_rect(center=button.center))

        if not self.show_help:
            return

        line_height = 18
        width = 290
        panel = pygame.Surface((width, 16 + line_height * len(HELP_LINES)), pygame.SRCALPHA)
        panel.fill(HELP_BACKGROUND)
        for i, (keys, action) in enumerate(HELP_LINES):
            y = 8 + i * line_height
            panel.blit(self.small_font.render(keys, True, MATCH_COLOR), (10, y))
            panel.blit(self.small_font.render(action, True, TEXT_COLOR), (110, y))

        # Right edge, just below the help button
        self.screen.blit(panel, (self.width - width - 10, button.bottom + 8))

    def draw(self, positions, mode, fps, settings, partners, temperatures):
        """Draw all points, highlights, labels and information."""
        self.update_legend(mode)
        if self.auto_fit:
            self.fit(positions)

        self.screen.fill(BACKGROUND)
        self.screen_positions = self.to_screen(positions)

        # Points grow and shrink with the zoom, sized by the minimum distance
        radius = settings["min_distance"] * POINT_SIZE_SHARE * self.zoom
        self.point_radius = max(MIN_POINT_RADIUS, int(radius))

        # Bands of the selected character, below the points
        if self.selected is not None:
            self.draw_bands(partners)

        r = self.point_radius
        width, height = self.width, self.height
        for (x, y), color in zip(self.screen_positions, self.colors):
            if -r <= x < width + r and -r <= y < height + r:
                self.draw_point(int(x), int(y), r, color)

        # Legend value: turquoise rings around everyone with that value
        if self.legend_selected is not None:
            for index in self.legend_members.get(self.legend_selected, []):
                x, y = self.screen_positions[index]
                self.draw_ring(int(x), int(y), r + RING_GAP, LEGEND_COLOR)

        # Search matches: white rings, the current one thicker and with its name
        matches = self.matches() if self.search_active else []
        current = self.current_match(matches)
        for index in matches:
            x, y = self.screen_positions[index]
            self.draw_ring(int(x), int(y), r + RING_GAP, SEARCH_COLOR)
        if current is not None:
            x, y = self.screen_positions[current]
            self.draw_ring(int(x), int(y), r + RING_GAP + 3, SEARCH_COLOR)
            self.draw_ring(int(x), int(y), r + RING_GAP + 5, SEARCH_COLOR)
            self.draw_label(current, x, y, mode)

        # Selected character: white ring, its partners' names and a label that stays
        if self.selected is not None:
            self.draw_partner_names(partners)
            x, y = self.screen_positions[self.selected]
            self.draw_ring(int(x), int(y), r + RING_GAP + 2, SELECTED_COLOR)
            self.draw_label(self.selected, x, y, mode)

        # Hovered character: label while the mouse is over it
        index = self.hovered()
        if index is not None and index != self.selected:
            x, y = self.screen_positions[index]
            self.draw_label(index, x, y, mode)

        heat = f"heat {temperatures.mean():.1f} (max {temperatures.max():.1f})"
        info = f"Mode: {mode}   {fps:.0f} fps   {heat}"
        self.screen.blit(self.font.render(info, True, TEXT_COLOR), (10, 10))
        tuning = (
            f"attraction {settings['attraction']:.4f}   "
            f"repulsion {settings['repulsion']:.1f}   "
            f"contrast {settings['contrast']:.1f}   "
            f"min distance {settings['min_distance']:.1f}   "
            f"gravity {settings['gravity']:.3f}   "
            f"balance {settings['repulsion_balance']:.1f}   "
            f"groups {settings['group_balance']:.1f}   "
            f"top {settings['top_pull']:.2f}"
        )
        self.screen.blit(self.font.render(tuning, True, TEXT_COLOR), (10, 32))

        self.draw_legend()

        if self.search_active:
            self.draw_search(matches, current)

        self.draw_help()
        pygame.display.flip()