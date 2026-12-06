from pathlib import Path
from game.bot_ai import BotAI
from training.neural_policy import NeuralPolicy


class NeuralBot:
    """Use a neural policy for attacks and Hard AI for other phases."""

    #TODO: Consider using a neural network for all phases, not just attacks.

    def __init__(self, policy=None):
        self.heuristic = BotAI(difficulty="hard")
        self.policy = policy if policy is not None else NeuralPolicy()
        self.attack_decisions = 0
        self.attack_attempts = 0
        self.attack_stops = 0
        self.last_attack = None
        self.last_deployment = None

    def choose_deployment(self, game):
        """Choose reinforcement placement using the neural policy."""

        player = game.current_player

        if player.reinforcements <= 0:
            return None

        territory_name = self.policy.choose_deployment(game)

        if territory_name is not None:
            self.last_deployment = {
                "territory": territory_name,
                "troops": player.reinforcements,
            }

        if territory_name is None:
            return self.heuristic.choose_deployment(game)

        return territory_name, player.reinforcements


    def choose_attack(self, game):
        """Use the neural network to choose an attack."""
        self.attack_decisions += 1
        self.last_attack = self.policy.choose_attack(game)

        if self.last_attack is None:
            self.attack_stops += 1
        else:
            self.attack_attempts += 1
        return self.last_attack

    def choose_move_in(self, game):
        """Use Hard's conquest-movement strategy."""
        return self.heuristic.choose_move_in(game)

    def choose_fortification(self, game):
        """Use Hard's fortification strategy."""
        return self.heuristic.choose_fortification(game)

    def choose_card_trade(self, game):
        """Use Hard's card-trading strategy."""
        return self.heuristic.choose_card_trade(game)


class GameplayNeuralBot(NeuralBot):
    """Use the trained attack policy."""

    def __init__(self):
        super().__init__()

        weights = (
            Path(__file__).resolve().parent
            / "checkpoints"
            / "production_attack.weights.h5"
        )

        self.policy.model.load_weights(str(weights))
        self.policy.training = False
        self.policy.explore = False

        print(f"Loaded gameplay neural policy: {weights}")

    def choose_deployment(self, game):
        """Use heuristic reinforcement placement."""
        return self.heuristic.choose_deployment(game)
