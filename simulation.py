import numpy as np
from numba import njit, prange

from similarity import GRAPH_FILE

# --- Settings: forces (start values, can be changed while running) ---

DEFAULT_SETTINGS = {
    "attraction": 0.03,  # bands pull similar points together
    "repulsion": 50.0,  # every point pushes every other point away
    "contrast": 3.0,  # band strength = similarity ** contrast, so strong bands dominate
    "min_distance": 15.0,  # points never get closer than this
    "gravity": 0.035,  # pull towards the centre, keeps islands from drifting apart
    "repulsion_balance": 0.5,  # 0: similar points repel like any others, 1: bands cancel repulsion
    "group_balance": 0.5,  # 0: big groups pull harder, 1: every point pulls equally hard
    "top_pull": 0.2,  # pull to the centre of the top group (sea, World Government ...), share of the band pull
}

# --- Settings: movement ---

COLLISION = 0.5  # strength of the extra push for overlapping points
OVERLAP_ITERATIONS = 2  # how often per step overlapping points are pushed apart directly
DAMPING = 0.8  # share of the speed kept after each step
START_TEMPERATURE = 50.0  # max distance a point may move per step when the program starts
MODE_SWITCH_TEMPERATURE = 30.0  # after switching modes: enough to travel, not enough to explode
REHEAT_TEMPERATURE = 10.0  # temperature after a setting was changed
MIN_TEMPERATURE = 0.02  # almost frozen once a point has arrived
COOLING = 0.995  # cooling of points that move freely, i.e. have arrived
TRAVEL_COOLING = 0.999  # cooling of points that still want to move faster: they keep travelling
START_RADIUS = 1000.0  # points start randomly inside this circle
NO_DATA_ANCHOR = 2500.0  # in single modes, characters without data gather this far to the right


@njit(fastmath=True, cache=True, parallel=True)
def repulsion_forces(positions, strength, min_distance, collision):
    """Every pair pushes apart, the stronger the closer they are, and overlapping points
    push apart even more. Compiled to machine code and spread over all CPU cores:
    every core computes the forces on its own share of the points."""
    n = positions.shape[0]
    forces = np.zeros_like(positions)
    min_squared = min_distance * min_distance
    for i in prange(n):
        xi = positions[i, 0]
        yi = positions[i, 1]
        fx = 0.0
        fy = 0.0
        for j in range(n):
            if i == j:
                continue
            dx = xi - positions[j, 0]
            dy = yi - positions[j, 1]
            distance_squared = dx * dx + dy * dy
            push = strength / (distance_squared + 1.0)  # +1 avoids dividing by zero

            # Too close: an extra push that grows with the overlap
            if distance_squared < min_squared:
                distance = np.sqrt(distance_squared) + 0.01
                push += collision * (min_distance - distance) / distance

            fx += push * dx
            fy += push * dy
        forces[i, 0] = fx
        forces[i, 1] = fy
    return forces


@njit(fastmath=True, cache=True)
def resolve_overlaps(positions, min_distance):
    """Move every pair that is too close directly apart, half of the overlap each.

    Only neighbours can overlap, so the points are sorted into a grid of cells as big
    as the minimum distance, and each point only checks its own and the 8 cells around."""
    n = positions.shape[0]
    cx = np.floor(positions[:, 0] / min_distance).astype(np.int64)
    cy = np.floor(positions[:, 1] / min_distance).astype(np.int64)
    cx = cx - cx.min() + 1  # +1 keeps the neighbour cells of the edge inside the grid
    cy = cy - cy.min() + 1
    columns = cy.max() + 3
    keys = cx * columns + cy
    order = np.argsort(keys)
    sorted_keys = keys[order]

    min_squared = min_distance * min_distance
    for i in range(n):
        for ox in range(-1, 2):
            # The three cells of a column (cy - 1, cy, cy + 1) have consecutive keys,
            # so one range search finds all of them at once
            key = (cx[i] + ox) * columns + cy[i]
            start = np.searchsorted(sorted_keys, key - 1)
            end = np.searchsorted(sorted_keys, key + 2)
            for k in range(start, end):
                j = order[k]
                if j <= i:
                    continue
                dx = positions[i, 0] - positions[j, 0]
                dy = positions[i, 1] - positions[j, 1]
                distance_squared = dx * dx + dy * dy
                if distance_squared < min_squared:
                    distance = np.sqrt(distance_squared) + 1e-6
                    shift = 0.5 * (min_distance - distance) / distance
                    positions[i, 0] += dx * shift
                    positions[i, 1] += dy * shift
                    positions[j, 0] -= dx * shift
                    positions[j, 1] -= dy * shift


@njit(fastmath=True, cache=True)
def band_forces(positions, rows, cols, values, attraction, balance_strength):
    """Every band pulls its two points together, in one loop over all bands.
    Compiled to machine code: much faster than NumPy's big temporary arrays."""
    forces = np.zeros_like(positions)
    for k in range(rows.shape[0]):
        i = rows[k]
        j = cols[k]
        dx = positions[j, 0] - positions[i, 0]
        dy = positions[j, 1] - positions[i, 1]
        distance_squared = dx * dx + dy * dy + 1.0  # same formula as the repulsion
        pull = values[k] * (attraction + balance_strength / distance_squared)
        forces[i, 0] += pull * dx
        forces[i, 1] += pull * dy
        forces[j, 0] -= pull * dx
        forces[j, 1] -= pull * dy
    return forces


def mean_band_strength(rows, cols, values, n):
    """How strongly an average character is pulled by all its bands together."""
    totals = np.bincount(rows, weights=values, minlength=n)
    totals += np.bincount(cols, weights=values, minlength=n)
    connected = totals[totals > 0]
    return connected.mean() if len(connected) else 1.0


def band_strengths(rows, cols, raw_values, contrast, group_balance, n):
    """Band strengths from similarities. Contrast lets strong bands dominate; the group
    balance makes bands of points with few bands stronger, so small groups hold together."""
    values = raw_values ** contrast
    if group_balance > 0:
        totals = np.bincount(rows, weights=values, minlength=n)
        totals += np.bincount(cols, weights=values, minlength=n)
        totals = np.maximum(totals, 1e-9)  # avoid dividing by zero
        values = values / (totals[rows] * totals[cols]) ** (group_balance / 2)
    return values


class Simulation:
    """Moves points with repulsion, bands and gravity, without any graphics."""

    def __init__(self, graph_file=GRAPH_FILE, seed=1):
        graph = np.load(graph_file)
        self.names = [str(name) for name in graph["names"]]
        self.n = len(self.names)

        # All modes with their bands: mode -> (rows, cols, values)
        self.modes = {}
        # Single modes: which characters have no data, mode -> True/False per character
        self.missing = {}
        # Single modes: group number of every character (-1: in no group)
        self.groups = {}
        # Tree modes: memberships in top groups (seas, World Government ...),
        # mode -> (characters, top group numbers, weights)
        self.tops = {}
        for key in graph.files:
            if key.endswith("__rows"):
                mode = key.removesuffix("__rows")
                self.modes[mode] = (
                    graph[f"{mode}__rows"],
                    graph[f"{mode}__cols"],
                    graph[f"{mode}__values"],
                )
            elif key.endswith("__missing"):
                self.missing[key.removesuffix("__missing")] = graph[key]
            elif key.endswith("__groups"):
                self.groups[key.removesuffix("__groups")] = graph[key]
            elif key.endswith("__top_members"):
                mode = key.removesuffix("__top_members")
                self.tops[mode] = (
                    graph[f"{mode}__top_members"],
                    graph[f"{mode}__top_numbers"],
                    graph[f"{mode}__top_weights"],
                )

        self.settings = dict(DEFAULT_SETTINGS)

        self.rng = np.random.default_rng(seed)
        self.shuffle()

        self.set_mode("overall")
        # At the very start everything may move fast, to untangle the random cloud
        self.temperatures = np.full(self.n, START_TEMPERATURE, dtype=np.float32)

    # --- Modes and settings ---

    def set_mode(self, mode):
        """Switch the bands to another mode and heat up, so points can move to new places."""
        self.mode = mode
        self.rows, self.cols, self.raw_values = self.modes[mode]
        self.group = self.groups.get(mode)
        self.top = self.tops.get(mode)
        self.apply_contrast()

        # Gravity pulls to the centre; characters without data gather aside instead,
        # so that they do not squeeze everyone else into a thin ring around them
        self.anchors = np.zeros_like(self.positions)
        lacking = self.missing.get(mode)
        if lacking is not None:
            self.anchors[lacking, 0] = NO_DATA_ANCHOR

        self.temperatures = np.full(self.n, MODE_SWITCH_TEMPERATURE, dtype=np.float32)

    def shuffle(self):
        """Throw all points to random places inside a circle and let them sort again."""
        angles = self.rng.uniform(0, 2 * np.pi, self.n)
        radii = START_RADIUS * np.sqrt(self.rng.uniform(0, 1, self.n))
        positions = np.column_stack([radii * np.cos(angles), radii * np.sin(angles)])
        self.positions = positions.astype(np.float32)
        self.velocities = np.zeros_like(self.positions)
        # Hot like at the start, so the cloud can untangle completely
        self.temperatures = np.full(self.n, START_TEMPERATURE, dtype=np.float32)

    def reheat(self):
        """Let every point move again, e.g. when some got stuck on their way."""
        self.temperatures = np.maximum(self.temperatures, MODE_SWITCH_TEMPERATURE)

    def apply_contrast(self):
        """Band strengths of the current mode, see band_strengths.

        Every mode is scaled to the same overall strength as the overall mode, so that
        modes with many strong bands (like canon) do not collapse when switching to them.
        """
        contrast = self.settings["contrast"]
        balance = self.settings["group_balance"]
        values = band_strengths(self.rows, self.cols, self.raw_values, contrast, balance, self.n)

        reference_rows, reference_cols, reference_raw = self.modes["overall"]
        reference_values = band_strengths(
            reference_rows, reference_cols, reference_raw, contrast, balance, self.n
        )
        reference = mean_band_strength(reference_rows, reference_cols, reference_values, self.n)
        current = mean_band_strength(self.rows, self.cols, values, self.n)
        self.values = values * (reference / current)
        # A group pulls each member as hard as an average character's bands pull it
        self.group_strength = reference

    def adjust(self, name, change):
        """Change a setting while running: contrast and balances by adding, the rest by multiplying."""
        if name == "contrast":
            self.settings[name] = max(1.0, self.settings[name] + change)
        elif name in ("repulsion_balance", "group_balance"):
            self.settings[name] = min(1.0, max(0.0, self.settings[name] + change))
        else:
            self.settings[name] *= change
        if name in ("contrast", "group_balance"):
            self.apply_contrast()
        # Heat up a little, so the points can react to the change
        self.temperatures = np.maximum(self.temperatures, REHEAT_TEMPERATURE)

    def strongest_partners(self, index, count):
        """The characters with the strongest bands to index, as (partner, similarity).

        A character held only by its group shows its nearest group members instead."""
        if self.group is not None and self.group[index] >= 0:
            members = np.where(self.group == self.group[index])[0]
            members = members[members != index]
            distances = np.linalg.norm(self.positions[members] - self.positions[index], axis=1)
            nearest = members[np.argsort(distances)[:count]]
            return [(int(member), 1.0) for member in nearest]

        mask = (self.rows == index) | (self.cols == index)
        partners = np.where(self.rows[mask] == index, self.cols[mask], self.rows[mask])
        values = self.raw_values[mask]
        order = np.argsort(values)[::-1][:count]
        return [(int(partners[k]), float(values[k])) for k in order]

    # --- Forces ---

    def repulsion(self):
        """Every pair pushes apart, overlapping pairs even more."""
        return repulsion_forces(
            self.positions, self.settings["repulsion"], self.settings["min_distance"], COLLISION
        )

    def attraction(self):
        """Every band pulls its two points together, the stronger the more similar.

        Similar points also repel each other less: each band cancels part of the
        repulsion between its two points, according to its strength.
        """
        balance_strength = self.settings["repulsion"] * self.settings["repulsion_balance"]
        return band_forces(
            self.positions, self.rows, self.cols, self.values,
            self.settings["attraction"], balance_strength,
        )

    def group_attraction(self):
        """Every member of a group is pulled towards the centre of its group.

        This replaces bands between all members of a plain category: one centre per
        group instead of hundreds of thousands of single bands."""
        forces = np.zeros_like(self.positions)
        if self.group is None:
            return forces
        members = self.group >= 0
        groups = self.group[members]
        count = np.bincount(groups)
        centres = np.column_stack([
            np.bincount(groups, weights=self.positions[members, axis]) for axis in range(2)
        ]) / np.maximum(count, 1)[:, None]
        pull = self.settings["attraction"] * self.group_strength
        forces[members] = pull * (centres[groups] - self.positions[members])
        return forces

    def top_attraction(self):
        """Tree modes: everyone is pulled softly towards the centre of their top group, so
        that e.g. the Grand Line stays one big area while Wano, Dressrosa ... form islands
        inside it. Someone in two top groups is pulled to both, with half the strength each."""
        forces = np.zeros_like(self.positions)
        if self.top is None or len(self.top[0]) == 0:
            return forces
        members, tops, weights = self.top
        total = np.bincount(tops, weights=weights)
        centres = np.column_stack([
            np.bincount(tops, weights=weights * self.positions[members, axis]) for axis in range(2)
        ]) / np.maximum(total, 1e-9)[:, None]
        pull = self.settings["attraction"] * self.group_strength * self.settings["top_pull"]
        shift = pull * weights[:, None] * (centres[tops] - self.positions[members])
        for axis in range(2):
            forces[:, axis] = np.bincount(members, weights=shift[:, axis], minlength=self.n)
        return forces

    def step(self):
        """Move every point one step. Returns the average speed, to see when it calms down."""
        gravity = self.settings["gravity"] * (self.positions - self.anchors)
        forces = (
            self.repulsion() + self.attraction() + self.group_attraction() + self.top_attraction()
            - gravity
        )

        self.velocities = (self.velocities + forces) * DAMPING

        # Every point has its own temperature, which limits how far it may move
        speed = np.linalg.norm(self.velocities, axis=1)
        too_fast = speed > self.temperatures
        self.velocities[too_fast] *= (self.temperatures[too_fast] / speed[too_fast])[:, None]

        # Points that still want to move faster are travelling: they cool down only slowly
        cooling = np.where(too_fast, TRAVEL_COOLING, COOLING)
        self.temperatures = np.maximum(MIN_TEMPERATURE, self.temperatures * cooling)

        self.positions += self.velocities

        # Finally make sure no two points overlap
        for _ in range(OVERLAP_ITERATIONS):
            resolve_overlaps(self.positions, self.settings["min_distance"])

        return float(np.linalg.norm(self.velocities, axis=1).mean())