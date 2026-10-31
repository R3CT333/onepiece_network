"""List all values of a field with their counts, to find what can be merged.

Usage: python list_values.py affiliations occupations ...
Writes data/values_<field>.txt with three parts:
  1. every value with its count (and its sub-groups), sorted alphabetically
  2. values that look the same when simplified (case, punctuation, 'the')
  3. words that appear in several values, e.g. all values containing 'Marine'
"""
import re
import sys
from collections import Counter, defaultdict

from cleaner import CLEAN_FILE
from scraper import load_json

MIN_WORD_VALUES = 3  # a word is listed in part 3 if at least this many values contain it
IGNORED_WORDS = {"the", "of", "and", "a", "an", "de", "no", "former"}


def entries_of(character, field):
    """The entries of a field as (name, sub) pairs, for list fields and plain values."""
    value = character.get(field)
    if not value:
        return []
    if isinstance(value, list):
        result = []
        for entry in value:
            if isinstance(entry, dict):
                result.append((entry["name"], entry.get("sub")))
            else:
                result.append((str(entry), None))
        return result
    return [(str(value), None)]


def simplified(name):
    """'The Marines!' -> 'marine': for finding values that only differ in spelling.
    A trailing s is cut off, so singular and plural look the same."""
    text = re.sub(r"[^a-z0-9 ]", "", name.lower())
    words = [word for word in text.split() if word != "the"]
    return " ".join(word[:-1] if len(word) > 3 and word.endswith("s") else word for word in words)


def main():
    characters = load_json(CLEAN_FILE, [])
    for field in sys.argv[1:] or ["affiliations"]:
        write_values(characters, field)


def write_values(characters, field):
    """Write data/values_<field>.txt for one field."""
    counts = Counter()  # name -> number of characters
    sub_counts = defaultdict(Counter)  # name -> sub -> number of characters
    for character in characters:
        seen = set()
        for name, sub in entries_of(character, field):
            if name not in seen:
                counts[name] += 1
                seen.add(name)
            if sub:
                sub_counts[name][sub] += 1

    lines = [f"{field}: {len(counts)} values, {sum(1 for c in counts.values() if c == 1)} with only one character", ""]

    lines.append("=== 1. All values (count) ===")
    for name in sorted(counts, key=str.lower):
        lines.append(f"{counts[name]:5}  {name}")
        for sub, count in sorted(sub_counts[name].items(), key=lambda item: -item[1]):
            lines.append(f"{'':9}{count:4}  > {sub}")

    lines += ["", "=== 2. Same when simplified ==="]
    by_simple = defaultdict(list)
    for name in counts:
        by_simple[simplified(name)].append(name)
    for names in by_simple.values():
        if len(names) > 1:
            lines.append("  |  ".join(f"{name} ({counts[name]})" for name in names))

    lines += ["", f"=== 3. Words in at least {MIN_WORD_VALUES} values ==="]
    by_word = defaultdict(list)
    for name in counts:
        for word in set(simplified(name).split()) - IGNORED_WORDS:
            by_word[word].append(name)
    for word, names in sorted(by_word.items(), key=lambda item: -len(item[1])):
        if len(names) >= MIN_WORD_VALUES:
            listed = ", ".join(f"{name} ({counts[name]})" for name in sorted(names, key=lambda n: -counts[n]))
            lines.append(f"{word} [{len(names)}]: {listed}")

    path = f"data/values_{field}.txt"
    with open(path, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    print(f"Wrote {path}: {len(counts)} values")


if __name__ == "__main__":
    main()