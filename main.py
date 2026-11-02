import pygame

from cleaner import CLEAN_FILE
from renderer import Renderer, color_for
from scraper import load_json
from simulation import Simulation

PARTNER_COUNT = 15  # strongest bands shown for the selected character

# Tuning keys: key -> (setting, change). Contrast and balances change by adding, the rest by multiplying.
TUNING_KEYS = {
    pygame.K_q: ("attraction", 1.25),
    pygame.K_a: ("attraction", 1 / 1.25),
    pygame.K_w: ("repulsion", 1.25),
    pygame.K_s: ("repulsion", 1 / 1.25),
    pygame.K_e: ("contrast", 0.5),
    pygame.K_d: ("contrast", -0.5),
    pygame.K_t: ("min_distance", 1.25),
    pygame.K_g: ("min_distance", 1 / 1.25),
    pygame.K_u: ("gravity", 1.25),
    pygame.K_j: ("gravity", 1 / 1.25),
    pygame.K_i: ("repulsion_balance", 0.1),
    pygame.K_k: ("repulsion_balance", -0.1),
    pygame.K_o: ("group_balance", 0.1),
    pygame.K_p: ("group_balance", -0.1),
    pygame.K_n: ("top_pull", 1.25),
    pygame.K_m: ("top_pull", 1 / 1.25),
}


def main():
    """Run the simulation and show it, until the window is closed."""
    simulation = Simulation()
    by_name = {c["display_name"]: c for c in load_json(CLEAN_FILE, [])}
    characters = [by_name[name] for name in simulation.names]
    colors = [color_for(character) for character in characters]
    renderer = Renderer(simulation.names, colors, characters)

    modes = list(simulation.modes)
    mode_index = modes.index("overall")
    clock = pygame.time.Clock()

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                continue

            # The renderer gets the event first, e.g. while typing in the search field
            if renderer.handle_event(event):
                continue

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key in (pygame.K_RIGHT, pygame.K_LEFT):
                    step = 1 if event.key == pygame.K_RIGHT else -1
                    mode_index = (mode_index + step) % len(modes)
                    simulation.set_mode(modes[mode_index])
                elif event.key in TUNING_KEYS:
                    name, change = TUNING_KEYS[event.key]
                    simulation.adjust(name, change)
                elif event.key == pygame.K_r:
                    simulation.reheat()

        if renderer.shuffle_requested:
            renderer.shuffle_requested = False
            simulation.shuffle()
        simulation.step()

        partners = []
        if renderer.selected is not None:
            partners = simulation.strongest_partners(renderer.selected, PARTNER_COUNT)

        renderer.draw(
            simulation.positions,
            simulation.mode,
            clock.get_fps(),
            simulation.settings,
            partners,
            simulation.temperatures,
        )
        clock.tick(60)

    pygame.quit()


if __name__ == "__main__":
    main()