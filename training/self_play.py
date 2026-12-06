import argparse
import csv
import random
from collections import deque
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from typing import final

import tensorflow as tf

import constants

from game.game_state import Game
from game.bot_ai import BotAI

from simulation import (
    MAX_ACTIONS,
    MAX_TURNS,
    MAX_ATTACKS_PER_TURN,
    perform_action
)
from training.neural_bot import NeuralBot
from training.neural_policy import NeuralPolicy, balance_attack_logits
from training.observations import OBSERVATION_SIZE, encode_board

SELF_PLAY_MAX_TURNS = 240
MAX_STAGNANT_TURNS = 90

def copy_policy(source):
    """Create a frozen copy of a neural policy. This copy will be used for training"""
    copied = NeuralPolicy()
    copied.model.set_weights(source.model.get_weights())
    copied.deployment_model.set_weights(source.deployment_model.get_weights())
    copied.training = False
    copied.explore = True
    return copied

def truncation_reward(learner_territories, opponent_territories, total_territories = 42):
    """
    Give the learner a reward based on the number of territories they control relative to the opponent.
    """
    strongest_opponent = max(opponent_territories)

    territory_advantage = (learner_territories - strongest_opponent ) / total_territories

    return 0.3 * territory_advantage

class AttackOnlyBot(NeuralBot):
    """Train attacks while retaining Hard deployment."""

    def choose_deployment(self, game):
        return self.heuristic.choose_deployment(game)

def create_self_play_game(learner, opponents, learner_seat, hard_deployment=False):
    """Create a game with one learner and two frozen opponents."""
    game = Game()

    bots = {}
    assigned_opponents = {}
    opponent_index = 0
    opponent_index = 0

    for seat in range(3):
        if seat == learner_seat:
            difficulty = "neural"
        else:
            opponent = opponents[opponent_index]
            opponent_index += 1
            difficulty = (opponent if isinstance(opponent, str) else "neural")

            assigned_opponents[seat] = opponent

        game.add_player(
            name=f"{difficulty.capitalize()} {seat + 1}",
            color=constants.PLAYER_COLORS[seat],
            is_bot=True,
            difficulty=difficulty
        )

    if not game.start_setup():
        raise RuntimeError("Could not start self-play game.")


    bots = {}
    bot_class = AttackOnlyBot if hard_deployment else NeuralBot
    for seat, player in enumerate(game.players):
        if seat == learner_seat:
            bot = bot_class(policy=learner)
        else:
            opponent = assigned_opponents[seat]

            if isinstance(opponent, str):
                bot = BotAI(difficulty=opponent)
            else:
                bot = bot_class(policy=opponent)
        bots[player.player_id] = bot
    learner_id = game.players[learner_seat].player_id

    player_ids = {player.player_id for player in game.players}

    if set(bots) != player_ids:
        raise RuntimeError(
            "Mismatch between bot IDs and player IDs."
        )

    return game, bots, learner_id


def select_training_opponents(snapshots, game_number,
                              mode="mixed"):
    """Choose the opponents for a training episode."""


    # Different training modes for a training episode

    if mode == "competitive":
        patterns = [
            ("easy", "medium"),
            ("medium", "hard"),
            ("hard", "hard"),
        ]

        pattern = patterns[
            ((game_number - 1) // 3) % len(patterns)
        ]

        return list(pattern), "+".join(pattern)

    if mode == "heuristic":
        patterns = [
            ("easy", "easy"),
            ("easy", "easy"),
            ("easy", "easy"),
            ("easy", "medium"),
        ]

        pattern = patterns[
            (game_number - 1) % len(patterns)
        ]

        return list(pattern), "+".join(pattern)

    if mode == "neural":
        return [
            random.choice(snapshots),
            random.choice(snapshots)
        ], "neural+neural"

    if mode != "mixed":
        raise ValueError(f"Unknown training mode: {mode}")

    # Four-match patterns to ensure the learner can learn using easier ais to begin with.
    patterns = [
        ("easy", "medium"),
        ("easy", "medium"),
        ("medium", "hard"),
        ("neural", "neural"),
    ]

    pattern = patterns[(game_number - 1) % len(patterns)]

    opponents = [
        random.choice(snapshots) if kind == "neural"
        else kind
        for kind in pattern
    ]

    return opponents, "+".join(pattern)


def play_self_play_game(learner, snapshots, game_number,
                        max_decisions, opponent_mode="mixed", hard_deployment=False, victory_only=False):
    """Play one match and collect the learner's decisions."""
    learner_seat = (game_number - 1) % 3

    # Both opponents are frozen models from our current pool
    opponents, opponent_types = select_training_opponents(
        snapshots, game_number, mode=opponent_mode
    )

    game, bots, learner_id = create_self_play_game(
        learner, opponents, learner_seat, hard_deployment=hard_deployment
    )

    learner.attack_trajectory = []
    learner.deployment_trajectory = []
    learner.training = True

    turns = 0
    actions = 0
    attack_count = 0
    last_ownership = tuple(
        territory.owner_id
        for territory in game.territories.values()
    )
    last_progress_turn = 0
    stalled = False

    stop_reason = None

    try:
        with redirect_stdout(StringIO()):
            while game.phase != "game_over":
                previous_phase = game.phase
                finishing_learner_conquest = (
                    previous_phase == "attack"
                    and game.current_player.player_id == learner_id
                    and game.pending_conquest is not None
                )

                previous_attack_decisions = len(
                    learner.attack_trajectory
                )

                learner_attacking = (
                    previous_phase == "attack"
                    and game.current_player.player_id == learner_id
                    and game.pending_conquest is None
                    and attack_count < MAX_ATTACKS_PER_TURN
                )
                if learner_attacking and learner.attack_trajectory:
                    learner.attack_trajectory[-1]["next_board"] = (
                        encode_board(game, learner_id)
                    )
                    learner.attack_trajectory[-1]["has_next_decision"] = True

                attack_count = perform_action(
                    game, bots, attack_count
                )


                if (
                    learner_attacking
                    and len(learner.attack_trajectory)
                    > previous_attack_decisions
                    and bots[learner_id].last_attack is not None
                    and game.last_attack is not None
                ):
                    battle = game.last_attack

                    combat_reward = 0.0 if victory_only else (
                        0.08 * float(battle["conquered"])
                        + 0.01 * battle["defender_losses"]
                        - 0.025 * battle["attacker_losses"]
                    )

                    learner.attack_trajectory[-1]["reward"] = combat_reward

                if (
                    learner_attacking
                    and len(learner.attack_trajectory)
                    > previous_attack_decisions
                ):
                    learner.attack_trajectory[-1]["next_board"] = (
                        encode_board(game, learner_id)
                    )

                    cutoff_requested = (
                        stalled
                        or turns >= SELF_PLAY_MAX_TURNS
                        or actions >= MAX_ACTIONS
                    )

                    if cutoff_requested and learner_attacking:
                        break


                if (
                    finishing_learner_conquest
                    and learner.attack_trajectory
                    and game.pending_conquest is None
                ):
                    learner.attack_trajectory[-1]["next_board"] = (
                        encode_board(game, learner_id)
                    )

                    learner.attack_trajectory[-1]["conquest_completed"] = True

                actions += 1

                learner_territories = sum(
                    territory.owner_id == learner_id
                    for territory in game.territories.values()
                )

                if game.game_started and learner_territories ==0:
                    break

                if previous_phase == "fortify":
                    turns += 1
                    current_ownership = tuple(
                        territory.owner_id
                        for territory in game.territories.values()
                    )

                    # Check stagnation of turns to end draws earlier.
                    if current_ownership != last_ownership:
                        last_progress_turn = turns
                        last_ownership = current_ownership

                    if turns - last_progress_turn >= MAX_STAGNANT_TURNS:
                        stalled = True

                learner_player = game.get_player(learner_id)

                # End the simulation when the neural bot in the learner seat is eliminated.
                if learner_player.eliminated:
                    break

    finally:
        learner.training = False

    learner_player = game.get_player(learner_id)
    learner_territories = sum(
        territory.owner_id == learner_id
        for territory in game.territories.values()
    )
    remaining_players = sum(
        not player.eliminated
        for player in game.players
    )

    if game.winner_id == learner_id:
        stop_reason = "learner_victory"
    elif learner_player.eliminated or (game.game_started and learner_territories == 0):
        stop_reason = "learner_eliminated"
    elif game.winner_id is not None:
        stop_reason = "opponent_victory"
    elif stalled:
        stop_reason = "stagnation"
    elif turns >= SELF_PLAY_MAX_TURNS:
        stop_reason = "turn_limit"
    elif actions >= MAX_ACTIONS:
        stop_reason = "action_limit"
    else:
        stop_reason = "stopped"


    if game.winner_id == learner_id:
        reward = 1.0
        outcome = "win"

    elif learner_player.eliminated or (
        game.game_started and learner_territories == 0
    ):
        reward = -0.5
        outcome = "loss"

    elif game.winner_id is None:
        opponent_territories = [
            sum(
                territory.owner_id == player.player_id
                for territory in game.territories.values()
            )
            for player in game.players
            if player.player_id != learner_id
        ]

        reward = truncation_reward(
            learner_territories,
            opponent_territories,
            len(game.territories)
        )

        outcome = "draw"

    else:
        reward = -0.5
        outcome = "loss"

    if victory_only:
        reward = {
            "win": 1.0,
            "loss": -1.0,
            "draw": 0.0
        }[outcome]

    # Ensure that only the model in the learner seat affects policy
    terminated = (
        game.winner_id is not None
        or learner_player.eliminated
        or learner_territories == 0
    )

    truncated = not terminated

    final_board = encode_board(game, learner_id)


    if learner.attack_trajectory:
        last_decision = learner.attack_trajectory[-1]

        last_decision["next_board"] = final_board
        last_decision["done"] = terminated
        last_decision["has_next_decision"] = not terminated

        if terminated:
            last_decision["reward"] = (
                last_decision.get("reward", 0.0) + reward
            )


    attack_trajectory = list(learner.attack_trajectory)
    learner.attack_trajectory = []

    deployment_trajectory = list(learner.deployment_trajectory)
    learner.deployment_trajectory = []

    winner_name = "No winner"
    winner_seat = None

    if game.winner_id is not None:
        for seat, player in enumerate(game.players, start=1):
            if player.player_id == game.winner_id:
                winner_name = player.name
                winner_seat = seat
                break

    seat_decisions = [
        getattr(bots[player.player_id], "attack_decisions", 0)
        for player in game.players
    ]

    return {
        "game": game_number,
        "seat": learner_seat + 1,
        "outcome": outcome,
        "reward": reward,
        "terminated": terminated,
        "victory_only": victory_only,
        "truncated": truncated,
        "final_board": final_board,
        "turns": turns,
        "actions": actions,
        "neural_decisions": bots[learner_id].attack_decisions,
        "attack_trajectory": attack_trajectory,
        "deployment_trajectory": deployment_trajectory,
        "stop_reason": stop_reason,
        "learner_territories": learner_territories,
        "remaining_players": remaining_players,
        "winner_name": winner_name,
        "winner_seat": winner_seat,
        "seat_1_decisions": seat_decisions[0],
        "seat_2_decisions": seat_decisions[1],
        "seat_3_decisions": seat_decisions[2],
        "opponent_types": opponent_types
    }


def calculate_gae(
    rewards,
    values,
    next_values,
    dones,
    gamma=0.99,
    gae_lambda=0.95
):
    """Calculate advantages and value targets for a trajectory."""

    if not (
        len(rewards)
        == len(values)
        == len(next_values)
        == len(dones)
    ):
        raise ValueError("GAE inputs must have equal lengths.")

    advantages = [0.0] * len(rewards)
    gae = 0.0

    for t in reversed(range(len(rewards))):
        continuation = 0.0 if dones[t] else 1.0

        delta = (
            rewards[t]
            + gamma * next_values[t] * continuation
            - values[t]
        )

        gae = (
            delta
            + gamma * gae_lambda * continuation * gae
        )

        advantages[t] = gae

    returns = [
        advantage + value
        for advantage, value in zip(advantages, values)
    ]

    return advantages, returns


def prepare_attack_gae(policy, episode):
    """Calculate GAE targets from the recorded attack decisions."""

    decisions = episode["attack_trajectory"]

    if not decisions:
        return [], []

    rewards = []
    values = []
    next_values = []
    dones = []

    for decision in decisions:
        board = tf.convert_to_tensor(
            [decision["features"][0][:OBSERVATION_SIZE]],
            dtype=tf.float32
        )

        next_board = tf.convert_to_tensor(
            [decision["next_board"]],
            dtype=tf.float32
        )

        current_value = float(
            policy.value_model(
                board, training=False
            )[0, 0].numpy()
        )

        next_value = float(
            policy.value_model(
                next_board, training=False
            )[0, 0].numpy()
        )

        rewards.append(
            float(decision.get("reward", 0.0))
        )

        values.append(current_value)
        next_values.append(next_value)
        dones.append(
            bool(decision.get("done", False))
        )

    return calculate_gae(
        rewards,
        values,
        next_values,
        dones,
        gamma = 1.0 if episode.get("victory_only", False) else 0.99
    )

def prepare_attack_training_episode(policy, episode, max_decisions):
    """Calculate full-trajectory GAE to use as a baseline before we sample training decisions."""

    decisions = episode["attack_trajectory"]

    advantages, returns = prepare_attack_gae(
        policy, episode
    )

    full_count = len(decisions)

    if full_count > max_decisions:
        indices = sorted(
            random.sample(range(full_count), max_decisions)
        )
    else:
        indices = list(range(full_count))

    episode["attack_trajectory"] = [
        decisions[i] for i in indices
    ]

    episode["attack_advantages"] = [
        advantages[i] for i in indices
    ]

    episode["attack_returns"] = [
        returns[i] for i in indices
    ]

    print(
        f"  GAE: {full_count} decisions | "
        f"Training sample: {len(indices)}"
    )

def update_policy(policy, episodes):
    """
    Train both:
    1. Attack policy: which legal action to choose.
    2. Value model: expected outcome of a board position.

    Uses completed-game returns as value targets.
    """
    usable = [
        episode
        for episode in episodes
        if episode["attack_trajectory"]
    ]

    if not usable:
        return None

    with tf.GradientTape(persistent=True) as tape:
        policy_losses = []
        value_losses = []

        for episode in usable:
            if "attack_advantages" in episode:
                advantages = episode["attack_advantages"]
                returns = episode["attack_returns"]
            else:
                advantages, returns = prepare_attack_gae(
                    policy, episode
                )

            decision_policy_losses = []
            decision_value_losses = []

            for index, decision in enumerate(episode["attack_trajectory"]):
                features = tf.convert_to_tensor(
                    decision["features"],
                    dtype=tf.float32
                )

                chosen_index = decision["chosen_index"]

                # The first OBSERVATION_SIZE values describe
                # the board. The rest describe candidate actions.
                board = features[
                    0, :OBSERVATION_SIZE
                ]

                board = tf.expand_dims(
                    board, axis=0
                )

                logits = tf.squeeze(
                    policy.model(
                        features,
                        training=True
                    ),
                    axis=-1
                )

                logits = balance_attack_logits(logits)
                log_probs = tf.nn.log_softmax(logits)

                chosen_log_prob = log_probs[
                    chosen_index
                ]

                # Predict the outcome from the board state.
                predicted_value = tf.squeeze(
                    policy.value_model(
                        board,
                        training=True
                    )
                )

                advantage = tf.stop_gradient(
                    tf.constant(
                        advantages[index],
                        dtype=tf.float32
                    )
                )

                policy_loss = (
                    -chosen_log_prob * advantage
                )

                value_loss = tf.square(
                    returns[index] - predicted_value
                )

                decision_policy_losses.append(
                    policy_loss
                )
                decision_value_losses.append(
                    value_loss
                )

            policy_losses.append(
                tf.reduce_mean(
                    tf.stack(decision_policy_losses)
                )
            )

            value_losses.append(
                tf.reduce_mean(
                    tf.stack(decision_value_losses)
                )
            )

        total_policy_loss = tf.reduce_mean(
            tf.stack(policy_losses)
        )

        total_value_loss = tf.reduce_mean(
            tf.stack(value_losses)
        )

    # Update the attack policy
    policy_variables = policy.model.trainable_variables

    policy_gradients = tape.gradient(
        total_policy_loss,
        policy_variables
    )

    policy_pairs = [
        (gradient, variable)
        for gradient, variable in zip(
            policy_gradients,
            policy_variables
        )
        if gradient is not None
    ]

    if policy_pairs:
        gradients, variables = zip(*policy_pairs)

        clipped, _ = tf.clip_by_global_norm(
            gradients, 1.0
        )

        policy.optimizer.apply_gradients(
            zip(clipped, variables)
        )

    # Update the board-value network
    value_variables = (
        policy.value_model.trainable_variables
    )

    value_gradients = tape.gradient(
        total_value_loss,
        value_variables
    )

    value_pairs = [
        (gradient, variable)
        for gradient, variable in zip(
            value_gradients,
            value_variables
        )
        if gradient is not None
    ]

    if value_pairs:
        gradients, variables = zip(*value_pairs)

        clipped, _ = tf.clip_by_global_norm(
            gradients, 1.0
        )

        policy.value_optimizer.apply_gradients(
            zip(clipped, variables)
        )

    del tape

    return {
        "policy_loss": float(
            total_policy_loss.numpy()
        ),
        "value_loss": float(
            total_value_loss.numpy()
        ),
    }


def update_deployment_policy(policy, episodes):
    """Train reinforcement placement from episode outcomes."""

    usable = [
        episode for episode in episodes
        if episode["deployment_trajectory"]
    ]

    if not usable:
        return None

    with tf.GradientTape() as tape:
        episode_losses = []

        for episode in usable:
            reward = tf.constant(
                episode["reward"],
                dtype=tf.float32
            )

            decision_losses = []

            for decision in episode["deployment_trajectory"]:
                features = tf.convert_to_tensor(
                    decision["features"],
                    dtype=tf.float32
                )

                chosen_index = decision["chosen_index"]

                logits = tf.squeeze(
                    policy.deployment_model(
                        features,
                        training=True
                    ),
                    axis=-1
                )

                log_probs = tf.nn.log_softmax(logits)

                board = features[
                    0:1, :OBSERVATION_SIZE
                ]

                value = tf.squeeze(
                    policy.value_model(
                        board,
                        training=False
                    )
                )

                advantage = tf.stop_gradient(
                    reward - value
                )

                decision_losses.append(
                    -log_probs[chosen_index] * advantage
                )

            episode_losses.append(
                tf.reduce_mean(
                    tf.stack(decision_losses)
                )
            )

        loss = tf.reduce_mean(
            tf.stack(episode_losses)
        )

    variables = policy.deployment_model.trainable_variables

    gradients = tape.gradient(loss, variables)

    pairs = [
        (gradient, variable)
        for gradient, variable in zip(gradients, variables)
        if gradient is not None
    ]

    if not pairs:
        return None

    gradients, variables = zip(*pairs)

    clipped, _ = tf.clip_by_global_norm(
        gradients, 1.0
    )

    policy.deployment_optimizer.apply_gradients(
        zip(clipped, variables)
    )

    return float(loss.numpy())


def main():
    """Run self-play games and update a persistent learner."""
    parser = argparse.ArgumentParser()

    parser.add_argument("--games", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=6)
    parser.add_argument("--max-decisions", type=int, default=48)
    parser.add_argument("--snapshot-every", type=int, default=24)
    parser.add_argument("--seed", type=int, default=42)

    parser.add_argument("--fresh", action="store_true", help="Start a new model without loading old weights.")

    parser.add_argument(
        "--init",
        default="training/checkpoints/neural.weights.h5"
    )
    parser.add_argument(
        "--output",
        default="training/checkpoints/selfplay_latest.weights.h5"
    )
    parser.add_argument(
        "--csv",
        default="training/selfplay_results.csv"
    )

    parser.add_argument("--resume", action="store_true")

    parser.add_argument(
        "--opponents",
        choices=["neural", "mixed", "heuristic", "competitive"],
        default="mixed",
        help="Choose the training opponent population."
    )

    parser.add_argument(
        "--hard-deployment",
        action="store_true",
        help="Train neural attacks using Hard deployment."
    )

    parser.add_argument(
        "--victory-only",
        action="store_true",
        help="Train using victory and defeat rewards only."
    )

    parser.add_argument(
        "--reset-value",
        action="store_true",
        help="Initialize a fresh value model when loading a policy."
    )

    args = parser.parse_args()

    if args.victory_only and not args.hard_deployment:
        parser.error(
            "--victory-only currently requires --hard-deployment"
        )

    if min(
        args.games,
        args.batch_size,
        args.max_decisions,
        args.snapshot_every
    ) < 1:
        parser.error("All count arguments must be positive.")

    random.seed(args.seed)
    tf.random.set_seed(args.seed)


    learner = NeuralPolicy()

    starting_path = Path(
        args.output if args.resume else args.init
    )

    if args.fresh:
        print("Starting a fresh v2 policy and value model.")
    else:
        if not starting_path.is_file():
            parser.error(
                f"Starting checkpoint not found: {starting_path}"
            )

        learner.model.load_weights(str(starting_path))

        print(f"Loaded policy: {starting_path}")


        deployment_start = Path(
            str(starting_path).replace(
                ".weights.h5",
                "_deployment.weights.h5"
            )
        )

        if deployment_start.is_file():
            learner.deployment_model.load_weights(
                str(deployment_start)
            )
            print(f"Loaded deployment model: {deployment_start}")
        else:
            print(
                "No deployment checkpoint found. "
                "Deployment model starts untrained."
            )

        value_start = Path(
            str(starting_path).replace(
                ".weights.h5",
                "_value.weights.h5"
            )
        )

        if value_start.is_file() and not args.reset_value:
            learner.value_model.load_weights(
                str(value_start)
            )
            print(f"Loaded value model: {value_start}")
        elif args.reset_value:
            print("Value model reset for new training objective.")
        else:
            print(
                "No value checkpoint found. "
                "Value model starts untrained."
            )


    # Ensure that the opponents that are snapshots do not change
    snapshots = deque(maxlen=5)

    if args.opponents != "heuristic":
        snapshots.append(copy_policy(learner))

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    csv_path = Path(args.csv)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    results = []
    batch = []

    for game_number in range(1, args.games + 1):
        episode = play_self_play_game(
            learner,
            snapshots,
            game_number,
            args.max_decisions,
            args.opponents,
            hard_deployment=args.hard_deployment,
            victory_only=args.victory_only
        )

        prepare_attack_training_episode(
            learner,
            episode,
            args.max_decisions
        )

        batch.append(episode)

        results.append({
            "game": episode["game"],
            "seat": episode["seat"],
            "outcome": episode["outcome"],
            "reward": episode["reward"],
            "turns": episode["turns"],
            "actions": episode["actions"],
            "neural_decisions": episode["neural_decisions"],
            "winner_name": episode["winner_name"],
            "winner_seat": episode["winner_seat"],
            "seat_1_decisions": episode["seat_1_decisions"],
            "seat_2_decisions": episode["seat_2_decisions"],
            "seat_3_decisions": episode["seat_3_decisions"],
            "stop_reason": episode["stop_reason"],
            "learner_territories": episode["learner_territories"],
            "remaining_players": episode["remaining_players"],
            "opponent_types": episode["opponent_types"]
        })

        print(
            f"Game {game_number}/{args.games}: "
            f"seat {episode['seat']} | "
            f"{episode['outcome']} | "
            f"{episode['turns']} turns | "
            f"{episode['neural_decisions']} decisions",
            f" | Opponents: {episode['opponent_types']}",
            flush=True
        )

        if (
            len(batch) == args.batch_size
            or game_number == args.games
        ):
            deployment_loss = update_deployment_policy(learner, batch)
            loss = update_policy(learner, batch)

            learner.model.save_weights(str(output_path))

            value_output_path = Path(
                str(output_path).replace(
                    ".weights.h5",
                    "_value.weights.h5"
                )
            )

            learner.value_model.save_weights(
                str(value_output_path)
            )

            deployment_output_path = Path(
                str(output_path).replace(
                    ".weights.h5",
                    "_deployment.weights.h5"
                )
            )

            learner.deployment_model.save_weights(
                str(deployment_output_path)
            )

            print(
                f"  Attack/value update: {loss} | "
                f"Deployment update: {deployment_loss} | "
                f"policy={output_path} | "
                f"value={value_output_path}",
                flush=True
            )

            batch.clear()

        # Bring a new frozen opponent in
        if (
            args.opponents != "heuristic"
            and game_number % args.snapshot_every == 0
        ):

            snapshots.append(copy_policy(learner))

            print(
                f"  Added opponent snapshot "
                f"({len(snapshots)} in pool)",
                flush=True
            )

    with csv_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "game", "seat", "outcome", "reward",
                "turns", "actions", "neural_decisions","winner_name",
                "winner_seat", "seat_1_decisions", "seat_2_decisions",
                "seat_3_decisions", "stop_reason", "learner_territories",
                "remaining_players", "opponent_types"
            ]
        )

        writer.writeheader()
        writer.writerows(results)

    print(f"Results saved to {csv_path}")


if __name__ == "__main__":
    main()
