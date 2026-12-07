import pygame

import constants


class PhasePanelsMixin:
    """Draw the setup and gameplay phase panels."""
    def draw_setup(self, player, step, hover_territory=None):
        # Background Rectangle
        background_rect = pygame.Rect(
            constants.PANEL_X_LEFT,
            constants.PANEL_Y_TOP,
            constants.PANEL_WIDTH,
            constants.PANEL_HEIGHT
        )
        pygame.draw.rect(
            self.surface, constants.CLAIM_COLOR, background_rect, border_radius=8
        )
        # Selected territory box
        selected_terr_rect = pygame.Rect(
            constants.PANEL_X_LEFT + 20,
            constants.PANEL_Y_TOP + 240,
            constants.PANEL_WIDTH - 40,
            100
        )
        pygame.draw.rect(
            self.surface, constants.WHITE, selected_terr_rect, border_radius = 8
        )
        # Title
        self.draw_text(
            message=f"{step} Territory",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 30,
            font_size=40,
            font_color=constants.TEXT_COLOR
        )

        # Draw Player Name
        self.draw_text(
            message=player.name,
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 110,
            font_size=24,
            font_color=constants.TEXT_COLOR
        )

        # Draw Instructions
        if step == "Claim":
            self.draw_text(
                message="Select an unclaimed territory.",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 170,
                font_size=24,
                font_color=constants.TEXT_COLOR
            )

            # Draw Selected Territory if one has been selected
            if hover_territory:
                self.draw_text(
                    message="Click to Claim:",
                    x=constants.PANEL_X_CENTER,
                    y=constants.PANEL_Y_TOP + 270,
                    font_size=24,
                    font_color=constants.TEXT_COLOR
                )
                self.draw_text(
                    message=hover_territory.name,
                    x=constants.PANEL_X_CENTER,
                    y=constants.PANEL_Y_TOP + 310,
                    font_size=24,
                    font_color=constants.TEXT_COLOR
                )
            else:
                self.draw_text(
                    message="No territory selected.",
                    x=constants.PANEL_X_CENTER,
                    y=constants.PANEL_Y_TOP + 295,
                    font_size=24,
                    font_color=constants.TEXT_COLOR
                )
        elif step == "Reinforce":
            self.draw_text(
                message="Select a territory you want to reinforce.",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 170,
                font_size=24,
                font_color=constants.TEXT_COLOR
            )

            # Draw Selected Territory if one has been selected
            if hover_territory:
                self.draw_text(
                    message="Click to Reinforce:",
                    x=constants.PANEL_X_CENTER,
                    y=constants.PANEL_Y_TOP + 270,
                    font_size=24,
                    font_color=constants.TEXT_COLOR
                )
                self.draw_text(
                    message=hover_territory.name,
                    x=constants.PANEL_X_CENTER,
                    y=constants.PANEL_Y_TOP + 310,
                    font_size=24,
                    font_color=constants.TEXT_COLOR
                )
            else:
                self.draw_text(
                    message="No territory selected.",
                    x=constants.PANEL_X_CENTER,
                    y=constants.PANEL_Y_TOP + 295,
                    font_size=24,
                    font_color=constants.TEXT_COLOR
                )

    def get_phase_instructions(self):
        if self.game.phase == "deploy":
            if self.game.current_player.reinforcements == 0:
                return "Deployment complete! End phase."
            elif self.selected_src is None:
                return "Select a friendly territory."
            elif self.deploy_troop_counter == 0:
                return "Choose how many troops to deploy."
            else:
                return "Confirm your deployment."

        elif self.game.phase == "attack":
            if self.moving_in:
                return "Territory captured! Choose troops to move in."
            elif self.selected_src is None:
                return "Select a territory with at least 2 troops."
            elif self.selected_dst is None:
                return "Select an adjacent enemy territory."
            else:
                return "Choose your dice and initiate attack."

        elif self.game.phase == "fortify":
            if self.selected_src is None:
                return "Select a territory to move troops from."
            elif self.selected_dst is None:
                return "Select a connected friendly territory."
            elif self.fortify_troop_counter == 0:
                return "Choose how many troops to move."
            else:
                return "Confirm your troop movement."

        return ""

    def draw_deploy(self, player, selected_territory=None):
        # Background rectangle
        background_rect = pygame.Rect(
            constants.PANEL_X_LEFT,
            constants.PANEL_Y_TOP,
            constants.PANEL_WIDTH,
            constants.PANEL_HEIGHT
        )

        pygame.draw.rect(
            self.surface,
            constants.DEPLOY_COLOR,
            background_rect,
            border_radius=8
        )

        # Selected territory rectangle
        selected_terr_rect = pygame.Rect(
            constants.PANEL_X_LEFT + 20,
            constants.PANEL_Y_TOP + 128,
            constants.PANEL_WIDTH - 40,
            128
        )

        pygame.draw.rect(
            self.surface,
            constants.WHITE,
            selected_terr_rect,
            border_radius=8
        )

        # Title
        self.draw_text(
            message="Deploy Troops",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 30,
            font_size=30,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # Instructions
        self.draw_text(
            message=self.get_phase_instructions(),
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 60,
            font_size=18,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # Troops available text
        self.draw_text(
            message="Troops Available",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 90,
            font_size=24,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # Actual Troops available
        self.draw_text(
            message=f"{player.reinforcements}",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 110,
            font_size=24,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # Selected territory and number of troops on that territory
        self.draw_text(
            message="Selected Territory",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 160,
            font_size=24,
            font_color=constants.TEXT_COLOR
        )
        # Show the territory info if one has been selected, otherwise show none
        if selected_territory:
            self.draw_text(
                message=f"{selected_territory.name}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 190,
                font_size=30,
                font_color=constants.TEXT_COLOR
            )

            self.draw_text(
                message=f"Current Troops: {selected_territory.troops}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 220,
                font_size=24,
                font_color=constants.TEXT_COLOR
            )
        else:
            self.draw_text(
                message="No territory selected.",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 190,
                font_size=30,
                font_color=constants.TEXT_COLOR
            )
        # Troops to deploy text
        self.draw_text(
            message="Troops to Deploy",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 280,
            font_size=24,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # Troops to deploy counter
        self.draw_text(
            message=f"{self.deploy_troop_counter}",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 320,
            font_size=24,
            font_color=constants.TEXT_COLOR_LIGHT
        )


    def draw_attack(self, attacking_territory=None, defending_territory=None):
        # Background Rectangle
        background_rect = pygame.Rect(
            constants.PANEL_X_LEFT,
            constants.PANEL_Y_TOP,
            constants.PANEL_WIDTH,
            constants.PANEL_HEIGHT
        )
        pygame.draw.rect(
            self.surface, constants.ATTACK_COLOR, background_rect, border_radius=8
        )
        # Attacking From rectangle
        selected_terr_rect = pygame.Rect(
            constants.PANEL_X_LEFT + 20,
            constants.PANEL_Y_TOP + 80,
            constants.PANEL_WIDTH - 40,
            100
        )
        pygame.draw.rect(
            self.surface, constants.WHITE, selected_terr_rect, border_radius=8
        )
        # Defending terr. rectangle
        selected_terr_rect = pygame.Rect(
            constants.PANEL_X_LEFT + 20,
            constants.PANEL_Y_TOP + 185,
            constants.PANEL_WIDTH - 40,
            100
        )
        pygame.draw.rect(
            self.surface, constants.WHITE, selected_terr_rect, border_radius=8
        )
        # Title
        self.draw_text(
            message="Attack",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 30,
            font_size=30,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # Instructions
        self.draw_text(
            message=self.get_phase_instructions(),
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 60,
            font_size=18,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # "Attacking from" text
        self.draw_text(
            message="Attacking From:",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 100,
            font_size=20,
            font_color=constants.TEXT_COLOR
        )
        # Attacking Territory info if selected
        if attacking_territory:
            self.draw_text(
                message=f"{attacking_territory.name}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 135,
                font_size=30,
                font_color=constants.TEXT_COLOR
            )
            # Attacking from territory troop count
            self.draw_text(
                message=f"Current Troops: {attacking_territory.troops}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 165,
                font_size=20,
                font_color=constants.TEXT_COLOR
            )
        else:
            self.draw_text(
                message="Please select a territory.",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 135,
                font_size=20,
                font_color=constants.TEXT_COLOR
            )
        # "Defending Territory" Text
        self.draw_text(
            message="Defending Territory",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 200,
            font_size=20,
            font_color=constants.TEXT_COLOR
        )
        # Defending territory info if selected
        if defending_territory:
            self.draw_text(
                message=f"{defending_territory.name}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 235,
                font_size=30,
                font_color=constants.TEXT_COLOR
            )
            # Defending territory troop count
            self.draw_text(
                message=f"Current Troops: {defending_territory.troops}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 265,
                font_size=20,
                font_color=constants.TEXT_COLOR
            )
        else:
            self.draw_text(
                message="Please select a territory.",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 235,
                font_size=20,
                font_color=constants.TEXT_COLOR
            )

        # "Attacking troops" text
        troop_counter_label = (
            "Troops to Move In" if self.moving_in else "Attacking Troops"
        )
        self.draw_text(
            message=troop_counter_label,
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 310,
            font_size=20,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # Attacking troops counter
        self.draw_text(
            message=f"{self.attack_troop_counter}",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 345,
            font_size=20,
            font_color=constants.TEXT_COLOR_LIGHT
        )

    def draw_fortify(self, moving_from_territory, moving_to_territory):
        # Background Rectangle
        background_rect = pygame.Rect(
            constants.PANEL_X_LEFT,
            constants.PANEL_Y_TOP,
            constants.PANEL_WIDTH,
            constants.PANEL_HEIGHT
        )
        pygame.draw.rect(
            self.surface, constants.FORTIFY_COLOR, background_rect, border_radius=8
        )
        # Attacking From rectangle
        selected_terr_rect = pygame.Rect(
            constants.PANEL_X_LEFT + 20,
            constants.PANEL_Y_TOP + 80,
            constants.PANEL_WIDTH - 40,
            100
        )
        pygame.draw.rect(
            self.surface, constants.WHITE, selected_terr_rect, border_radius=8
        )
        # Defending terr. rectangle
        selected_terr_rect = pygame.Rect(
            constants.PANEL_X_LEFT + 20,
            constants.PANEL_Y_TOP + 185,
            constants.PANEL_WIDTH - 40,
            100
        )
        pygame.draw.rect(
            self.surface, constants.WHITE, selected_terr_rect, border_radius=8
        )
        # Title
        self.draw_text(
            message="Fortify",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 30,
            font_size=30,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # Instructions
        self.draw_text(
            message=self.get_phase_instructions(),
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 60,
            font_size=18,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # "Moving from" text
        self.draw_text(
            message="Moving From:",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 100,
            font_size=20,
            font_color=constants.TEXT_COLOR
        )
        # Moving from Territory info if selected
        if moving_from_territory:
            self.draw_text(
                message=f"{moving_from_territory.name}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 135,
                font_size=30,
                font_color=constants.TEXT_COLOR
            )
            # Moving from territory troop count
            self.draw_text(
                message=f"Current Troops: {moving_from_territory.troops}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 165,
                font_size=20,
                font_color=constants.TEXT_COLOR
            )
        else:
            self.draw_text(
                message="Please select a territory.",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 135,
                font_size=20,
                font_color=constants.TEXT_COLOR
            )
        # "Moving to Territory" Text
        self.draw_text(
            message="Moving to Territory",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 200,
            font_size=20,
            font_color=constants.TEXT_COLOR
        )
        # Moving to territory info if selected
        if moving_to_territory:
            self.draw_text(
                message=f"{moving_to_territory.name}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 235,
                font_size=30,
                font_color=constants.TEXT_COLOR
            )
            # Moving to territory troop count
            self.draw_text(
                message=f"Current Troops: {moving_to_territory.troops}",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 265,
                font_size=20,
                font_color=constants.TEXT_COLOR
            )
        else:
            self.draw_text(
                message="Please select a territory.",
                x=constants.PANEL_X_CENTER,
                y=constants.PANEL_Y_TOP + 235,
                font_size=20,
                font_color=constants.TEXT_COLOR
            )
        # "Troops to Move" text
        self.draw_text(
            message="Troops to Move",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 310,
            font_size=20,
            font_color=constants.TEXT_COLOR_LIGHT
        )
        # Troops to move counter
        self.draw_text(
            message=f"{self.fortify_troop_counter}",
            x=constants.PANEL_X_CENTER,
            y=constants.PANEL_Y_TOP + 345,
            font_size=20,
            font_color=constants.TEXT_COLOR_LIGHT
        )
