"""Make the file that installs the plugin in the Stream Deck app; it comes with Sound effects (soundeffects/streamdeck/).

    python streamdeck/pack.py           make soundeffects/streamdeck/com.musicplayer.soundeffects.streamDeckPlugin
    python streamdeck/pack.py --check   only tell whether that file still matches the plugin's folder

Run it after every change to the plugin. Raise VERSION in make_manifest.py first (and run it): the Stream Deck app
doesn't install a version it already has, and Settings › Sound in Sound effects offers it by its version.
"""

import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = "com.musicplayer.soundeffects.sdPlugin"
SOURCE = os.path.join(HERE, PLUGIN)
TARGET = os.path.join(os.path.dirname(HERE), "soundeffects", "streamdeck", "com.musicplayer.soundeffects.streamDeckPlugin")
TEXT = (".json", ".js", ".html", ".css", ".svg", ".txt", ".md")


def plugin_files():
    """{name in the file: contents}, for everything in the plugin's folder."""
    files = {}
    for folder, dirs, names in os.walk(SOURCE):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in names:
            if name.startswith(".") or name.lower() in ("thumbs.db", "desktop.ini"):
                continue
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                data = f.read()
            if name.lower().endswith(TEXT):     # the same, whichever line endings Git uses here
                data = data.replace(b"\r\n", b"\n")
            files[PLUGIN + "/" + os.path.relpath(path, SOURCE).replace(os.sep, "/")] = data
    return dict(sorted(files.items()))


def packed_files():
    try:
        with zipfile.ZipFile(TARGET) as z:
            return {name: z.read(name) for name in z.namelist()}
    except (OSError, zipfile.BadZipFile):
        return None


def main():
    files = plugin_files()
    if files == packed_files():
        print("The file is up to date.")
        return
    if "--check" in sys.argv:
        sys.exit("The file doesn't match the plugin's folder: run  python streamdeck/pack.py")
    os.makedirs(os.path.dirname(TARGET), exist_ok=True)
    with zipfile.ZipFile(TARGET + ".tmp", "w") as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))   # (a fixed date: the same plugin, the same file)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    os.replace(TARGET + ".tmp", TARGET)
    print(f"{len(files)} files packed in {TARGET}")


if __name__ == "__main__":
    main()
