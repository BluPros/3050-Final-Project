import pygame
from pygame_widgets.button import Button

import constants
from constants import (
    WHITE,
    BUTTON_COLOR,
    BUTTON_HOVER_COLOR,
    BACKGROUND_COLOR,
    TEXT_COLOR,
    PLAYER_ICON_COLOR,
    BOT_ICON_COLOR,
    ICON_X_POSITIONS,
)
from ui.player_icon import PlayerIcon
from ui.bot_icon import BotIcon
from ui.popups.error_popup import ErrorPopUp
from ui.popups.confirmation_popup import ConfirmationPopUp

class NewGameMenu:
    """Handles setup of players and bots"""
    def __init__(self, screen, on_exit, on_start):
        self.surface = screen
        self.on_exit = on_exit
        self.on_start = on_start
        self.players = []
        self.bots = []
        self.randomized_assignment = False
        self.custom_rgb_enabled = False
        self.widgets = self.create_widgets()
        self.hide_widgets()
        self.error_popup = ErrorPopUp(
            self.surface,
            on_close=self.show_widgets
        )
        self.confirmation_popup = ConfirmationPopUp(
            self.surface,
            on_close=self.show_widgets
        )

    def create_widgets(self):
        self.randomized_assignment_button = Button(
            self.surface, 500, 530, 280, 32,
            text="Random Territory Assignment: Off",
            onClick=self.toggle_randomized_assignment,
            inactiveColour=BUTTON_COLOR,
            pressedColour=WHITE,
            hoverColour=BUTTON_HOVER_COLOR,
            fontSize=14,
        )

        self.custom_rgb_button = Button(
            self.surface, 500, 570, 280, 32,
            text="Custom RGB (R, G, B): Off",
            onClick=self.toggle_custom_rgb,
            inactiveColour=BUTTON_COLOR,
            pressedColour=WHITE,
            hoverColour=BUTTON_HOVER_COLOR,
            fontSize=14,
        )

        buttons = [
            # remove player button
            Button(self.surface, 220, 220, 40, 40,
                   text="-", onClick=self.remove_player,
                   inactiveColour=BUTTON_COLOR,
                    pressedColour=WHITE,
                    hoverColour=BUTTON_HOVER_COLOR),
            # add Player Button
            Button(self.surface, 380, 220, 40, 40,
                   text="+", onClick=lambda: self.add_player(self.surface),
                   inactiveColour=BUTTON_COLOR,
                    pressedColour=WHITE,
                    hoverColour=BUTTON_HOVER_COLOR),
            # remove Bot Button
            Button(self.surface, 860, 220, 40, 40,
                   text="-", onClick=lambda: self.remove_bot(),
                   inactiveColour=BUTTON_COLOR,
                    pressedColour=WHITE,
                    hoverColour=BUTTON_HOVER_COLOR),
            # add Bot Button
            Button(self.surface, 1020, 220, 40, 40,
                   text="+", onClick=lambda: self.add_bot(self.surface),
                   inactiveColour=BUTTON_COLOR,
                    pressedColour=WHITE,
                    hoverColour=BUTTON_HOVER_COLOR),
            # Back Button
            Button(self.surface, 320, 640, 160, 60,
                   text="Back", onClick=self.back_to_main,
                   inactiveColour=BUTTON_COLOR,
                    pressedColour=WHITE,
                    hoverColour=BUTTON_HOVER_COLOR),
            # Confirm Button
            Button(self.surface, 800, 640, 160, 60,
                   text="Confirm", onClick=self.confirm,
                   inactiveColour=BUTTON_COLOR,
                    pressedColour=WHITE,
                    hoverColour=BUTTON_HOVER_COLOR),
            self.randomized_assignment_button,
            self.custom_rgb_button,
        ]
        return buttons

    def hide_widgets(self):
        for widget in self.widgets:
            widget.hide()

        for icon in self.players + self.bots:
            icon.left_color_button.hide()
            icon.right_color_button.hide()

            for rgb_input in icon.rgb_inputs:
                rgb_input.hide()

        for bot in self.bots:
            bot.difficulty_button.hide()

        for player in self.players:
            player.name_input.hide()


    def show_widgets(self):
        for widget in self.widgets:
            widget.show()

        for icon in self.players + self.bots:
            self.set_icon_color_controls(icon)

        for bot in self.bots:
            bot.difficulty_button.show()

        for player in self.players:
            player.name_input.show()

    def show_error_popup(self, message):
        self.hide_widgets()
        self.error_popup.show(message)

    def show_confirmation_popup(self, message):
        self.hide_widgets()
        self.confirmation_popup.show(message, self.start_game)

    def set_icon_color_controls(self, icon):
        if self.custom_rgb_enabled:
            icon.left_color_button.hide()
            icon.right_color_button.hide()
            for rgb_input in icon.rgb_inputs:
                rgb_input.show()
        else:
            icon.left_color_button.show()
            icon.right_color_button.show()
            for rgb_input in icon.rgb_inputs:
                rgb_input.hide()

    def toggle_randomized_assignment(self):
        self.randomized_assignment = not self.randomized_assignment
        state = "On" if self.randomized_assignment else "Off"
        self.randomized_assignment_button.setText(
            f"Random Territory Assignment: {state}"
        )

    def toggle_custom_rgb(self):
        self.custom_rgb_enabled = not self.custom_rgb_enabled
        state = "On" if self.custom_rgb_enabled else "Off"
        self.custom_rgb_button.setText(f"Custom RGB (R, G, B): {state}")

        for icon in self.players + self.bots:
            if self.custom_rgb_enabled:
                icon.set_rgb_fields(icon.player_color)
            self.set_icon_color_controls(icon)

    def apply_custom_rgb(self):
        custom_colors = []

        for index, icon in enumerate(self.players + self.bots, start=1):
            raw_values = [field.getText().strip() for field in icon.rgb_inputs]

            if any(not value.isdigit() for value in raw_values):
                return (
                    f"Enter a whole number from 0 to 255 for each RGB value "
                    f"on player or bot {index}."
                )

            color = tuple(int(value) for value in raw_values)
            if any(value > 255 for value in color):
                return f"RGB values for player or bot {index} must be 0-255."

            custom_colors.append(color)

        for icon, color in zip(self.players + self.bots, custom_colors):
            icon.player_color = color

        return None

    # gives new players distinct colors instead of just using red as before
    def choose_unused_color(self, new_icon):
        used_colors = {
            icon.player_color
            for icon in self.players + self.bots
        }

        for index, color in enumerate(constants.PLAYER_COLORS):
            if color not in used_colors:
                new_icon.color_index = index
                new_icon.player_color = color
                return

    def add_player(self, surface):
        # Create new player and add to list
        if len(self.players) + len(self.bots) < 6 :
            player = PlayerIcon(surface)
            self.choose_unused_color(player)
            self.players.append(player)
            if self.custom_rgb_enabled:
                player.set_rgb_fields(player.player_color)
            self.set_icon_color_controls(player)
        # Reset all player coordinates and draw them
        self.reconfigure_players()

    def remove_player(self):
        if self.players:
            deleted_player = self.players.pop()
            deleted_player.left_color_button.hide()
            deleted_player.right_color_button.hide()
            deleted_player.name_input.hide()
            self.reconfigure_players()

    def add_bot(self, surface):
        if len(self.players) + len(self.bots) < 6:
            existing_names = [
                                 icon.name for icon in self.bots
                             ] + [
                                 icon.name_input.getText()
                                 for icon in self.players
                                 if icon.name_input.getText().strip()
                             ]

            bot = BotIcon(surface, existing_names)
            self.choose_unused_color(bot)
            self.bots.append(bot)
            if self.custom_rgb_enabled:
                bot.set_rgb_fields(bot.player_color)
            self.set_icon_color_controls(bot)
            bot.difficulty_button.show()

        self.reconfigure_players()

    def remove_bot(self):
        if self.bots:
            deleted_bot = self.bots.pop()

            deleted_bot.left_color_button.hide()
            deleted_bot.right_color_button.hide()
            deleted_bot.difficulty_button.hide()

            self.reconfigure_players()

    def reconfigure_players(self):
        icons = self.players + self.bots
        player_x_coordinates = ICON_X_POSITIONS.get(len(self.players) + len(self.bots), [])
        for icon, x in zip(icons, player_x_coordinates):
            icon.x_center = x
            icon.update_attributes()


    def draw(self, surface):
        surface.fill(BACKGROUND_COLOR)

        # Title
        font = pygame.font.SysFont(constants.FONT_STYLE, 52)
        text_surface = font.render("Player Initiation", True, TEXT_COLOR)
        text_rect = text_surface.get_rect()
        text_rect.center = (640, 80)
        surface.blit(text_surface, text_rect)

        # Select # of Players
        font = pygame.font.SysFont(constants.FONT_STYLE, 24)
        text_surface = font.render("Select Number of Players", True, TEXT_COLOR)
        text_rect = text_surface.get_rect()
        text_rect.center = (320, 160)
        surface.blit(text_surface, text_rect)

        # Select # of Bots
        font = pygame.font.SysFont(constants.FONT_STYLE, 24)
        text_surface = font.render("Select Number of Bots", True, TEXT_COLOR)
        text_rect = text_surface.get_rect()
        text_rect.center = (960, 160)
        surface.blit(text_surface, text_rect)

        # Player count box and text
        player_box = pygame.Rect(290, 210, 60, 60)
        pygame.draw.rect(surface, PLAYER_ICON_COLOR, player_box)
        font = pygame.font.SysFont(constants.FONT_STYLE, 24)
        text_surface = font.render(f"{len(self.players)}", True, TEXT_COLOR)
        text_rect = text_surface.get_rect()
        text_rect.center = (320, 240)
        surface.blit(text_surface, text_rect)

        # Bot count box and text
        bot_box = pygame.Rect(930, 210, 60, 60)
        pygame.draw.rect(surface, BOT_ICON_COLOR, bot_box)
        font = pygame.font.SysFont(constants.FONT_STYLE, 24)
        text_surface = font.render(f"{len(self.bots)}", True, TEXT_COLOR)
        text_rect = text_surface.get_rect()
        text_rect.center = (960, 240)
        surface.blit(text_surface, text_rect)

        #redraw all icons
        for icon in self.players + self.bots:
            icon.draw(surface)

        # draw popups if needed and hide widgets
        self.error_popup.draw()
        self.confirmation_popup.draw()

    def confirm(self):
        confirmation_message = ""
        error_message = ""
        # Validating bot and player counts
        total_players = len(self.players) + len(self.bots)
        if self.custom_rgb_enabled:
            error_message = self.apply_custom_rgb() or ""
            if error_message:
                self.show_error_popup(error_message)
                return

        if not (
            constants.MIN_PLAYERS <= total_players <= constants.MAX_PLAYERS
        ):
            error_message += (
                "Please select 3-6 total players.\n"
                f"Currently: {len(self.players)} human(s), "
                f"{len(self.bots)} bot(s).\n"
            )
        # Validating all player names
        for index, player in enumerate(self.players):
            if player.name_input.getText().strip() == "":
                error_message += f"Please enter a name for player {index + 1}.\n"

        # Neural bot was trained on three players and expects 3 players
        if len(self.players) + len(self.bots) != 3:
            if any(bot.difficulty == "neural" for bot in self.bots):
                error_message += "Neural mode requires exactly three players.\n"

        # Validate player colors
        current_selected_colors = []
        for icon in self.players + self.bots:
            current_selected_colors.append(icon.player_color)
        if len(set(current_selected_colors)) != len(current_selected_colors):
            error_message += "Please ensure that all players have unique colors.\n"

        # If there are no errors, create confirmation message
        if error_message == "":
            confirmation_message += "Everything looks good! Your current players are:\n"
            for index, player in enumerate(self.players):
                confirmation_message += f"{index + 1}. {player.name_input.getText()}\n"

            if len(self.bots) > 0:
                confirmation_message += "Your current bots are:\n"
            for index, bot in enumerate(self.bots):
                confirmation_message += f"{index + 1}. {bot.name}\n"

        if error_message:
            self.show_error_popup(error_message)

        elif confirmation_message:
            self.show_confirmation_popup(confirmation_message)


    def back_to_main(self):
        self.hide_widgets()
        self.on_exit()

    def on_enter(self):
        for widget in self.widgets:
            widget.show()
        icons = self.players + self.bots
        for icon in icons:
            self.set_icon_color_controls(icon)
        for player in self.players:
            player.name_input.show()
        for bot in self.bots:
            bot.difficulty_button.show()

    def start_game(self):
        player_settings = []

        # Collect player settings for the game
        for player in self.players:
            player_settings.append({
                "name": player.name_input.getText(),
                "color": player.player_color,
                "is_bot": False
            })

        for bot in self.bots:
            player_settings.append({
                "name": bot.name,
                "color": bot.player_color,
                "is_bot": True,
                "difficulty": bot.difficulty,
            })
        if self.custom_rgb_enabled:
            for icon in self.players + self.bots:
                icon.set_rgb_fields(icon.player_color)
                self.set_icon_color_controls(icon)

        self.on_start(
            player_settings,
            randomized_assignment=self.randomized_assignment
        )
