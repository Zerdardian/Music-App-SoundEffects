# Sound effects for Music Player

A plugin for [Music Player](https://github.com/Zerdardian/Music-App): your own short sounds on tiles, next to your music. Viewers of
your stream can play them too.

- Sounds in groups, each with its own volume, the part of it that plays, and how often it's picked at random.
- Take a sound out of a longer file: a video, a recording, or a song in the player. This needs [ffmpeg](https://ffmpeg.org), a free
  program.
- An output of their own if you like, such as a channel in Wave Link. The music goes softer meanwhile.
- **Channel points and chat commands** on Twitch: a random sound, or one sound. If it can't be played, viewers get their points back.
- **Bits**, if your channel has Twitch's Custom Power-ups. Bits can't be given back, so these sounds always get a place in the line.
- **An alert in OBS** with the name of the sound and who played it. A sound can have its own picture and text.
- **Keys on a Stream Deck**: one sound, a random one, or stop them all.

## Install

It needs Music Player 1.21.1 or newer.

1. Press **Code › Download ZIP** on this page.
2. In the player, open **Settings › Plugins › Downloaded**, press **Add a plugin…** and choose that file.
3. Turn it on. Your sounds are in the Tools panel: drop your files on it.

For channel points, Bits and chat commands, also turn on the plugin **Twitch**; for the alert, turn on **OBS overlay**. Both come with the
player. The keys need version 1.6 of the player's Stream Deck plugin.

The player tells you when there's a newer version, on that same page. Your sounds and settings stay.

## Make the zip file

`python make_zip.py` makes `dist/soundeffects-<version>.zip`, with only the plugin in it. The player of
everybody who has this plugin looks at the version in `soundeffects/plugin.json` on the main branch: raise it when a new version is
ready, and write in [CHANGELOG.md](CHANGELOG.md) what's new.
