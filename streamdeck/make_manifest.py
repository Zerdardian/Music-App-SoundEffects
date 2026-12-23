"""Write com.musicplayer.soundeffects.sdPlugin/manifest.json (run again after changing an action here)."""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "1.0.0.0"
PREFIX = "com.musicplayer.soundeffects."
KEYS = [
    ("sound", "Sound Effect", "Plays one of your sounds, or a random one from a group. Lights up while it plays."),
    ("stop", "Stop Sounds", "Stops the sounds that play or wait. Viewers whose sound still waited get their points back."),
    ("volume", "Sound Volume", "Volume up, down or mute, for the sounds only (choose in the settings). Hold to keep going."),
    ("viewers", "Viewer Sounds On/Off", "Pauses the sound rewards, Power-ups and commands of your viewers, and opens them again."),
    ("again", "Again", "Plays the last sound once more."),
    ("music", "Music While a Sound Plays", "Switches what the music does while a sound plays: softer, as it is, or paused."),
]
DIALS = [
    ("volumedial", "Sound Volume Dial", "Turn to change the volume of your sounds. Press or tap the screen to stop them.",
     {"Rotate": "Volume of the sounds", "Push": "Stop the sounds", "Touch": "Stop the sounds"}),
    ("boarddial", "Soundboard Dial", "Turn through your sounds (all, or one group). Press or tap: play it. Hold the screen: stop everything.",
     {"Rotate": "Choose a sound", "Push": "Play it", "Touch": "Play it", "LongTouch": "Stop everything"}),
]


def main():
    actions = [{"UUID": PREFIX + kind, "Name": name, "Tooltip": tip, "Icon": f"imgs/action-{kind}", "Controllers": ["Keypad"],
                "States": [{"Image": f"imgs/key-{kind}", "ShowTitle": False}]} for kind, name, tip in KEYS]
    actions += [{"UUID": PREFIX + kind, "Name": name, "Tooltip": tip, "Icon": f"imgs/action-{kind}", "Controllers": ["Encoder"],
                 "Encoder": {"layout": "$B1" if kind == "volumedial" else "layouts/strip.json", "TriggerDescription": what},
                 "States": [{"Image": f"imgs/key-{kind}", "ShowTitle": False}]} for kind, name, tip, what in DIALS]
    manifest = {
        "SDKVersion": 2, "UUID": PREFIX.rstrip("."), "Name": "Sound effects", "Version": VERSION, "Author": "Music Player",
        "Description": "Keys and dials for your sound effects, with the plugin Sound effects of the Music Player app: play a sound or a "
                       "random one, stop them, their volume, your viewers' sounds on or off, and a soundboard dial. Needs the app to "
                       "be running with Settings › Allow Stream Deck control turned on.",
        "Icon": "imgs/plugin-icon", "Category": "Sound effects", "CategoryIcon": "imgs/category-icon",
        "CodePath": "plugin/index.html", "PropertyInspectorPath": "pi/index.html",
        "OS": [{"Platform": "windows", "MinimumVersion": "10"}], "Software": {"MinimumVersion": "6.4"}, "Actions": actions,
    }
    with open(os.path.join(HERE, "com.musicplayer.soundeffects.sdPlugin", "manifest.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    main()
