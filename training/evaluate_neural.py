import argparse
import csv
import random
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import tensorflow as tf

import constants
from game.bot_ai import BotAI
from game.game_state import Game
from simulation import (
    MAX_ACTIONS,
    MAX_TURNS,
    perform_action,
)
from training.neural_bot import NeuralBot
from training.neural_policy import NeuralPolicy


MATCHUPS = [
    ("easy", "medium"),
    ("medium", "hard"),
    ("hard", "hard"),
]

class EvaluationPolicy:
    """Select independent attack and deployment controllers."""

    def __init__(self, neural_policy, attack, deployment):
        self.neural_policy = neural_policy
        self.attack = attack
        self.deployment = deployment
        self.hard = BotAI(difficulty="hard")

    def choose_attack(self, game):
        if self.attack == "hard":
            return self.hard.choose_attack(game)

        return self.neural_policy.choose_attack(game)

    def choose_deployment(self, game):
        if self.deployment == "hard":
            action = self.hard.choose_deployment(game)
            return action[0] if action is not None else None

        return self.neural_policy.choose_deployment(game)

def create_evaluation_game(policy, opponents, neural_seat):
    """Create three players with Neural occupying one chosen seat."""

    game = Game()
    difficulties = list(opponents)
    difficulties.insert(neural_seat, "neural")

    for seat, difficulty in enumerate(difficulties):
        game.add_player(
            name=f"{difficulty.capitalize()} Bot {seat + 1}",
            color=constants.PLAYER_COLORS[seat],
            is_bot=True,
            difficulty=difficulty,
        )

    if not game.start_setup():
        raise RuntimeError("Could not start the evaluation game.")

    bots = {}

    for player in game.players:
        if player.difficulty == "neural":
            bots[player.player_id] = NeuralBot(policy=policy)
        else:
            bots[player.player_id] = BotAI(
                difficulty=player.difficulty
            )

    neural_id = game.players[neural_seat].player_id

    return game, bots, neural_id


def count_territories(game, player_id):
    return sum(
        territory.owner_id == player_id
        for territory in game.territories.values()
    )


def evaluate_game(policy, opponents, game_number, seat, seed):
    """Run one match without training the neural network."""

    random.seed(seed)

    game, bots, neural_id = create_evaluation_game(
        policy, opponents, seat
    )

    turns = 0
    actions = 0
    attack_count = 0
    eliminated = False

    # Diagnostic counters for evaluating how the neural network performs in battles
    battle_stats = {
        "attempts": 0,
        "captures": 0,
        "attacker_losses": 0,
        "defender_losses": 0,
        "attacks_vs_stronger": 0,
        "dice_1": 0,
        "dice_2": 0,
        "dice_3": 0,
        "total_attacker_troops": 0,
        "total_defender_troops": 0,
    }


    with redirect_stdout(StringIO()):
        while (
            game.phase != "game_over"
            and turns < MAX_TURNS
            and actions < MAX_ACTIONS
        ):

            previous_phase = game.phase
            acting_player_id = game.current_player.player_id

            # Track the Neural bot's decision counter before the action.
            decisions_before = bots[neural_id].attack_decisions

            attack_count = perform_action(
                game, bots, attack_count
            )

            actions += 1

            # Inspect attacks made by the neural bot
            if (
                previous_phase == "attack"
                and acting_player_id == neural_id
                and bots[neural_id].attack_decisions > decisions_before
                and bots[neural_id].last_attack is not None
            ):
                result = game.last_attack

                if result is not None:
                    source = game.territories[result["source"]]
                    target = game.territories[result["destination"]]

                    # Reevaluate troop counts before the battle.
                    source_before = (
                        source.troops + result["attacker_losses"]
                    )

                    target_before = (
                        target.troops + result["defender_losses"]
                    )

                    dice_used = len(result["attack_roll"])

                    battle_stats["attempts"] += 1

                    if result["conquered"]:
                        battle_stats["captures"] += 1

                    battle_stats["attacker_losses"] += (
                        result["attacker_losses"]
                    )

                    battle_stats["defender_losses"] += (
                        result["defender_losses"]
                    )

                    battle_stats["total_attacker_troops"] += (
                        source_before
                    )

                    battle_stats["total_defender_troops"] += (
                        target_before
                    )

                    if source_before <= target_before:
                        battle_stats["attacks_vs_stronger"] += 1

                    if dice_used in (1, 2, 3):
                        battle_stats[f"dice_{dice_used}"] += 1


            if previous_phase == "fortify":
                turns += 1

            # Stop the game after neural is eliminated
            if (
                game.game_started
                and count_territories(game, neural_id) == 0
            ):
                eliminated = True
                break

    territories = count_territories(game, neural_id)

    if game.winner_id == neural_id:
        outcome = "win"
        stop_reason = "victory"
    elif eliminated or territories == 0:
        outcome = "loss"
        stop_reason = "eliminated"
    elif game.winner_id is not None:
        outcome = "loss"
        stop_reason = "opponent_victory"
    else:
        outcome = "draw"
        stop_reason = (
            "turn_limit" if turns >= MAX_TURNS
            else "action_limit"
        )

    neural_bot = bots[neural_id]

    return {
        "game": game_number,
        "opponents": "+".join(opponents),
        "neural_seat": seat + 1,
        "outcome": outcome,
        "stop_reason": stop_reason,
        "turns": turns,
        "actions": actions,
        "neural_decisions": neural_bot.attack_decisions,
        "attack_attempts": neural_bot.attack_attempts,
        "attack_stops": neural_bot.attack_stops,
        "stop_rate": round(
            neural_bot.attack_stops /
            max(neural_bot.attack_decisions, 1),
            3
        ),
        "neural_territories": territories,
        "winner": (
            game.get_player(game.winner_id).name
            if game.winner_id is not None
            else "No winner"
        ),
        # Battle statistics for evaluating the neural bot's performance
        "battles": battle_stats["attempts"],
        "captures": battle_stats["captures"],
        "attacker_losses": battle_stats["attacker_losses"],
        "defender_losses": battle_stats["defender_losses"],
        "attacks_vs_stronger": battle_stats["attacks_vs_stronger"],
        "dice_1": battle_stats["dice_1"],
        "dice_2": battle_stats["dice_2"],
        "dice_3": battle_stats["dice_3"],
        "capture_rate": round(
            battle_stats["captures"] /
            max(battle_stats["attempts"], 1),
            3
        ),
        "average_attacking_army": round(
            battle_stats["total_attacker_troops"] /
            max(battle_stats["attempts"], 1),
            2
        ),
        "average_defending_army": round(
            battle_stats["total_defender_troops"] /
            max(battle_stats["attempts"], 1),
            2
        ),

    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--games-per-matchup", type=int, default=10
    )
    parser.add_argument(
        "--weights",
        default="training/checkpoints/selfplay_v2.weights.h5"
    )
    parser.add_argument(
        "--output",
        default="training/evaluation_v2.csv"
    )
    parser.add_argument("--seed", type=int, default=42)

    parser.add_argument(
    "--attack-controller",
    choices=["neural", "hard"],
    default="neural"
)

    parser.add_argument(
        "--deployment-controller",
        choices=["neural", "hard"],
        default="neural"
    )

    args = parser.parse_args()

    if args.games_per_matchup < 1:
        parser.error("--games-per-matchup must be positive")

    weights = Path(args.weights)

    if not weights.is_file():
        parser.error(f"Checkpoint not found: {weights}")

    random.seed(args.seed)
    tf.random.set_seed(args.seed)

    policy = NeuralPolicy()
    policy.model.load_weights(str(weights))

    deployment_weights = Path(
        str(weights).replace(
            ".weights.h5",
            "_deployment.weights.h5"
        )
    )

    if args.deployment_controller == "neural" and deployment_weights.is_file():
        policy.deployment_model.load_weights(
            str(deployment_weights)
        )
        print(f"Loaded deployment policy: {deployment_weights}")
    elif args.deployment_controller == "neural":
        raise FileNotFoundError(
            f"Deployment checkpoint not found: {deployment_weights}"
        )

    # Disable training and exploration for evaluation
    policy.training = False
    policy.explore = False
    policy.attack_trajectory = []
    policy.deployment_trajectory = []

    policy = EvaluationPolicy(
        neural_policy=policy,
        attack=args.attack_controller,
        deployment=args.deployment_controller
    )

    print(
        f"Attack controller: {args.attack_controller} | "
        f"Deployment controller: {args.deployment_controller}"
    )

    print(f"Loaded Neural policy: {weights}")

    results = []
    game_number = 0

    for opponents in MATCHUPS:
        for matchup_index in range(args.games_per_matchup):
            game_number += 1

            # Rotate seats across the evaluation games to ensure fairness
            seat = (game_number - 1) % 3

            result = evaluate_game(
                policy,
                opponents,
                game_number,
                seat,
                args.seed + game_number
            )

            results.append(result)

            print(
                f"Game {game_number}: "
                f"Neural vs {result['opponents']} | "
                f"seat {result['neural_seat']} | "
                f"{result['outcome']} | "
                f"{result['turns']} turns | "
                f"{result['neural_territories']} territories",
                flush=True
            )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    with output.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file, fieldnames=list(results[0].keys())
        )
        writer.writeheader()
        writer.writerows(results)

    print("\nEVALUATION SUMMARY")

    for opponents in MATCHUPS:
        name = "+".join(opponents)

        subset = [
            row for row in results
            if row["opponents"] == name
        ]

        counts = Counter(
            row["outcome"] for row in subset
        )

        average_territories = (
            sum(row["neural_territories"] for row in subset)
            / len(subset)
        )

        print(
            f"{name}: "
            f"{counts['win']} wins, "
            f"{counts['loss']} losses, "
            f"{counts['draw']} draws | "
            f"avg territories: {average_territories:.1f}"
        )

    print(f"\nResults saved to {output}")


if __name__ == "__main__":
    main()
