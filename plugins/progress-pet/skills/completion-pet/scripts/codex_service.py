"""Local conversation service for the Codex edition; no calendar listener."""
from pathlib import Path

from android_host import AndroidPortal

SUPPORT = Path.home() / 'Library/Application Support/Mochi/codex'


def create_service(bridge, root=SUPPORT):
    # Retain one shared engine while isolating device credentials, settings,
    # microphone opt-in and jobs from the calendar's existing state.
    return AndroidPortal(bridge, root=root, local_only=True).start()
