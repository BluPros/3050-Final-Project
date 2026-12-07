"""
This file contains the Confirmation Popup class.
The confirmation popup is used when the player is creating a new game to confirm all players and
their attributes.
"""
from pygame_widgets.button import Button
from ui.popups.popup import PopUp
from constants import BUTTON_COLOR, WHITE, BUTTON_HOVER_COLOR

class ConfirmationPopUp(PopUp):
    """Represents a confirmation popup, asking the user to confirm an action."""
    def __init__(self, surface, on_close=None):
        super().__init__(surface, on_close=on_close)

        self.on_confirm = None

        self.title = "Confirmation"

        self.back_button = Button(
            surface,
            400, 540,
            160, 40,
            text="Back",
            onClick=self.hide,
            inactiveColour=BUTTON_COLOR,
            pressedColour=WHITE,
            hoverColour=BUTTON_HOVER_COLOR
        )

        self.confirm_button = Button(
            surface,
            720, 540,
            160, 40,
            text="Confirm",
            onClick=self.confirm,
            inactiveColour=BUTTON_COLOR,
            pressedColour=WHITE,
            hoverColour=BUTTON_HOVER_COLOR
        )

        self.back_button.hide()
        self.confirm_button.hide()

    def show(self, message, on_confirm=None):
        """This method shows the popup on the screen."""
        super().show(message)
        self.on_confirm = on_confirm

        self.back_button.show()
        self.confirm_button.show()

    def hide(self):
        """This method removes the popup from the screen."""
        super().hide()
        self.back_button.hide()
        self.confirm_button.hide()
        self.on_confirm = None

    def confirm(self):
        """Confirm that all players and their attributes are correct and starts the game."""
        if self.on_confirm:
            callback = self.on_confirm
            self.hide()
            callback()

    def draw(self):
        """Draw the popup on the screen."""
        if self.visible:
            super().draw()
