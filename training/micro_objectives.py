import argparse
import random
from contextlib import redirect_stdout
from io import StringIO

from data.map_data import continents
from game.bot_ai import BotAI
from game.game_state import Game
from training.observations import legal_attack_actions


MAX_DECISIONS = 12


def controlled_continents(game, player_id):
    """Return the continents completely owned by a player."""

    return {
        name for name, continent in continents.items()
        if all(
            game.territories[t].owner_id == player_id
            for t in continent.territories
        )
    }


def create_continent_scenario(seed):
    """Generate a randomized continent acquisition scenario."""

    rng = random.Random(seed)
    game = Game()

    for index in range(3):
        game.add_player(
            f"Player {index}",
            (255, 0, 0),
            is_bot=True
        )

    assert game.start_setup()

    # Start the sceneriao one territory away from controlling a continent.
    continent = rng.choice(list(continents.values()))
    target = rng.choice(list(continent.territories))

    owned = set(continent.territories) - {target}

    source = rng.choice(sorted(
        owned.intersection(
            game.territories[target].neighbors
        )
    ))

    candidates = sorted(
        set(game.territories) - owned - {target}
    )

    # Give the learner 14 territories but no continents
    while True:
        learner_owned = owned | set(
            rng.sample(candidates, 14 - len(owned))
        )

        if not any(
            set(c.territories) <= learner_owned
            for c in continents.values()
        ):
            break

    enemies = sorted(
        set(game.territories) - learner_owned
    )

    rng.shuffle(enemies)

    for name in sorted(learner_owned):
        game.assign_territory(
            name, 0, rng.randint(1, 3)
        )

    for index, name in enumerate(enemies):
        game.assign_territory(
            name,
            1 + index % 2,
            rng.randint(1, 5)
        )

    # Ensure there is a viable attack opportunity.
    game.territories[source].troops = rng.randint(8, 12)
    game.territories[target].troops = rng.randint(1, 3)

    # Start directly after reinforcement deployment.
    for player in game.players:
        game.setup_armies[player.player_id] = 0

    game.start_game()
    game.current_player.reinforcements = 0

    assert game.next_phase()

    assert not controlled_continents(game, 0)

    assert any(
        action is not None and action[1] == target
        for action in legal_attack_actions(game)
    )

    assert all(
        len(player.territories) == 14
        for player in game.players
    )

    return game

def create_elimination_scenario(seed):
    """Create a randomized opportunity to eliminate an opponent."""

    rng = random.Random(seed)
    game = Game()

    for index in range(3):
        game.add_player(
            f"Player {index}",
            (255, 0, 0),
            is_bot=True
        )

    assert game.start_setup()

    source = rng.choice(sorted(game.territories))

    first = rng.choice(sorted(
        game.territories[source].neighbors
    ))

    weak_owned = {first}
    size = rng.randint(1, 2)

    # Generate a connected group of enemy territories.
    while len(weak_owned) < size:
        frontier = set()

        for name in weak_owned:
            frontier.update(
                game.territories[name].neighbors
            )

        frontier -= weak_owned | {source}
        weak_owned.add(rng.choice(sorted(frontier)))

    candidates = sorted(
        set(game.territories) - weak_owned - {source}
    )

    learner_owned = {source} | set(
        rng.sample(candidates, 13)
    )

    for name in sorted(game.territories):
        if name in learner_owned:
            game.assign_territory(name, 0, 1)

        elif name in weak_owned:
            game.assign_territory(
                name, 1, rng.randint(1, 3)
            )

        else:
            game.assign_territory(
                name, 2, rng.randint(1, 5)
            )

    # Create a competing attack opportunity.
    distractors = [
        name for name in sorted(learner_owned - {source})
        if any(
            n not in learner_owned and n not in weak_owned
            for n in game.territories[name].neighbors
        )
    ]

    if distractors:
        game.territories[rng.choice(distractors)].troops = (
            rng.randint(4, 6)
        )

    game.territories[source].troops = rng.randint(12, 18)

    for player in game.players:
        game.setup_armies[player.player_id] = 0

    game.start_game()
    game.current_player.reinforcements = 0

    assert game.next_phase()

    assert all(
        not p.eliminated for p in game.players
    )

    assert any(
        a is not None and a[1] in weak_owned
        for a in legal_attack_actions(game)
    )

    return game

def balanced_random_attack(game):
    """Random baseline with a 50% chance of stopping."""

    attacks = legal_attack_actions(game)[1:]

    if not attacks or random.random() < 0.5:
        return None

    return random.choice(attacks)


def play_continent_episode(game, choose_attack):
    """Run one short continent acquisition episode."""

    mover = BotAI(difficulty="hard")

    for step in range(1, MAX_DECISIONS + 1):
        action = choose_attack(game)

        if action is None:
            return False, step

        if game.attack(*action) is None:
            raise RuntimeError("Illegal attack")

        if game.pending_conquest is not None:
            if not game.move_in(
                mover.choose_move_in(game)
            ):
                raise RuntimeError(
                    "Conquest movement failed"
                )

        # Success requires actual territory occupation.
        if controlled_continents(game, 0):
            return True, step

    return False, MAX_DECISIONS


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--games", type=int, default=120
    )

    parser.add_argument(
        "--seed", type=int, default=10000
    )

    parser.add_argument(
        "--neural", action="store_true"
    )

    args = parser.parse_args()

    if args.games < 1:
        parser.error("--games must be positive")

    controllers = {
        "random": balanced_random_attack,
        "hard": BotAI(
            difficulty="hard"
        ).choose_attack,
    }

    if args.neural:
        import tensorflow as tf
        from training.neural_policy import NeuralPolicy

        tf.keras.utils.set_random_seed(args.seed)

        policy = NeuralPolicy()
        policy.training = False
        policy.explore = True

        controllers["fresh_neural"] = policy.choose_attack

    for name, choose in controllers.items():
        successes = 0
        decisions = 0

        for i in range(args.games):
            seed = args.seed + i
            random.seed(seed)

            with redirect_stdout(StringIO()):
                game = create_continent_scenario(seed)

                success, count = play_continent_episode(
                    game, choose
                )

            successes += int(success)
            decisions += count

        print(
            f"{name}: {successes}/{args.games} successes | "
            f"{decisions / args.games:.2f} decisions/episode"
        )


if __name__ == "__main__":
    main()