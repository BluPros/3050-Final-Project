import random

import tensorflow as tf

from training.neural_policy import balance_attack_logits
from training.observations import OBSERVATION_SIZE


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
