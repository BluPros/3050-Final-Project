import json

from game.cards import Card
from game.player import Player


class GameSnapshotMixin:
    """Serialize and restore game state."""

    @classmethod
    def from_dict(cls, data):
        game = cls()

        game.phase = data["game"]["phase"]
        game.current_player_index = data["game"]["current_player_index"]
        game.game_started = data["game"]["game_started"]
        game.winner_id = data["game"]["winner_id"]
        game.fortified_this_turn = data["game"]["fortified_this_turn"]
        game.pending_conquest = data["game"]["pending_conquest"]
        for name, t in data["territories"].items():
            game.territories[name].owner_id = t["owner_id"]
            game.territories[name].troops = t["troops"]

        for p in data["players"]:
            p = dict(p)

            setup_armies = p.pop("setup_armies")
            cards = p.pop("cards")

            p["color"] = tuple(p["color"])

            player = Player(**p)
            player.cards = [Card(**c) for c in cards]

            game.setup_armies[player.player_id] = setup_armies
            game.players.append(player)

        game.card_deck = [Card(**c) for c in data["cards"]["deck"]]
        game.card_discard = [Card(**c) for c in data["cards"]["discard"]]
        game.card_trades = data["cards"]["trades"]
        game.card_drawn_this_turn = data["cards"]["drawn"]
        game.captured_this_turn = data["cards"]["captured"]
        game.territory_bonus_used = data["cards"]["territory_bonus_used"]

        return game

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as game_file:
            return cls.from_dict(json.load(game_file))

    def state_snapshot(self):
        """Returns a full state snapshot, including private hands and deck order.
        This exports data only; it does not save, load, or synchronize a game."""

        game = {
            "game_started": self.game_started,
            "current_player_index": self.current_player_index,
            "phase": self.phase,
            "winner_id": self.winner_id,
            "pending_conquest": dict(self.pending_conquest) if self.pending_conquest else None,
            "fortified_this_turn":self.fortified_this_turn
        }

        players = [
            {
                "player_id": player.player_id,
                "is_bot": player.is_bot,
                "difficulty": player.difficulty,
                "eliminated": player.eliminated,
                "name": player.name,
                "color": list(player.color),
                "territories": list(player.territories),
                "reinforcements": player.reinforcements,
                "setup_armies": self.setup_armies[player.player_id],
                "cards": [
                    card.to_dict()
                    for card in player.cards
                ]
            }
            for player in self.players
        ]

        territories = {
            name: {
                "owner_id": territory.owner_id,
                "troops": territory.troops
            }
            for name, territory in self.territories.items()
        }

        cards = {
            "deck": [
                card.to_dict()
                for card in self.card_deck
            ],
            "discard": [
                card.to_dict()
                for card in self.card_discard
            ],
            "trades": self.card_trades,
            "captured": self.captured_this_turn,
            "drawn": self.card_drawn_this_turn,
            "territory_bonus_used": self.territory_bonus_used
        }

        return {
            "game": game,
            "players": players,
            "territories": territories,
            "cards": cards
        }
