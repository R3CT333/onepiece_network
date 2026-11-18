# One Piece Network

Status: work in progress. Features and data are still being added.

A project that shows about 2,500 One Piece characters as a network. Characters
that are similar to each other (crew, home island, race, fighting style, the arcs they
appear in ...) pull together; everyone else pushes apart. The result is a map where
groups of related characters form islands.

All data comes from the [One Piece Wiki](https://onepiece.fandom.com).

## Quick start

```
python -m venv .venv
.venv\Scripts\activate            (Windows)
pip install -r requirements.txt
python similarity.py              (builds the graph)
python main.py
```

The cleaned character data (`data/characters.json`) is part of the repo, so no scraping
is needed to run the program. Only the graph has to be built once.

## How it works

| Step | File | Output |
|---|---|---|
| 1. Download character lists, infoboxes, categories and full pages from the wiki | `scraper.py` | `data/*_raw.json`, `data/pages/` |
| 2. Read relationships (family, allies, enemies) from the pages | `relationships.py` | `data/relationships_raw.json` |
| 3. Read the arcs, movies and specials each character appears in | `history.py` | `data/history_raw.json` |
| 4. Clean and merge everything into one file | `cleaner.py` | `data/characters.json` |
| 5. Compute similarities and keep the strongest bands per character | `similarity.py` | `data/similarity_graph.npz` |
| 6. Simulate and draw the network | `main.py` (start), `simulation.py` (forces), `renderer.py` (drawing, legend, controls) | window |

Helper data used by the cleaner:

- `arcs.py`: all arcs and sagas with their chapters, volumes and episodes, plus which
  chapters are in which volume
- `places.py`: a tree of places (sea > island > town)
- `groups.py`: a tree of affiliations and occupations (World Government > Marines ...)

To rebuild only some modes: `python similarity.py origin residences`

## Modes

**Overall** combines all features with different weights. Every feature can also be
viewed on its own, for example:

- Story: debut chapter, episode, arc and saga, year, appearances (arcs and movies)
- Places: origin, residences
- Groups: affiliations, occupations
- Body and person: race, gender, age, height, blood type, birthday
- Strength: bounty, haki, devil fruit, fighting styles, named blades
- Other: canon / non-canon, status, cover stories, voice actors, live action

Tree-like features (places, groups, races ...) have a legend that can be expanded with
`+` / `-`.

## Controls

| Key | Action |
|---|---|
| Left / Right | switch mode |
| Mouse wheel / Drag | zoom / move the view |
| F / F11 | fit into window / fullscreen |
| Click point | select, show its bands |
| Click legend | highlight everyone with that value |
| Enter, Up / Down | search, step through matches |
| L / H | show / hide legend / help |
| Q/A, W/S, E/D, T/G, U/J, I/K, O/P, N/M | forces up / down (see help in the program) |
| R | reheat, let points move again |
| X | shuffle all points and sort anew |
| Esc | close search / quit |

## Tech

- Simulation: force-directed layout with spring bands, repulsion and group pulls,
  compiled with numba (repulsion runs on all CPU cores)
- Graph building runs in parallel with `multiprocessing`
- Drawing with pygame
