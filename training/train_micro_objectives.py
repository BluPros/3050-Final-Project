import argparse
import random
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import keras
import tensorflow as tf

from training.micro_objectives import (
    create_continent_scenario,
    create_elimination_scenario,
    create_control_scenario,
    play_continent_episode
)
from training.observations import encode_board
from training.neural_policy import NeuralPolicy
from training.policy_updates import update_policy


def collect_episode(policy, seed, objective="continent"):
    """Collect one continent acquisition training episode."""

    random.seed(seed)

    policy.training = True
    policy.attack_trajectory = []

    def choose(game):
        # Connect the previous decision to the board
        if policy.attack_trajectory:
            previous = policy.attack_trajectory[-1]

            previous["next_board"] = encode_board(game, 0)
            previous["done"] = False
            previous["has_next_decision"] = True

        return policy.choose_attack(game)

    with redirect_stdout(StringIO()):
        if objective == "elimination":
            game = create_elimination_scenario(seed)

        elif objective == "control":
            game = create_control_scenario(seed)

        else:
            game = create_continent_scenario(seed)

        success, count = play_continent_episode(
            game, choose, objective=objective
        )

    trajectory = list(policy.attack_trajectory)

    assert len(trajectory) == count

    reward = 1.0 if success else -1.0

    # Every episode ends with a outcome.
    last = trajectory[-1]

    last["next_board"] = encode_board(game, 0)
    last["done"] = True
    last["has_next_decision"] = False
    last["reward"] = reward

    assert all(
        d["reward"] == 0.0
        for d in trajectory[:-1]
    )

    assert all(
        not d["done"]
        for d in trajectory[:-1]
    )

    policy.attack_trajectory = []

    return {
        "attack_trajectory": trajectory,
        "deployment_trajectory": [],
        "reward": reward,
        "terminated": True,
        "truncated": False,
        "success": success,
    }


def evaluate(policy, games=120, seed=10000, objective="continent"):
    """Evaluate without changing network weights."""

    policy.training = False
    policy.explore = True

    tf.random.set_seed(seed)

    successes = 0
    decisions = 0

    for i in range(games):
        episode_seed = seed + i
        random.seed(episode_seed)

        with redirect_stdout(StringIO()):
            if objective == "elimination":
                game = create_elimination_scenario(episode_seed)

            elif objective == "control":
                game = create_control_scenario(episode_seed)

            else:
                game = create_continent_scenario(episode_seed)

            success, count = play_continent_episode(
                game, policy.choose_attack, objective=objective
            )

        successes += int(success)
        decisions += count

    return {
        "successes": successes,
        "games": games,
        "success_rate": successes / games,
        "average_decisions": decisions / games,
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--games", type=int, default=1000)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20000)

    parser.add_argument(
        "--output",
        default="training/checkpoints/micro_continent.weights.h5"
    )

    parser.add_argument(
        "--objective",
        choices=["continent", "elimination", "control"],
        default="continent"
    )

    parser.add_argument(
        "--init",
        default=None
    )

    parser.add_argument(
        "--resume-value",
        action="store_true"
    )

    args = parser.parse_args()

    if args.games < 1 or args.batch_size < 1:
        parser.error("Games and batch size must be positive")

    if not args.output.endswith(".weights.h5"):
        parser.error("Output must end in .weights.h5")

    # Match the seed to the benchmark
    keras.utils.set_random_seed(10000)

    policy = NeuralPolicy()
    if args.init:
        policy.model.load_weights(args.init)

        print(
            "Loaded attack checkpoint:",
            args.init,
            flush=True
        )

        if args.resume_value:
            value_path = args.init.replace(
                ".weights.h5",
                "_value.weights.h5"
            )

            policy.value_model.load_weights(value_path)

            print("Loaded value checkpoint:", value_path, flush=True)
        else:
            print("Value model starts fresh.", flush=True)

    initial_attack_weights = policy.model.get_weights()
    initial_value_weights = policy.value_model.get_weights()
    initial_deployment_weights = policy.deployment_model.get_weights()

    evaluation_seeds = {
        "continent": 10000,
        "elimination": 40000,
        "control": 80000,
    }

    baseline = evaluate(
        policy,
        seed=evaluation_seeds[args.objective],
        objective=args.objective
    )

    print("Before training:", baseline, flush=True)

    if args.objective == "elimination":
        print(
            "Continent baseline:",
            evaluate(policy, objective="continent"),
            flush=True
        )

        if args.objective == "control":
            print(
                "Continent baseline:",
                evaluate(policy, seed=10000, objective="continent"),
                flush=True
            )

            print(
                "Elimination baseline:",
                evaluate(policy, seed=40000, objective="elimination"),
                flush=True
            )

    tf.random.set_seed(args.seed)

    batch = []
    total_successes = 0
    recent_successes = 0
    recent_games = 0

    for i in range(1, args.games + 1):
        episode = collect_episode(
            policy,
            args.seed + i - 1,
            objective=args.objective
        )

        batch.append(episode)

        total_successes += int(episode["success"])
        recent_successes += int(episode["success"])
        recent_games += 1

        if len(batch) == args.batch_size or i == args.games:
            loss = update_policy(
                policy,
                batch
            )

            batch.clear()

            if i % (args.batch_size * 10) == 0 or i == args.games:
                print(
                    f"Episode {i}/{args.games} | "
                    f"Recent success: "
                    f"{recent_successes}/{recent_games} | "
                    f"Total successes: {total_successes} | "
                    f"Loss: {loss}",
                    flush=True
                )

                recent_successes = 0
                recent_games = 0

    final = evaluate(
        policy,
        seed=evaluation_seeds[args.objective],
        objective=args.objective
    )

    print("After training:", final, flush=True)

    if args.objective == "elimination":
        print(
            "Continent retention:",
            evaluate(policy, objective="continent"),
            flush=True
        )

    if args.objective == "control":
        print(
            "Continent skill retention:",
            evaluate(policy, seed=10000, objective="continent"),
            flush=True
        )

        print(
            "Elimination skill retention:",
            evaluate(policy, seed=40000, objective="elimination"),
            flush=True
        )


    attack_changed = any(
        (before != after).any()
        for before, after in zip(
            initial_attack_weights,
            policy.model.get_weights()
        )
    )

    value_changed = any(
        (before != after).any()
        for before, after in zip(
            initial_value_weights,
            policy.value_model.get_weights()
        )
    )

    deployment_changed = any(
        (before != after).any()
        for before, after in zip(
            initial_deployment_weights,
            policy.deployment_model.get_weights()
        )
    )

    print("Attack weights changed:", attack_changed)
    print("Value weights changed:", value_changed)
    print("Deployment weights changed:", deployment_changed)

    assert attack_changed
    assert value_changed
    assert not deployment_changed

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    policy.model.save_weights(str(output))

    policy.value_model.save_weights(
        str(output).replace(
            ".weights.h5",
            "_value.weights.h5"
        )
    )

    print("Saved checkpoint:", output)


if __name__ == "__main__":
    main()
