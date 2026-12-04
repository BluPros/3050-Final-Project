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
from training.observations import OBSERVATION_SIZE

def copy_policy(source):
    """Create a frozen copy of a neural policy. This copy will be used for training"""
    copied = NeuralPolicy()
    copied.model.set_weights(source.model.get_weights())
    copied.training = False
    copied.explore = True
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

        if seat == learner_seat:
            assigned_policy = learner
        else:
            assigned_policy = opponents[opponent_index]
            opponent_index += 1

        bot = NeuralBot(policy=assigned_policy)
        bots[player.player_id] = bot

    learner_id = game.players[learner_seat].player_id

    return game, bots, learner_id


def play_self_play_game(learner, snapshots, game_number,
                        max_decisions):
    """Play one match and collect the learner's decisions."""
    learner_seat = (game_number - 1) % 3

    # Both opponents are frozen models from our current pool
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
    stop_reason = None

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

                learner_territories = sum(
                    territory.owner_id == learner_id
                    for territory in game.territories.values()
                )

                if game.game_started and learner_territories ==0:
                    break

                if previous_phase == "fortify":
                    turns += 1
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
    elif turns >= MAX_TURNS:
        stop_reason = "turn_limit"
    elif actions >= MAX_ACTIONS:
        stop_reason = "action_limit"
    else:
        stop_reason = "stopped"

    if game.winner_id == learner_id:
        reward = 1.0
        outcome = "win"
    elif learner_player.eliminated or (game.game_started and learner_territories == 0):
        reward = -0.5
        outcome = "loss"
    elif game.winner_id is None:
        reward = 0.0
        outcome = "draw"
    else:
        reward = -0.5
        outcome = "loss"

    # Ensure that only the model in the learner seat affects policy
    trajectory = list(learner.trajectory)
    learner.trajectory = []

    if len(trajectory) > max_decisions:
        trajectory = random.sample(
            trajectory, max_decisions
        )

    winner_name = "No winner"
    winner_seat = None

    if game.winner_id is not None:
        for seat, player in enumerate(game.players, start=1):
            if player.player_id == game.winner_id:
                winner_name = player.name
                winner_seat = seat
                break

    seat_decisions = [
        bots[player.player_id].attack_decisions
        for player in game.players
    ]

    return {
        "game": game_number,
        "seat": learner_seat + 1,
        "outcome": outcome,
        "reward": reward,
        "turns": turns,
        "actions": actions,
        "neural_decisions": bots[learner_id].attack_decisions,
        "trajectory": trajectory,
        "stop_reason": stop_reason,
        "learner_territories": learner_territories,
        "remaining_players": remaining_players,
        "winner_name": winner_name,
        "winner_seat": winner_seat,
        "seat_1_decisions": seat_decisions[0],
        "seat_2_decisions": seat_decisions[1],
        "seat_3_decisions": seat_decisions[2],
    }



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
        if episode["trajectory"]
    ]

    if not usable:
        return None

    with tf.GradientTape(persistent=True) as tape:
        policy_losses = []
        value_losses = []

        for episode in usable:
            reward = tf.constant(
                episode["reward"],
                dtype=tf.float32
            )

            decision_policy_losses = []
            decision_value_losses = []

            for decision in episode["trajectory"]:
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
                    reward - predicted_value
                )

                policy_loss = (
                    -chosen_log_prob * advantage
                )

                value_loss = tf.square(
                    reward - predicted_value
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

    args = parser.parse_args()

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

        value_start = Path(
            str(starting_path).replace(
                ".weights.h5",
                "_value.weights.h5"
            )
        )

        if value_start.is_file():
            learner.value_model.load_weights(
                str(value_start)
            )
            print(f"Loaded value model: {value_start}")
        else:
            print(
                "No value checkpoint found. "
                "Value model starts untrained."
            )


    # Ensure that the opponents that are snapshots do not change
    snapshots = deque(maxlen=5)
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
            "remaining_players": episode["remaining_players"]
        })

        print(
            f"Game {game_number}/{args.games}: "
            f"seat {episode['seat']} | "
            f"{episode['outcome']} | "
            f"{episode['turns']} turns | "
            f"{episode['neural_decisions']} decisions",
            flush=True
        )

        if (
            len(batch) == args.batch_size
            or game_number == args.games
        ):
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

            print(
                f"  Update: {loss} | "
                f"policy={output_path} | "
                f"value={value_output_path}",
                flush=True
            )

            batch.clear()

        # Bring a new frozen opponent in
        if game_number % args.snapshot_every == 0:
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
                "remaining_players",
            ]
        )

        writer.writeheader()
        writer.writerows(results)

    print(f"Results saved to {csv_path}")


if __name__ == "__main__":
    main()
