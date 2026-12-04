from functools import lru_cache
from itertools import product


@lru_cache(maxsize=None)
def combat_probabilities(attacker_dice, defender_dice):
    """
    Return battle probabilities for a given number of attacker and defender dice.
    """
    if attacker_dice not in (1, 2, 3):
        raise ValueError("Invalid attacker dice count")

    if defender_dice not in (1, 2):
        raise ValueError("Invalid defender dice count")

    outcomes = 0
    total_attacker_losses = 0
    total_defender_losses = 0
    defender_hit_outcomes = 0

    for attacker_roll in product(
        range(1, 7), repeat=attacker_dice
    ):
        for defender_roll in product(
            range(1, 7), repeat=defender_dice
        ):
            attacker = sorted(
                attacker_roll, reverse=True
            )
            defender = sorted(
                defender_roll, reverse=True
            )

            attacker_losses = 0
            defender_losses = 0

            for a, d in zip(attacker, defender):
                if a > d:
                    defender_losses += 1
                else:
                    attacker_losses += 1

            outcomes += 1
            total_attacker_losses += attacker_losses
            total_defender_losses += defender_losses

            if defender_losses > 0:
                defender_hit_outcomes += 1

    return (
        total_attacker_losses / outcomes,
        total_defender_losses / outcomes,
        defender_hit_outcomes / outcomes,
    )


def tactical_features(game, action):
    """
    Describe the tactical situation of a potential attack in terms of normalized features.
    """
    if action is None:
        return [0.0] * 6

    source_name, target_name, dice_count = action

    source = game.territories[source_name]
    target = game.territories[target_name]

    defending_dice = min(2, target.troops)

    expected_attacker_loss, expected_defender_loss, hit_prob = (
        combat_probabilities(
            dice_count,
            defending_dice
        )
    )

    troop_ratio = (
        source.troops / max(target.troops, 1)
    )

    return [
        min(source.troops, 100) / 100.0,
        min(target.troops, 100) / 100.0,
        min(troop_ratio, 10.0) / 10.0,
        expected_attacker_loss / 2.0,
        expected_defender_loss / 2.0,
        hit_prob,
    ]
