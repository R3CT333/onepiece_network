"""List all places of origin and residences, to build a tree of which place lies in which.

Usage: python list_places.py
Writes data/places.txt with three parts:
  1. every place with its number of characters and all paths it appears in
  2. places that never appear below a top-level place (no region known yet)
  3. places only non-canon characters name: probably non-canon places themselves
"""
from collections import Counter, defaultdict

from cleaner import CLEAN_FILE, PLACE_FIELDS, REGIONS
from scraper import load_json

OUTPUT_FILE = "data/places.txt"


def parts_of(entry):
    """'Grand Line (Wano Country, Flower Capital)' -> ['Grand Line', 'Wano Country', 'Flower Capital']."""
    return [entry["name"]] + [part.strip() for part in (entry["sub"] or "").split(",") if part.strip()]


def main():
    characters = load_json(CLEAN_FILE, [])

    counts = Counter()  # place -> number of characters naming it
    canon_counts = Counter()  # place -> number of canon characters naming it
    paths = defaultdict(Counter)  # place -> path text -> how often
    with_region = set()  # places that appear below a top-level place at least once

    for character in characters:
        seen = set()
        for field in PLACE_FIELDS:
            for entry in character[field] or []:
                parts = parts_of(entry)
                path = " > ".join(parts)
                for part in parts:
                    if part not in seen:
                        counts[part] += 1
                        if character["canon"]:
                            canon_counts[part] += 1
                        seen.add(part)
                    paths[part][path] += 1
                    if entry["name"] in REGIONS and part != entry["name"]:
                        with_region.add(part)

    missing = [p for p in counts if p not in with_region and p not in REGIONS]
    lines = [f"{len(counts)} places, {len(missing)} without region", ""]

    lines.append("=== 1. All places (characters) and their paths ===")
    for place in sorted(counts, key=str.lower):
        marker = "" if place in with_region or place in REGIONS else "   [no region]"
        if canon_counts[place] == 0:
            marker += "   [non-canon only]"
        lines.append(f"{counts[place]:5}  {place}  (canon {canon_counts[place]}){marker}")
        for path, count in paths[place].most_common():
            lines.append(f"{'':9}{count:4}  {path}")

    lines += ["", "=== 2. Places without region (characters) ==="]
    for place in sorted(missing, key=lambda p: -counts[p]):
        lines.append(f"{counts[place]:5}  {place}")

    lines += ["", "=== 3. Places only non-canon characters name (characters) ==="]
    for place in sorted(counts, key=lambda p: -counts[p]):
        if canon_counts[place] == 0:
            lines.append(f"{counts[place]:5}  {place}")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    print(f"Wrote {OUTPUT_FILE}: {len(counts)} places, {len(missing)} without region")


if __name__ == "__main__":
    main()