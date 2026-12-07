from pathlib import Path

import pygame
from constants import BACKGROUND_COLOR, BUTTON_COLOR, TEXT_COLOR, FONT_STYLE
from game.cards import valid_set


class CardsPopup:
    """Displays the current player's Risk cards"""
    def __init__(self, surface, game, image_folder=None):
        self.surface = surface
        self.game = game
        self.visible = False
        self.page = 0
        self.cards_per_page = 5
        self.images = {}
        self.selected_card_ids = []
        self.message = ""
        self.player_id = None
        self.font = pygame.font.SysFont(FONT_STYLE, 20)
        self.title_font = pygame.font.SysFont(FONT_STYLE, 30)

        # Find the card images from the project folder
        if image_folder is None:
            image_folder = (
                Path(__file__).resolve().parents[2]
                / "assets" / "risk_cards"
            )

        self.image_folder = Path(image_folder)
        self.image_paths = {
            self.image_key(path.stem): path
            for path in self.image_folder.glob("*.png")
        }
        self.update_layout()


    # Matches names with different spaces and punctuation
    def image_key(self, name):
        return "".join(
            character for character in name.lower()
            if character.isalnum()
        )


    # Centers the panel on the current surface
    def update_layout(self):
        width, height = self.surface.get_size()
        panel_width = min(1100, width - 40)
        panel_height = min(650, height - 40)
        self.panel = pygame.Rect(0, 0, panel_width, panel_height)
        self.panel.center = (width // 2, height // 2)
        self.close_button = pygame.Rect(
            self.panel.right - 110, self.panel.top + 15, 90, 36
        )
        self.previous_button = pygame.Rect(
            self.panel.left + 20, self.panel.bottom - 55, 110, 35
        )
        self.next_button = pygame.Rect(
            self.panel.right - 130, self.panel.bottom - 55, 110, 35
        )
        self.draw_card_button = pygame.Rect(
            self.panel.centerx - 150, self.panel.bottom - 105, 140, 35
        )
        self.redeem_button = pygame.Rect(
            self.panel.centerx + 10, self.panel.bottom - 105, 140, 35
        )


    # Opens the current player's hand
    def show(self):
        self.page = 0
        self.selected_card_ids.clear()
        self.message = ""
        player = self.game.current_player
        self.player_id = player.player_id if player else None
        self.visible = True


    # Closes the popup
    def hide(self):
        self.visible = False
        self.selected_card_ids.clear()


    # Returns the current player's cards
    def get_cards(self):
        player = self.game.current_player
        return player.cards if player is not None else []


    # Keeps the page and selection matched to the hand
    def refresh_hand(self):
        player = self.game.current_player
        player_id = player.player_id if player else None

        if player_id != self.player_id:
            self.selected_card_ids.clear()
            self.message = ""
            self.page = 0
            self.player_id = player_id

        cards = self.get_cards()
        card_ids = {card.card_id for card in cards}
        self.selected_card_ids[:] = [
            card_id for card_id in self.selected_card_ids
            if card_id in card_ids
        ]
        last_page = max(0, (len(cards) - 1) // self.cards_per_page)
        self.page = min(self.page, last_page)


    # Returns the visible cards and their click areas
    def card_slots(self):
        start = self.page * self.cards_per_page
        cards = self.get_cards()[start:start + self.cards_per_page]
        slot_width = (self.panel.width - 40) // self.cards_per_page
        card_width = max(1, slot_width - 16)
        card_height = max(1, self.panel.height - 310)

        return [
            (card, pygame.Rect(
                self.panel.left + 28 + index * slot_width,
                self.panel.top + 115,
                card_width,
                card_height
            ))
            for index, card in enumerate(cards)
        ]


    # Loads each card image only once
    def get_image(self, card):
        name = card.territory or card.card_id
        key = self.image_key(name)

        if key not in self.images:
            path = self.image_paths.get(key)
            if path is None and card.symbol == "wild":
                path = self.image_paths.get("wild")

            image = None
            if path is not None:
                try:
                    image = pygame.image.load(str(path)).convert_alpha()
                except (pygame.error, OSError):
                    image = None

            self.images[key] = image

        return self.images[key]


    # Draws centered text and fits long messages
    def draw_text(self, text, center, font=None, max_width=None):
        if font is None:
            font = self.font

        image = font.render(text, True, TEXT_COLOR)
        if max_width and image.get_width() > max_width:
            height = max(1, int(image.get_height() * max_width / image.get_width()))
            image = pygame.transform.smoothscale(image, (max_width, height))

        self.surface.blit(image, image.get_rect(center=center))


    # Draws a button with a disabled style when needed
    def draw_button(self, rect, text, enabled=True):
        color = BUTTON_COLOR if enabled else (145, 145, 145)
        pygame.draw.rect(self.surface, color, rect, border_radius=6)
        self.draw_text(text, rect.center)


    # Checks the selected cards before enabling redemption
    def can_redeem_selection(self):
        if not self.game.can_redeem_cards():
            return False

        selected = [
            card for card in self.get_cards()
            if card.card_id in self.selected_card_ids
        ]
        return valid_set(selected)


    # Selects or deselects a card
    def select_card(self, card_id):
        if card_id in self.selected_card_ids:
            self.selected_card_ids.remove(card_id)
        elif len(self.selected_card_ids) < 3:
            self.selected_card_ids.append(card_id)
        else:
            self.message = "Select no more than three cards"
            return

        self.message = ""


    # Trades the selection using the game rules
    def redeem_selected(self):
        if not self.can_redeem_selection():
            self.message = "Select a valid set during deployment"
            return

        try:
            result = self.game.redeem_card(self.selected_card_ids)
        except ValueError as error:
            self.message = str(error)
            return

        self.selected_card_ids.clear()
        self.message = f"Received {result['reinforcements']} reinforcements"
        if result.get("bonus_armies", 0):
            self.message += (
                f" and {result['bonus_armies']} troops in "
                f"{result['bonus_territory']}"
            )
        self.refresh_hand()


    # Claims the earned card without awarding an extra card
    def draw_earned_card(self):
        if not self.game.can_draw_card():
            self.message = "Capture a territory and draw during fortify"
            return

        try:
            card = self.game.draw_card_from_popup()
        except ValueError as error:
            self.message = str(error)
            return

        if card is None:
            self.message = "No card is available"
            return

        self.message = f"Drew {card.territory or 'Wild'}"
        self.page = max(0, (len(self.get_cards()) - 1) // self.cards_per_page)
        self.refresh_hand()


    # Handles popup input before the playing screen
    def handle_event(self, event):
        if not self.visible:
            return False

        self.update_layout()
        self.refresh_hand()
        last_page = max(0, (len(self.get_cards()) - 1) // self.cards_per_page)

        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.hide()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.close_button.collidepoint(event.pos):
                self.hide()
            elif self.previous_button.collidepoint(event.pos):
                self.page = max(0, self.page - 1)
            elif self.next_button.collidepoint(event.pos):
                self.page = min(last_page, self.page + 1)
            elif self.draw_card_button.collidepoint(event.pos):
                self.draw_earned_card()
            elif self.redeem_button.collidepoint(event.pos):
                self.redeem_selected()
            else:
                for card, rect in self.card_slots():
                    if rect.collidepoint(event.pos):
                        self.select_card(card.card_id)
                        break

        # Keep mouse and keyboard input away from the map
        return event.type in (
            pygame.KEYDOWN, pygame.KEYUP, pygame.TEXTINPUT,
            pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP,
            pygame.MOUSEMOTION, pygame.MOUSEWHEEL
        )


    # Draws the popup above the playing screen
    def draw(self):
        if not self.visible:
            return

        self.update_layout()
        self.refresh_hand()
        overlay = pygame.Surface(self.surface.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 150))
        self.surface.blit(overlay, (0, 0))
        pygame.draw.rect(self.surface, BACKGROUND_COLOR, self.panel)
        pygame.draw.rect(self.surface, BUTTON_COLOR, self.panel, 4)

        player = self.game.current_player
        title = f"{player.name}'s Cards" if player else "Cards"
        self.draw_text(title, (self.panel.centerx, self.panel.top + 45), self.title_font,
                       self.panel.width - 250)
        self.draw_button(self.close_button, "Close")

        instruction = (
            f"Select three matching symbols or one of each | "
            f"Next trade: {self.game.next_trade_value()} armies"
        )
        self.draw_text(instruction, (self.panel.centerx, self.panel.top + 85),
                       max_width=self.panel.width - 40)

        if not self.get_cards():
            self.draw_text("You have no cards yet",
                           (self.panel.centerx, self.panel.top + 180))

        for card, rect in self.card_slots():
            pygame.draw.rect(self.surface, (240, 230, 210), rect)
            image = self.get_image(card)

            if image is not None:
                scale = min(rect.width / image.get_width(), rect.height / image.get_height())
                size = (max(1, int(image.get_width() * scale)),
                        max(1, int(image.get_height() * scale)))
                image = pygame.transform.smoothscale(image, size)
                self.surface.blit(image, image.get_rect(center=rect.center))
            else:
                self.draw_text("No image", rect.center, max_width=rect.width)

            # Highlight selected cards
            if card.card_id in self.selected_card_ids:
                pygame.draw.rect(self.surface, (40, 150, 70), rect, 5)

            self.draw_text(card.territory or "Wild", (rect.centerx, rect.bottom + 16),
                           max_width=rect.width)
            self.draw_text(card.symbol.title(), (rect.centerx, rect.bottom + 39),
                           max_width=rect.width)

        message = self.message
        if not message:
            if player is not None and self.game.must_redeem_cards():
                message = "Trade required before leaving deployment"
            elif self.game.phase == "deploy":
                message = f"Selected {len(self.selected_card_ids)} of 3 cards"
            else:
                message = "Redeem during deploy | Draw an earned card during fortify"

        self.draw_text(message, (self.panel.centerx, self.panel.bottom - 135),
                       max_width=self.panel.width - 40)
        self.draw_button(self.draw_card_button, "Draw Card", self.game.can_draw_card())
        self.draw_button(self.redeem_button, "Redeem", self.can_redeem_selection())
        last_page = max(0, (len(self.get_cards()) - 1) // self.cards_per_page)
        self.draw_button(self.previous_button, "Previous", self.page > 0)
        self.draw_button(self.next_button, "Next", self.page < last_page)
        self.draw_text(f"Page {self.page + 1} of {last_page + 1}",
                       (self.panel.centerx, self.panel.bottom - 37))
