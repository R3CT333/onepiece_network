"""Story arcs of One Piece with their chapters, volumes and episodes.

Each range is a (start, end) pair. An end of None means the arc is still running.
Types: 'main' (manga and anime), 'filler' (anime only), 'special' (single anime
episodes) and 'cover' (cover page stories that run parallel to main arcs).
"""

from bisect import bisect_left

PRE_TIMESKIP = "pre-timeskip"
POST_TIMESKIP = "post-timeskip"

SAGA_PARTS = {
    "East Blue": PRE_TIMESKIP,
    "Arabasta": PRE_TIMESKIP,
    "Sky Island": PRE_TIMESKIP,
    "Water 7": PRE_TIMESKIP,
    "Thriller Bark": PRE_TIMESKIP,
    "Summit War": PRE_TIMESKIP,
    "Fish-Man Island": POST_TIMESKIP,
    "Dressrosa": POST_TIMESKIP,
    "Whole Cake Island": POST_TIMESKIP,
    "Wano Country": POST_TIMESKIP,
    "Final": POST_TIMESKIP,
}


def arc(name, saga, arc_type, chapters=(), volumes=(), episodes=()):
    """Build one arc entry."""
    return {
        "name": name,
        "saga": saga,
        "type": arc_type,
        "chapters": list(chapters),
        "volumes": list(volumes),
        "episodes": list(episodes),
    }


ARCS = [
    # --- East Blue Saga ---
    arc("Romance Dawn", "East Blue", "main", [(1, 7)], [(1, 1)], [(1, 3)]),
    arc("Orange Town", "East Blue", "main", [(8, 21)], [(1, 3)], [(4, 8)]),
    arc("Syrup Village", "East Blue", "main", [(22, 41)], [(3, 5)], [(9, 18)]),
    arc("Baratie", "East Blue", "main", [(42, 68)], [(5, 8)], [(19, 30)]),
    arc("Arlong Park", "East Blue", "main", [(69, 95)], [(8, 11)], [(31, 44)]),
    arc("Loguetown", "East Blue", "main", [(96, 100)], [(11, 12)], [(45, 45), (48, 53)]),
    arc("Warship Island", "East Blue", "filler", episodes=[(54, 61)]),
    # --- Arabasta Saga ---
    arc("Reverse Mountain", "Arabasta", "main", [(101, 105)], [(12, 12)], [(62, 63)]),
    arc("Whisky Peak", "Arabasta", "main", [(106, 114)], [(12, 13)], [(64, 67)]),
    arc("Little Garden", "Arabasta", "main", [(115, 129)], [(13, 15)], [(70, 77)]),
    arc("Drum Island", "Arabasta", "main", [(130, 154)], [(15, 17)], [(78, 91)]),
    arc("Arabasta", "Arabasta", "main", [(155, 217)], [(17, 24)], [(92, 130)]),
    arc("Post-Arabasta", "Arabasta", "filler", episodes=[(131, 135)]),
    # --- Sky Island Saga ---
    arc("Goat Island", "Sky Island", "filler", episodes=[(136, 138)]),
    arc("Ruluka Island", "Sky Island", "filler", episodes=[(139, 143)]),
    arc("Jaya", "Sky Island", "main", [(218, 236)], [(24, 25)], [(144, 152)]),
    arc("Skypiea", "Sky Island", "main", [(237, 302)], [(26, 32)], [(153, 195)]),
    arc("G-8", "Sky Island", "filler", episodes=[(196, 206)]),
    # --- Water 7 Saga ---
    arc("Long Ring Long Land", "Water 7", "main", [(303, 321)], [(32, 34)], [(207, 219)]),
    arc("Ocean's Dream", "Water 7", "filler", episodes=[(220, 224)]),
    arc("Foxy's Return", "Water 7", "filler", episodes=[(225, 228)]),
    arc("Water 7", "Water 7", "main", [(322, 374)], [(34, 39)], [(229, 263)]),
    arc("Enies Lobby", "Water 7", "main", [(375, 430)], [(39, 44)],
        [(264, 290), (293, 302), (304, 312)]),
    arc("Boss Luffy Historical Special", "Water 7", "special",
        episodes=[(291, 292), (303, 303), (406, 407)]),
    arc("Post-Enies Lobby", "Water 7", "main", [(431, 441)], [(45, 46)], [(313, 325)]),
    # --- Thriller Bark Saga ---
    arc("Ice Hunter", "Thriller Bark", "filler", episodes=[(326, 335)]),
    arc("Chopper Man Special", "Thriller Bark", "special", episodes=[(336, 336)]),
    arc("Thriller Bark", "Thriller Bark", "main", [(442, 489)], [(46, 50)], [(337, 381)]),
    arc("Spa Island", "Thriller Bark", "filler", episodes=[(382, 384)]),
    # --- Summit War Saga ---
    arc("Sabaody Archipelago", "Summit War", "main", [(490, 513)], [(50, 53)], [(385, 405)]),
    arc("Amazon Lily", "Summit War", "main", [(514, 524)], [(53, 54)], [(408, 417)]),
    arc("Impel Down", "Summit War", "main", [(525, 549)], [(54, 56)],
        [(422, 425), (430, 452)]),
    arc("Little East Blue", "Summit War", "filler", episodes=[(426, 429)]),
    arc("Marineford", "Summit War", "main", [(550, 580)], [(56, 59)], [(457, 489)]),
    arc("Post-War", "Summit War", "main", [(581, 597)], [(59, 61)],
        [(490, 491), (493, 516)]),
    arc("Toriko Crossover (Summit War)", "Summit War", "special", episodes=[(492, 492)]),
    # Chapter 0 and Episode 0: the specials around the movie Strong World (late 2009)
    arc("Strong World (Chapter 0)", "Summit War", "special", [(0, 0)], episodes=[(0, 0)]),
    # --- Fish-Man Island Saga ---
    arc("Return to Sabaody", "Fish-Man Island", "main", [(598, 602)], [(61, 61)], [(517, 522)]),
    arc("Fish-Man Island", "Fish-Man Island", "main", [(603, 653)], [(61, 66)],
        [(523, 541), (543, 574)]),
    arc("Toriko Crossover (Fish-Man Island)", "Fish-Man Island", "special",
        episodes=[(542, 542)]),
    # --- Dressrosa Saga ---
    arc("Z's Ambition", "Dressrosa", "filler", episodes=[(575, 578)]),
    arc("Punk Hazard", "Dressrosa", "main", [(654, 699)], [(66, 70)],
        [(579, 589), (591, 625)]),
    arc("Toriko & Dragon Ball Crossover", "Dressrosa", "special", episodes=[(590, 590)]),
    arc("Caesar Retrieval", "Dressrosa", "filler", episodes=[(626, 628)]),
    arc("Dressrosa", "Dressrosa", "main", [(700, 801)], [(70, 80)], [(629, 746)]),
    # --- Whole Cake Island Saga ---
    arc("Silver Mine", "Whole Cake Island", "filler", episodes=[(747, 750)]),
    arc("Zou", "Whole Cake Island", "main", [(802, 824)], [(80, 82)], [(751, 779)]),
    arc("Marine Rookie", "Whole Cake Island", "filler", episodes=[(780, 782)]),
    arc("Whole Cake Island", "Whole Cake Island", "main", [(825, 902)], [(82, 90)], [(783, 877)]),
    arc("Levely", "Whole Cake Island", "main", [(903, 908)], [(90, 90)], [(878, 889)]),
    # --- Wano Country Saga ---
    arc("Wano Country", "Wano Country", "main", [(909, 1057)], [(90, 105)],
        [(890, 894), (897, 906), (908, 1028), (1031, 1085)]),
    arc("Cidre Guild", "Wano Country", "filler", episodes=[(895, 896)]),
    arc("Romance Dawn Special", "Wano Country", "special", episodes=[(907, 907)]),
    arc("Uta's Past", "Wano Country", "filler", episodes=[(1029, 1030)]),
    # --- Final Saga ---
    arc("Egghead", "Final", "main", [(1058, 1125)], [(105, 111)], [(1086, 1155)]),
    arc("Elbaph", "Final", "main", [(1126, None)], [(111, None)], [(1156, None)]),
    # --- Cover stories (saga is filled in automatically below) ---
    arc("Buggy's Crew Adventure Chronicles", None, "cover", [(35, 75)], [(4, 9)], [(46, 47)]),
    arc("Diary of Koby-Meppo", None, "cover", [(83, 119)], [(10, 14)], [(68, 69)]),
    arc("Jango's Dance Paradise", None, "cover", [(126, 172)]),
    arc("Hatchan's Sea-Floor Stroll", None, "cover", [(182, 228)]),
    arc("Wapol's Omnivorous Hurrah", None, "cover", [(236, 262)], episodes=[(778, 778)]),
    arc("Ace's Great Blackbeard Search", None, "cover", [(272, 305)]),
    arc("Gedatsu's Accidental Blue-Sea Life", None, "cover", [(314, 348)]),
    arc('Miss Goldenweek\'s "Operation: Meet Baroque Works"', None, "cover", [(359, 413)]),
    arc("Enel's Great Space Operations", None, "cover", [(428, 474)]),
    arc("CP9's Independent Report", None, "cover", [(491, 528)]),
    arc("Straw Hat's Separation Serial", None, "cover", [(543, 560)], [(56, 57)],
        [(418, 421), (453, 456)]),
    arc("From the Decks of the World", None, "cover", [(613, 668)]),
    arc("Caribou's Kehihihihi in the New World", None, "cover", [(674, 731)],
        episodes=[(921, 921)]),
    arc("Solo Journey of Jinbe, Knight of the Sea", None, "cover", [(751, 785)]),
    arc("From the Decks of the World: The 500,000,000 Man Arc", None, "cover", [(805, 838)]),
    arc("The Stories of the Self-Proclaimed Straw Hat Grand Fleet", None, "cover",
        [(864, 919)], episodes=[(885, 885), (1081, 1081)]),
    arc('"Gang" Bege\'s Oh My Family', None, "cover", [(948, 994)]),
    arc("Germa 66's Ahh... An Emotionless Excursion", None, "cover", [(1035, 1078)],
        episodes=[(1093, 1093), (1114, 1114)]),
    arc("Oni Child Yamato's Golden Harvest Surrogate Pilgrimage", None, "cover",
        [(1109, 1162)]),
]


# --- Volumes ---

# The last chapter of every volume, in order: volume 1 ends with chapter 8, volume 2
# with chapter 17 ... Add a number when a new volume comes out.
VOLUME_ENDS = [
    8, 17, 26, 35, 44, 53, 62, 71, 81, 90,                          # 1-10
    99, 108, 117, 126, 136, 145, 155, 166, 176, 186,                # 11-20
    195, 205, 216, 226, 236, 246, 255, 264, 275, 285,               # 21-30
    295, 305, 316, 327, 336, 346, 357, 367, 377, 388,               # 31-40
    399, 409, 419, 430, 440, 449, 459, 470, 481, 491,               # 41-50
    502, 512, 522, 532, 541, 551, 562, 573, 584, 594,               # 51-60
    603, 614, 626, 636, 646, 656, 667, 678, 690, 700,               # 61-70
    711, 721, 731, 742, 752, 763, 775, 785, 795, 806,               # 71-80
    816, 827, 838, 848, 858, 869, 879, 889, 900, 910,               # 81-90
    921, 931, 942, 953, 964, 974, 984, 994, 1004, 1015,             # 91-100
    1025, 1035, 1046, 1055, 1065, 1076, 1088, 1100, 1110, 1121,     # 101-110
    1133, 1144, 1155, 1166, 1179,                                   # 111-115
]


def volume_of(chapter):
    """The volume a chapter is in, or None for chapter 0. Chapters after the last volume
    belong to the next one, which is not out yet."""
    if chapter is None or chapter < 1:
        return None
    return bisect_left(VOLUME_ENDS, chapter) + 1


def in_ranges(number, ranges):
    """True if number lies in one of the (start, end) ranges."""
    return any(
        start <= number and (end is None or number <= end) for start, end in ranges
    )


def find_arc(number, key, types):
    """The first arc of one of the given types whose chapters/episodes contain number."""
    for entry in ARCS:
        if entry["type"] in types and in_ranges(number, entry[key]):
            return entry
    return None


def fill_cover_sagas():
    """A cover story belongs to the saga of the main arc where its first chapter lies."""
    for entry in ARCS:
        if entry["type"] == "cover" and entry["saga"] is None:
            first_chapter = entry["chapters"][0][0]
            entry["saga"] = find_arc(first_chapter, "chapters", ["main"])["saga"]


fill_cover_sagas()