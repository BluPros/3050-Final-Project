# Defines each player's information, territories, reinforcements, and cards.
# Also draws the player's information panel on the playing screen.


from dataclasses import dataclass, field


import pygame
import constants



@dataclass
class Player:
    """Stores information about a player, including their territories, reinforcements, and cards."""
    player_id: int
    name: str
    color: tuple[int, int, int]


    territories: list[str] = field(default_factory=list)
    reinforcements: int = 0
    cards: list = field(default_factory=list)


    is_bot: bool = False
    eliminated: bool = False
    difficulty: str = "easy"


    # Details for drawing player information panels on the playing screen.
    x_center = 0
    y_center = constants.CARD_Y_CENTER


    # Adds a territory to the player's ownership list.
    def add_territory(self, territory_name: str):
        if territory_name not in self.territories:
            self.territories.append(territory_name)


    # Removes a territory from the player's ownership list.
    def remove_territory(self, territory_name: str):
        if territory_name in self.territories:
            self.territories.remove(territory_name)


    # Checks whether the player owns the requested territory.
    def owns_territory(self, territory_name: str) -> bool:
        return territory_name in self.territories


    # Returns the number of territories owned by the player.
    def territory_count(self) -> int:
        return len(self.territories)


    # Adds armies to the player's available reinforcement supply.
    def add_reinforcements(self, amount: int):
        self.reinforcements += amount


    # Uses reinforcements if the player has enough available.
    def use_reinforcements(self, amount: int) -> bool:
        if amount > self.reinforcements:
            return False


        self.reinforcements -= amount


        return True


    # Draws the player's information panel on the playing screen.
    def draw(self, surface, active=False, troop_count=0):
        bg_rect = pygame.Rect(
            self.x_center - constants.CARD_WIDTH // 2,
            self.y_center - constants.CARD_HEIGHT // 2,
            constants.CARD_WIDTH,
            constants.CARD_HEIGHT
        )

        # Card background
        pygame.draw.rect(
            surface,
            constants.CARD_BACKGROUND_COLOR,
            bg_rect,
            border_radius=constants.CARD_BORDER_RADIUS
        )

        # Player color accent
        accent_rect = pygame.Rect(
            bg_rect.left + 4,
            bg_rect.top + 4,
            bg_rect.width - 8,
            constants.CARD_ACCENT_HEIGHT
        )

        pygame.draw.rect(
            surface,
            self.color,
            accent_rect,
            border_radius=4
        )

        # Card border
        pygame.draw.rect(
            surface,
            constants.CARD_ACTIVE_BORDER_COLOR if active
            else constants.CARD_BORDER_COLOR,
            bg_rect,
            constants.CARD_ACTIVE_BORDER_WIDTH if active
            else constants.CARD_BORDER_WIDTH,
            border_radius=constants.CARD_BORDER_RADIUS
        )

        # Fonts
        font_size = constants.CARD_NAME_FONT_SIZE
        max_width = bg_rect.width - 2 * constants.CARD_TEXT_PADDING

        name_font = pygame.font.SysFont(
            constants.FONT_STYLE, font_size, bold=True
        )

        while name_font.size(self.name)[0] > max_width and font_size > 10:
            font_size -= 1
            name_font = pygame.font.SysFont(
                constants.FONT_STYLE, font_size, bold=True
            )

        stats_font = pygame.font.SysFont(
            constants.FONT_STYLE,
            constants.CARD_STATS_FONT_SIZE
        )

        status_font = pygame.font.SysFont(
            constants.FONT_STYLE,
            constants.CARD_STATUS_FONT_SIZE,
            bold=True
        )

        text_color = (
            constants.CARD_ELIMINATED_COLOR if self.eliminated
            else constants.CARD_TEXT_COLOR
        )

        # Player name
        display_name = self.name

        if name_font.size(display_name)[0] > max_width:
            while name_font.size(display_name + "...")[0] > max_width:
                display_name = display_name[:-1]

            display_name += "..."

        name_surface = name_font.render(display_name, True, text_color)

        surface.blit(
            name_surface,
            name_surface.get_rect(
                center=(self.x_center, bg_rect.top + 25)
            )
        )

        # Player statistics
        lines = [
            f"Territories: {self.territory_count()}",
            f"Armies: {troop_count}",
            f"Cards: {self.card_count()}"
        ]

        y = bg_rect.top + 44

        for line in lines:
            text_surface = stats_font.render(line, True, text_color)

            surface.blit(
                text_surface,
                text_surface.get_rect(center=(self.x_center, y))
            )

            y += 15

        # Player status
        if active or self.eliminated:
            status = "ELIMINATED" if self.eliminated else "ACTIVE"

            status_surface = status_font.render(
                status,
                True,
                constants.CARD_ELIMINATED_COLOR if self.eliminated
                else constants.CARD_ACTIVE_BORDER_COLOR
            )

            surface.blit(
                status_surface,
                status_surface.get_rect(
                    center=(self.x_center, bg_rect.bottom - 12)
                )
            )


    # Adds a card to the player's hand
    def add_card(self, card):
        if not self.has_card(card.card_id):
            self.cards.append(card)


    # Removes a card from the player's hand
    def remove_card(self, card):
        if card in self.cards:
            self.cards.remove(card)


    # Checks whether the player owns the requested card
    def has_card(self, card_id: str) -> bool:
        return any(
            card.card_id == card_id
            for card in self.cards
        )


    # Returns a card using its ID
    def get_card(self, card_id: str):
        for card in self.cards:
            if card.card_id == card_id:
                return card

        return None


    # Returns a copy of the player's hand
    def get_cards(self) -> list:
        return self.cards.copy()


    # Returns the number of cards owned by the player
    def card_count(self) -> int:
        return len(self.cards)
