"""
Make a Screen base class to ensure the interface required for 
GameStateManager is explicit
"""

class Screen:
    """Defines the base interface for all screens in the game."""
    def __init__(self, manager):
        self.manager = manager
        self.widgets = []

    def on_enter(self):
        """Update widgets on enter"""
        for widget in self.widgets:
            widget.show()

    def on_exit(self):
        """On exit events, defaults to hiding widgets"""
        for widget in self.widgets:
            widget.hide()

    def handle_event(self, event):
        """Should be non-widget events"""

    def draw(self, surface):
        """Draw functionality"""

    def update(self):
        """Should be non-widget updates"""
