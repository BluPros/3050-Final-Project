
import tensorflow as tf

from training.observations import (
    OBSERVATION_SIZE,
    ACTION_SIZE,
    encode_state_action,
    legal_attack_actions,
    legal_deployment_actions,
    encode_deployment_action,
    encode_board,
    encode_action,
)

INPUT_SIZE = OBSERVATION_SIZE + ACTION_SIZE


def create_model():
    """Create a neural network that scores possible attacks."""
    return tf.keras.Sequential([
        tf.keras.Input(shape=(INPUT_SIZE,)),
        tf.keras.layers.Dense(128, activation="relu"),
        tf.keras.layers.Dense(64, activation="relu"),
        tf.keras.layers.Dense(1)
    ])


def create_value_model():
    """
    Going to use a value model to evaluate the outcome of the current board position
    """
    return tf.keras.Sequential([
        tf.keras.Input(shape=(OBSERVATION_SIZE,)),
        tf.keras.layers.Dense(128, activation="relu"),
        tf.keras.layers.Dense(64, activation="relu"),
        tf.keras.layers.Dense(1, activation="tanh"),
    ])


DEPLOYMENT_INPUT_SIZE = (OBSERVATION_SIZE + 42)


def create_deployment_model():
    """Score legal reinforcement destinations."""
    return tf.keras.Sequential([
        tf.keras.Input(shape=(DEPLOYMENT_INPUT_SIZE,)),
        tf.keras.layers.Dense(128, activation="relu"),
        tf.keras.layers.Dense(64, activation="relu"),
        tf.keras.layers.Dense(1),
    ])


def balance_attack_logits(logits):
    """Balance stop versus attack regardless of action count."""
    if logits.shape[0] is not None and logits.shape[0] <= 1:
        return logits

    attack_count = tf.cast(
        tf.shape(logits)[0] - 1,
        tf.float32
    )

    adjusted_stop = logits[0:1] + tf.math.log(
        attack_count
    )

    return tf.concat(
        [adjusted_stop, logits[1:]],
        axis=0
    )


class NeuralPolicy:
    """Use the neural network to score legal Risk attacks."""

    def __init__(self):
        self.model = create_model()
        self.value_model = create_value_model()
        self.deployment_model = create_deployment_model()

        self.deployment_optimizer = tf.keras.optimizers.Adam(
            learning_rate=0.0001
        )

        self.value_optimizer = tf.keras.optimizers.Adam(
            learning_rate=0.0001
        )

        self.optimizer = tf.keras.optimizers.Adam(
            learning_rate=0.0001
        )
        self.training = False
        self.explore = False
        self.attack_trajectory = []
        self.deployment_trajectory = []

    def action_scores(self, game):
        """Return legal attacks and their network scores."""
        actions = legal_attack_actions(game)

        if not actions:
            return [], None

        board_features = encode_board(game)

        features = [
            board_features + encode_action(action, game)
            for action in actions
        ]

        inputs = tf.convert_to_tensor(
            features,
            dtype=tf.float32
        )

        scores = self.model(inputs, training=False)

        return actions, tf.squeeze(scores, axis=-1)

    def choose_attack(self, game):
        """Choose the highest-scoring legal attack using the attack network."""
        actions = legal_attack_actions(game)

        if not actions:
            return None

        board_features = encode_board(game)

        features = [
            board_features + encode_action(action, game)
            for action in actions
        ]

        inputs = tf.convert_to_tensor(features, dtype=tf.float32)
        scores = tf.squeeze(self.model(inputs, training=False), axis=-1)
        scores = balance_attack_logits(scores)

        if len(actions) == 1:
            choice = 0

            if self.training:
                self.attack_trajectory.append({
                    "features": features,
                    "chosen_index": choice,
                    "action": None,
                    "reward": 0.0,
                })

            return None

        # Defines a training and evaluation mode
        # crucial for the reinforcement learning training loop
        if self.training or self.explore:
            # Sample a legal action using probabilities in the neural network
            choice = int(
                tf.random.categorical(
                    scores[None, :], 1
                )[0, 0]
            )
        else:
            stop_score = scores[0]
            attack_score = tf.reduce_logsumexp(scores[1:])

            if float(stop_score.numpy()) >= float(attack_score.numpy()):
                choice = 0
            else:
                choice = int(tf.argmax(scores[1:]).numpy()) + 1

        # Record experiences only for the network that is learning
        if self.training:
            self.attack_trajectory.append({
                "features": features,
                "chosen_index": choice,
                "action": actions[choice],
                "reward": 0.0,
            })

        return actions[choice]


    def choose_deployment(self, game):
        """Use the deployment network to select a territory."""
        actions = legal_deployment_actions(game)

        if not actions:
            return None

        board_features = encode_board(game)

        features = [
            board_features + encode_deployment_action(name)
            for name in actions
        ]

        inputs = tf.convert_to_tensor(
            features, dtype=tf.float32
        )

        scores = tf.squeeze(
            self.deployment_model(inputs, training=False),
            axis=-1
        )

        if self.training or self.explore:
            choice = int(
                tf.random.categorical(
                    scores[None, :], 1
                )[0, 0]
            )
        else:
            choice = int(tf.argmax(scores).numpy())

        if self.training:
            self.deployment_trajectory.append({
                "features": features,
                "chosen_index": choice,
            })

        return actions[choice]


    def evaluate_board(self, game):
        """Predict outcome value of the current board."""
        board = encode_board(game)

        inputs = tf.convert_to_tensor(
            [board],
            dtype=tf.float32
        )

        prediction = self.value_model(
            inputs,
            training=False
        )

        return float(prediction[0, 0].numpy())
