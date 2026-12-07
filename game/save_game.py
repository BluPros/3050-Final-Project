import os
import json

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE_DIR = os.path.join(PROJECT_ROOT, "saves")
DEFAULT_SAVE = os.path.join(SAVE_DIR, "savegame.json")

def can_save(game):
    player = game.current_player
    return (
        game.game_started
        and game.winner_id is None
        and game.pending_conquest is None
        and not player.is_bot
    )

def save_game(game, path=DEFAULT_SAVE):
    if not can_save(game):
        return False

    os.makedirs(os.path.dirname(path), exist_ok=True)

    tmp_path = path + ".tmp"

    with open(tmp_path, "w", encoding="utf-8") as tmp:
        json.dump(game.state_snapshot(), tmp)

    os.replace(tmp_path, path)

    return True

def delete_save():
    if os.path.exists(DEFAULT_SAVE):
        os.remove(DEFAULT_SAVE)
