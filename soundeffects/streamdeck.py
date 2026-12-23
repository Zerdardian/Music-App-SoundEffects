"""The plugin for the Stream Deck that comes with Sound effects: which version is installed, and installing it.

Its file (streamdeck/com.musicplayer.soundeffects.streamDeckPlugin, made by pack.py in the repository) comes with
every version of Sound effects. Opening it hands it to the Stream Deck app, which asks whether to install it and does
the rest.
"""

import json
import os
import winreg
import zipfile

PLUGIN = "com.musicplayer.soundeffects"
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "streamdeck", PLUGIN + ".streamDeckPlugin")
INSTALLED = os.path.join(os.environ.get("APPDATA", ""), "Elgato", "StreamDeck", "Plugins", PLUGIN + ".sdPlugin", "manifest.json")


def _version(manifest):
    """(1, 3) from a manifest with version "1.3.0.0": the zeros at the end are left out."""
    parts = [int(part) for part in json.loads(manifest.decode("utf-8-sig"))["Version"].split(".")]
    while len(parts) > 2 and not parts[-1]:
        parts.pop()
    return tuple(parts)


def show(version):
    return ".".join(map(str, version))


def installed():
    """The version in the Stream Deck app, or None."""
    try:
        with open(INSTALLED, "rb") as f:
            return _version(f.read())
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return None


def included():
    """The version that comes with Sound effects, or None if its file is missing or damaged."""
    try:
        with zipfile.ZipFile(FILE) as z:
            return _version(z.read(PLUGIN + ".sdPlugin/manifest.json"))
    except (OSError, ValueError, KeyError, AttributeError, TypeError, zipfile.BadZipFile):
        return None


def has_app():
    """Does Windows open these files with the Stream Deck app?"""
    try:
        return bool(winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, ".streamDeckPlugin"))
    except OSError:
        return False


def install():
    os.startfile(FILE)
