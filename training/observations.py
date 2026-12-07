
import os

from data.map_data import (
    territories as map_territories, continents as map_continents
)

from training.combat_features import tactical_features

TERRITORY_NAMES = tuple(map_territories)
TERRITORY_INDEX = {
    name: index
    for index, name in enumerate(TERRITORY_NAMES)
}

CONTINENT_NAMES = tuple(map_continents)

# 9 VALUES PER TERRITORY:
FEATURES_PER_TERRITORY = 9

# THREE PLAYER SELF PLAY GOING TO HAVE 3 GLOBAL
# VALUES FOR EACH PLATER AND ONE CONTINENT OWNERSHIP VALUE
# PER PLAYER PER CONTINENT
EXTENDED_OBSERVATION = (
    os.environ.get("RISK_EXTENDED_OBSERVATION") == "1"
)

GLOBAL_FEATURES = (
    3 * 3 + len(CONTINENT_NAMES) * 3
    + (3 if EXTENDED_OBSERVATION else 0)
)

OBSERVATION_SIZE = len(TERRITORY_NAMES) * FEATURES_PER_TERRITORY + GLOBAL_FEATURES

TACTICAL_FEATURES = 6

ACTION_SIZE = len(TERRITORY_NAMES) * 2 + 4 + TACTICAL_FEATURES


def encode_board(game, player_id=None):
    """Return a fixed-size observation of the current board."""
    if player_id is None:
        player_id = game.current_player.player_id

    opponents = [
        player.player_id
        for player in game.players
        if player.player_id != player_id
    ]

    if len(opponents) != 2:
        raise ValueError("Observation requires exactly two opponents.")

    player_order = [player_id] + opponents
    observation = []

    for name in TERRITORY_NAMES:
        territory = game.territories[name]

        ownership = [
            float(territory.owner_id == pid)
            for pid in player_order
        ]

        ownership.append(float(territory.owner_id is None))

        neighbors = [
            game.territories[neighbor]
            for neighbor in territory.neighbors
        ]

        enemy_neighbors = [
            neighbor for neighbor in neighbors
            if neighbor.owner_id is not None and neighbor.owner_id != player_id
        ]

        friendly_neighbors = [
            neighbor for neighbor in neighbors
            if neighbor.owner_id == player_id
        ]

        degree = max(len(neighbors), 1)

        # Going to try using bounded values so exceedingly long games
        # with large armies don't cause issues with the model.
        troops = min(max(territory.troops, 0), 100)

        enemy_troops = sum(
            neighbor.troops for neighbor in enemy_neighbors
        )

        friendly_troops = sum(
            neighbor.troops for neighbor in friendly_neighbors
        )

        observation.extend(ownership + [
            troops / 100.0,
            len(enemy_neighbors) / degree,
            min(enemy_troops, 200) / 200.0,
            min(friendly_troops, 200) / 200.0,
            min(len(neighbors), 6) / 6.0,
        ])

    total_territories = len(TERRITORY_NAMES)
    total_armies = max(
        sum(territory.troops for territory in game.territories.values()), 1
    )

    for pid in player_order:
        owned = [territory for territory in game.territories.values() if territory.owner_id == pid]

        army_count = sum(territory.troops for territory in owned)

        player = game.get_player(pid)

        observation.extend([
            len(owned) / total_territories,
            army_count / total_armies,
            min(len(player.cards), 10) / 10.0,
        ])
    for continent_name in CONTINENT_NAMES:

        continent = map_continents[continent_name]
        names = continent.territories
        size = max(len(names), 1)

        for pid in player_order:
            controlled = sum(
                game.territories[name].owner_id == pid
                for name in names
            )
            observation.append(controlled / size)

    if EXTENDED_OBSERVATION:
        player = game.get_player(player_id)
        reinforcements = player.reinforcements
        card_value = game.next_trade_value()

        observation.extend([
            float(
                game.current_player.player_id == player_id
                and game.captured_this_turn
            ),
            reinforcements / (reinforcements + 10.0),
            card_value / (card_value + 10.0),
        ])

    assert len(observation) == OBSERVATION_SIZE, (
        f"Expected observation size {OBSERVATION_SIZE}, "
        f"got {len(observation)}"
    )

    return observation


def legal_attack_actions(game):
    """List legal attacks and the option to end the attack phase."""
    if game.phase != "attack" or game.pending_conquest is not None:
        return []

    player_id = game.current_player.player_id

    # None represents ending the attack phase.
    actions = [None]

    for name in TERRITORY_NAMES:
        source = game.territories[name]

        if source.owner_id != player_id or source.troops < 2:
            continue

        for neighbor_name in source.neighbors:
            target = game.territories[neighbor_name]

            if target.owner_id is None or target.owner_id == player_id:
                continue

            max_dice = min(3, source.troops - 1)

            actions.append((source.name, target.name, max_dice))

    return actions


def legal_deployment_actions(game):
    """Return territories where Neural can deploy troops."""
    if game.phase != "deploy":
        return []

    player_id = game.current_player.player_id

    return [
        name
        for name in TERRITORY_NAMES
        if game.territories[name].owner_id == player_id
    ]


def encode_deployment_action(territory_name):
    """Encode a reinforcement destination."""
    values = [0.0] * len(TERRITORY_NAMES)

    values[TERRITORY_INDEX[territory_name]] = 1.0

    return values




def encode_action(action, game=None):
    """Encode a candidate attack or the decision to stop."""
    values = [0.0] * ACTION_SIZE

    if action is None:
        stop_index = len(TERRITORY_NAMES) * 2 + 3
        values[stop_index] = 1.0
        return values

    if game is None:
        raise ValueError("Game state is required to encode an action.")

    source_name, target_name, dice_count = action

    source_index = TERRITORY_INDEX[source_name]
    target_index = TERRITORY_INDEX[target_name]

    values[source_index] = 1.0
    values[len(TERRITORY_NAMES) + target_index] = 1.0

    dice_start = len(TERRITORY_NAMES) * 2
    values[dice_start + dice_count - 1] = 1.0

    values[-TACTICAL_FEATURES:] = tactical_features(game, action)

    return values


def encode_state_action(game, action):
    """Combine the board and a candidate action for a model."""
    return encode_board(game) + encode_action(action, game)
