"""Child of base screen, displays menu and navigable buttons"""
import pygame
from pygame_widgets.button import Button
import constants
from screens.base_screen import Screen


# Menu Screen


class MenuScreen(Screen):
    """Displays the main menu screen"""
    def __init__(self, manager, window_width, window_height):
        super().__init__(manager)
        # Button Vars
        button_width = 200
        button_height = 60
        button_spacing = 20
        grid_width = 2 * button_width + button_spacing
        left_x = (window_width - grid_width) // 2
        right_x = left_x + button_width + button_spacing
        self.center_x = window_width // 2
        self.center_y = top_y = (window_height - button_height) // 2
        bottom_y = top_y + button_height + button_spacing


        # store buttons in self.widgets which hides and shows automatically
        self.widgets = [
            Button(manager.screen, left_x, top_y,
                   button_width, button_height,
                   text="New Game", onClick=lambda: manager.change_screen("new_game"),
                   inactiveColour=constants.BUTTON_COLOR, pressedColour=constants.WHITE,
                   hoverColour=constants.BUTTON_HOVER_COLOR),
            Button(manager.screen, right_x, top_y,
                   button_width, button_height,
                   text="Continue", onClick=manager.resume_or_new_game,
                   inactiveColour=constants.BUTTON_COLOR, pressedColour=constants.WHITE,
                   hoverColour=constants.BUTTON_HOVER_COLOR),
            Button(manager.screen, left_x, bottom_y,
                   button_width, button_height,
                   text="Help", onClick=lambda: manager.change_screen("instructions"),
                   inactiveColour=constants.BUTTON_COLOR, pressedColour=constants.WHITE,
                   hoverColour=constants.BUTTON_HOVER_COLOR),
            Button(manager.screen, right_x, bottom_y,
                   button_width, button_height,
                   text="Quit", onClick=manager.quit_game,
                   inactiveColour=constants.BUTTON_COLOR, pressedColour=constants.WHITE,
                   hoverColour=constants.BUTTON_HOVER_COLOR),
        ]


    def handle_event(self, event):
        """Inherited from base, potentially utilized for later events,
        maybe not because it is just a menu pygame_widgets handle button clicks"""


    def draw(self, surface):
        """Once again, inherited and called in manager to draw elements"""
        # pygame_widgets draw the buttons, draw title/background here
        ## Title
        surface.fill(constants.BACKGROUND_COLOR)
        font = pygame.font.SysFont(constants.FONT_STYLE, 140, bold=True)
        text_surface = font.render("Risk!", True, constants.TEXT_COLOR)
        text_rect = text_surface.get_rect()
        text_rect.center = (surface.get_width() // 2, self.center_y - 120)
        surface.blit(text_surface, text_rect)


        ## Background



    def update(self):
        pass
