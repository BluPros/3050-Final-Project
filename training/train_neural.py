import argparse
import csv
import os
import random
from contextlib import redirect_stdout
from io import StringIO

import tensorflow as tf

from simulation import (
    MAX_ACTIONS,
    MAX_TURNS,
    MAX_ATTACKS_PER_TURN,
    create_game,
    perform_action,
)

from training.neural_policy import NeuralPolicy

GAMMA = 0.995 # Discount factor for future rewards
CAPTURE_REWARD = 0.3
ENEMY_TROOP_REWARD = 0.03
OWN_TROOP_PENALTY = 0.04

def play_game(policy, max_decisions=48, train=True):
    """Play one game with the shared neural policy."""
    game, bots = create_game(include_neural=True)

    neural_player = next(
        player
        for player in game.players
        if player.difficulty == "neural"
    )

    neural_bot = bots[neural_player.player_id]

    # Reuse the same model instead of creating a new one.
    neural_bot.policy = policy

    stats = {
        "captures": 0,
        "enemy_troops_eliminated": 0,
        "own_troops_lost": 0,
        "stops": 0,
    }

    policy.attack_trajectory = []
    policy.deployment_trajectory = []
    policy.training = train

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
                current_player_id = game.current_player.player_id

                # Only reward for actual neural attack decisions
                neural_attack = (
                    previous_phase == "attack"
                    and current_player_id == neural_player.player_id
                    and game.pending_conquest is None
                    and attack_count <= MAX_ATTACKS_PER_TURN
                )

                before_troops = {}
                previous_decisions = 0

                if neural_attack:
                    before_troops = {
                        name: territory.troops
                        for name, territory in game.territories.items()
                    }
                    previous_decisions = len(policy.attack_trajectory)


                attack_count = perform_action(game, bots, attack_count)

                actions += 1

                if previous_phase == "fortify":
                    turns += 1

                if not neural_attack:
                    continue

                selected_action = neural_bot.last_attack

                if selected_action is None:
                    stats["stops"] += 1
                    continue

                source_name, target_name, _ = selected_action

                source = game.territories[source_name]
                target = game.territories[target_name]

                own_losses = max(
                    0,
                    before_troops[source_name] - source.troops
                )
                enemy_losses = max(
                    0,
                    before_troops[target_name] - target.troops
                )

                stats["own_troops_lost"] += own_losses
                stats["enemy_troops_eliminated"] += enemy_losses

                conquest = game.pending_conquest

                captured = (
                    conquest is not None
                    and conquest["destination"] == target_name
                )

                if captured:
                    stats["captures"] += 1

                reward = (
                    enemy_losses * ENEMY_TROOP_REWARD
                    - own_losses * OWN_TROOP_PENALTY
                )

                if captured:
                    reward += CAPTURE_REWARD

                if train and len(policy.attack_trajectory) > previous_decisions:
                    policy.attack_trajectory[-1]["reward"] = reward

    finally:
        policy.training = False

    # Calculate reward to give the neural network based on the game outcome.
    if game.winner_id == neural_player.player_id:
        terminal_reward = 1.0
        outcome = "win"
    elif game.winner_id is None:
        terminal_reward = 0.0
        outcome = "draw"
    else:
        terminal_reward = -1.0
        outcome = "loss"

    # work backwards from the final outcome of
    # the game to assign discounted rewards to each decision.
    running_return = terminal_reward
    experiences = []

    for decision in reversed(policy.attack_trajectory):
        running_return = decision["reward"] + GAMMA * running_return

        experiences.append(
            {
                "features": decision["features"],
                "chosen_index": decision["chosen_index"],
                "return": running_return,
            }
        )

    experiences.reverse()

    # Limit the number of decisions per game used in training to avoid memory issues.
    if len(experiences) > max_decisions:
        experiences = random.sample(
            experiences, max_decisions
        )

    policy.attack_trajectory = []

    return {
        "trajectory": experiences,
        "reward": terminal_reward,
        "outcome": outcome,
        "turns": turns,
        "actions": actions,
        "neural_decisions": neural_bot.attack_decisions,
        "last_attack": neural_bot.last_attack,
        "captures": stats["captures"],
        "enemy_troops_eliminated": stats["enemy_troops_eliminated"],
        "own_troops_lost": stats["own_troops_lost"],
        "stops": stats["stops"],
        "final_territories": sum(
            territory.owner_id == neural_player.player_id
            for territory in game.territories.values()
        ),
    }


def update_policy(policy, games):
    """Update the weights for the model."""
    experiences = []

    for game in games:
        experiences.extend(game["trajectory"])

    if not experiences:
        return None

    # Emphasize decisions that did better than others
    returns = tf.constant(
        [
            experience["return"]
            for experience in experiences
        ],
        dtype=tf.float32
    )

    baseline = getattr(policy, "reward_baseline", 0.0)

    with tf.GradientTape() as tape:
        losses = []

        for experience in experiences:
            inputs = tf.convert_to_tensor(
                experience["features"],
                dtype=tf.float32
            )

            logits = tf.squeeze(
                policy.model(inputs, training=True),
                axis=-1
            )

            log_probs = tf.nn.log_softmax(logits)

            chosen_log_prob = log_probs[experience["chosen_index"]]

            advantage = experience["return"] - baseline

            losses.append(-advantage * chosen_log_prob)
        loss = tf.reduce_mean(tf.stack(losses))

    gradients = tape.gradient(loss, policy.model.trainable_variables)

    pairs = [
        (gradient, variable)
        for gradient, variable in zip(
            gradients, policy.model.trainable_variables
        )
        if gradient is not None
    ]

    if not pairs:
        return None

    clipped, _ = tf.clip_by_global_norm(
        [gradient for gradient, _ in pairs],
        1.0
    )

    policy.optimizer.apply_gradients(
        zip(
            clipped,
            [variable for _, variable in pairs]
        )
    )

    # Update the baseline for future advantage calculations.
    batch_mean = sum(returns) / len(returns)
    policy.reward_baseline = 0.9 * baseline + 0.1 * batch_mean

    return float(loss.numpy())


def evaluate_checkpoint(policy, games=10, max_decisions=48, seed=12345):
    """Evaluate a model on the same game conditions as training to remove
    randomness from the evaluation."""
    saved_random_state = random.getstate()

    wins = 0
    draws = 0
    total_captures = 0
    total_enemy_losses = 0
    total_own_losses = 0

    try:
        for index in range(games):
            random.seed(seed + index)

            game = play_game(
                policy,
                max_decisions=max_decisions,
                train=False
            )

            if game["outcome"] == "win":
                wins += 1
            elif game["outcome"] == "draw":
                draws += 1

            total_enemy_losses += game["enemy_troops_eliminated"]
            total_own_losses += game["own_troops_lost"]
            total_captures += game["captures"]
    finally:
        random.setstate(saved_random_state)

    troop_balance = total_enemy_losses - total_own_losses
    score = (wins, draws, total_captures, troop_balance)

    print(
        f"Checkpoint evaluation: "
        f"{wins}/{games} wins | "
        f"{draws} draws | "
        f"{total_captures} captures | "
        f"Troop balance: {troop_balance}",
        flush=True
    )
    return score

def main():
    """Train, save the model, and evaluate its performance."""
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--games", type=int, default=4
    )
    parser.add_argument(
        "--batch-size", type=int, default=4
    )
    parser.add_argument(
        "--evaluate", type=int, default=0
    )
    parser.add_argument(
        "--max-decisions", type=int, default=48
    )
    parser.add_argument(
        "--checkpoint",
        default="training/checkpoints/neural.weights.h5"
    )
    parser.add_argument(
        "--output",
        default="training/training_results.csv"
    )
    parser.add_argument(
        "--resume", action="store_true"
    )
    parser.add_argument(
        "--seed", type=int, default=42
    )
    parser.add_argument(
        "--eval-every", type=int, default=10
    )
    parser.add_argument(
        "--best-checkpoint", default="training/checkpoints/neural_best_v2.weights.h5"
    )

    args = parser.parse_args()

    if args.eval_every < 1:
        parser.error("--eval-every must be at least 1")

    # Validate arguments
    if args.games < 0:
        parser.error("--games cannot be negative")

    if args.batch_size < 1 or args.max_decisions < 1:
        parser.error("Batch size and decision cap must be positive")

    if args.games == 0 and args.evaluate < 1:
        parser.error("Specify training or evaluation games")

    random.seed(args.seed)
    tf.random.set_seed(args.seed)

    # This policy stays alive across every training game.
    policy = NeuralPolicy()

    # Resume from checkpoint if requested.
    if args.resume:
        if not os.path.isfile(args.checkpoint):
            parser.error(
                f"Missing checkpoint: {args.checkpoint}"
            )

        policy.model.load_weights(args.checkpoint)

        print(
            f"Resumed weights from {args.checkpoint}"
        )

    # Create directories for checkpoint and output files if they don't exist.
    os.makedirs(
        os.path.dirname(
            os.path.abspath(args.checkpoint)
        ),
        exist_ok=True
    )

    os.makedirs(
        os.path.dirname(
            os.path.abspath(args.output)
        ),
        exist_ok=True
    )

    # Make the starting model the best existing model
    # any subsequent checkpoint must outperform this model
    # to replace it
    os.makedirs(
        os.path.dirname(
            os.path.abspath(args.best_checkpoint)
        ),
        exist_ok=True
    )

    print("Evaluating initial checkpoint...")

    best_score = evaluate_checkpoint(
        policy,
        games=10,
        max_decisions=args.max_decisions,
    )

    policy.model.save_weights(
        args.best_checkpoint
    )



    results = []
    batch = []

    # Training games are played first, then evaluation games.
    for game_number in range(1, args.games + 1):
        game = play_game(
            policy,
            args.max_decisions,
            train=True
        )

        batch.append(game)

        results.append({
            "game": game_number,
            "mode": "training",
            "outcome": game["outcome"],
            "turns": game["turns"],
            "actions": game["actions"],
            "neural_decisions": game["neural_decisions"],
        })

        print(
            f"Train {game_number}/{args.games}: "
            f"{game['outcome']} | "
            f"{game['turns']} turns | "
            f"{game['neural_decisions']} neural decisions"
            f" | captures: {game['captures']}"
            f" | enemy troops eliminated: {game['enemy_troops_eliminated']}"
            f" | own troops lost: {game['own_troops_lost']}"
            f" | stops: {game['stops']}",
            flush=True
        )

        # Train after each batch.
        if (
            len(batch) == args.batch_size
            or game_number == args.games
        ):
            loss = update_policy(policy, batch)

            policy.model.save_weights(
                args.checkpoint
            )

            if (
                game_number % args.eval_every == 0
                or game_number == args.games
            ):
                current_score = evaluate_checkpoint(
                    policy,
                    games=10,
                    max_decisions=args.max_decisions
                )

                if current_score > best_score:
                    best_score = current_score

                    policy.model.save_weights(args.best_checkpoint)
                    print(
                            f"New best model saved: "
                            f"{args.best_checkpoint}",
                            flush=True
                    )

            print(
                f"  Update: loss={loss} | "
                f"checkpoint={args.checkpoint}",
                flush=True
            )

            batch.clear()

    # Evaluation does not update weights.
    for test_number in range(1, args.evaluate + 1):
        game = play_game(
            policy,
            args.max_decisions,
            train=False
        )

        results.append({
            "game": test_number,
            "mode": "evaluation",
            "outcome": game["outcome"],
            "turns": game["turns"],
            "actions": game["actions"],
            "neural_decisions": game["neural_decisions"],
        })

        print(
            f"Evaluate {test_number}/{args.evaluate}: "
            f"{game['outcome']} | "
            f"{game['neural_decisions']} neural decisions",
            flush=True
        )

    with open(
        args.output,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "game",
                "mode",
                "outcome",
                "turns",
                "actions",
                "neural_decisions",
            ]
        )

        writer.writeheader()
        writer.writerows(results)

    print(
        f"Results saved to {args.output}"
    )



    return results
if __name__ == "__main__":
    main()
