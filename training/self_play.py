
"""Train Risk attack decisions through neural self-play."""

import argparse
import csv
import random
from collections import deque
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import tensorflow as tf

import constants
from game.game_state import Game
from simulation import MAX_ACTIONS, MAX_TURNS, perform_action
from training.neural_bot import NeuralBot
from training.neural_policy import NeuralPolicy


def copy_policy(source):
    """Create a frozen copy of a neural policy."""
    copied = NeuralPolicy()
    copied.model.set_weights(source.model.get_weights())
    copied.training = False
    return copied


def create_self_play_game(learner, opponents, learner_seat):
    """Create a game with one learner and two frozen opponents."""
    game = Game()

    for seat in range(3):
        game.add_player(
            name=f"Neural {seat + 1}",
            color=constants.PLAYER_COLORS[seat],
            is_bot=True,
            difficulty="neural"
        )

    if not game.start_setup():
        raise RuntimeError("Could not start self-play game.")

    bots = {}
    opponent_index = 0

    for seat, player in enumerate(game.players):
        bot = NeuralBot()

        if seat == learner_seat:
            bot.policy = learner
        else:
            bot.policy = opponents[opponent_index]
            opponent_index += 1

        bots[player.player_id] = bot

    learner_id = game.players[learner_seat].player_id

    return game, bots, learner_id


def play_self_play_game(learner, snapshots, game_number,
                        max_decisions):
    """Play one match and collect the learner's decisions."""
    learner_seat = (game_number - 1) % 3

    # Both opponents are frozen models from the snapshot pool.
    opponents = [
        random.choice(snapshots),
        random.choice(snapshots)
    ]

    game, bots, learner_id = create_self_play_game(
        learner, opponents, learner_seat
    )

    learner.trajectory = []
    learner.training = True

    turns = 0
    actions = 0
    attack_count = 0

    try:
        with redirect_stdout(StringIO()):
            while (
                game.phase != "game_over"
                and turns < MAX_TURNS
                and actions < MAX_ACTIONS
            ):
                previous_phase = game.phase

                attack_count = perform_action(
                    game, bots, attack_count
                )

                actions += 1

                if previous_phase == "fortify":
                    turns += 1
    finally:
        learner.training = False

    if game.winner_id == learner_id:
        reward = 1.0
        outcome = "win"
    elif game.winner_id is None:
        reward = 0.0
        outcome = "draw"
    else:
        reward = -0.5
        outcome = "loss"
