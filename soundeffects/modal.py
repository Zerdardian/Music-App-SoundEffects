"""A window that waits for an answer: only the window it's opened from waits with it, the player's other windows go on
(see musicapp/ui/modal.py). An older player doesn't have that: then it's a grab, as before."""

try:
    from musicapp.ui.modal import wait_over
except ImportError:             # (an older player)
    def wait_over(win, owner=None):
        win.grab_set()
