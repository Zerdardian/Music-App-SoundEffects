# Changelog

What's new in the Sound effects plugin for Music Player, newest first.

**1.7.0** (2026-12-26)
- A sound's picture (the one its alert shows; of a video its first picture) can be shown by other plugins: Stream helper 1.16.0
  shows it on the button of its reward in the tab Quick of its dock in OBS, in color while the reward is on and grey while it's off.
- The Sound effects dock in OBS (OBS overlay 1.13.0, link /dock/sounds): your sounds as big pads in the colour of their group,
  with the sound's picture when it has one, and chips for each group; click one to play it. What plays and how far, ■ Stop, and
  “Chat sounds: on/off” (the viewers' rewards, Power-ups and commands, as the Stream Deck key). Sounds that are turned off aren't in it.

**1.6.0** (2026-12-25)
- What's said in chat is for each way on its own: a chat command, channel points and Bits each have their own texts (for a sound
  they choose, a random one and a rare one), and say them or not on their own. Your texts from before are copied to each way;
  those with {bits} only to Bits. With Stream helper 1.15.0 they're in the window of each command, reward and Power-up; without
  it, behind “What's said in chat…” on the pages Channel points, Power-ups and Chat commands.
- The page Texts only has the texts in the alert now.
- A sound's own texts in chat (Alert and texts tab of its window) are for each way too: Channel points, Bits and Chat command.
  They're the same texts as “This sound only” in the card of its reward, Power-up or command in Stream helper: changed in one
  place, they're changed in the other. Its texts from before are copied to each way.
- A sound's own reward and Power-up (Twitch tab of its window) have “Per stream” too. Saving that window only changes what you
  changed there: a cooldown (or anything else) changed in Stream helper while it was open stays. Stream helper's list of rewards
  shows a change made here at once.

**1.5.4** (2026-12-25)
- A sound with a video that's picked at random: the dice roll in the main box (the box of sounds without a video), and when
  they stop, its video plays in its own box, together with the sound. Before, the dice rolled big in the box of the video.

**1.5.3** (2026-12-25)
- A sound's reward (Twitch tab of its window) has “Its picture: Change on Twitch… ↗”, which opens the page on Twitch where you
  change the reward's picture (Twitch doesn't let a program send one). Needs the plugin Twitch 1.12.0.

**1.5.2** (2026-12-25)
- Right-click a sound: **On** turns it off or on, and **Picked at random** sets how often it comes up (Often, Sometimes, Rare,
  Never), without opening its window. A sound that's off shows “off” and isn't played by chat, the Stream Deck, other plugins
  or at random; you can still play it yourself in the window.
- Its reward and Power-up are turned off on Twitch with it, and on again when the sound is turned on (if they were on before,
  and you didn't turn them on or off yourself meanwhile). One that's still used just then: a Power-up plays a random sound
  instead, as Bits can't go back; channel points go back.

**1.5.1** (2026-12-25)
- A sound's window, and the windows opened from it (green screen, its picture, rising prices, a longer file, adding a video),
  only make the window they're opened from wait: the player's other windows go on taking clicks (with player 1.24.1; before
  that as it was).
- No error in the log any more when its settings window closes.

**1.5.0** (2026-12-25)
- Another frame as a video's picture: in the window of a sound with a video, Its picture › Another frame… shows the video as it
  is and with its green screen, a row of pictures from it, a slider, and ◀ ▶ (or the arrow keys) for one frame at a time. Its
  pad, its Stream Deck key and its alert then show that frame; “The first” goes back to the first one. Kept when you press Save.
- With a green screen, the see-through picture is from the same moment, also when the see-through copy is made again. A new
  video starts at its first frame.

**1.4.0** (2026-12-24)
- Green screens: in the window of a sound with a video, Green screen › Set up… takes a colour out of the video: green, blue, or
  one you pick by clicking on the video (click more spots to take a little more). Choose how much is taken out and how soft the
  edge is, and tick “Take the green glow off the edges”. The preview plays the video with it taken out, on checks, black or white.
- When you save the sound, a see-through copy of the video is made once, in the background (a WebM, a few seconds for a short
  video). OBS then plays that finished file, with nothing behind it. Until it's there, the video plays as it was; after a change,
  the old copy plays until the new one is made. The tile shows ⏳ meanwhile.
- The tile on the soundboard and the Stream Deck key show the first picture without the green, on black.
- A see-through video needs OBS overlay 1.10.0 (player 1.24.0); with an older one the video plays as it is, green and all.
- A sound can be in more than one group: “Also in” in the window of a sound, or in the menu of its tile. Its own group gives it its
  colour; in every group it's in, it shows when that group is chosen and can be picked at random (rewards, commands, the Stream Deck).
  Removing its own group makes the next one its own.
- Stream Deck plugin 1.1.1: a dial of a group also has the sounds that are in that group as well.
- A tidier window: the groups are on the left, with how many sounds each has, “+ New group”, and Show: rare ones, those with a
  video, those with a reward. One “＋ Add” button has Sounds…, From a longer file… and A video…. The sounds are pads in the
  colour of their group; a video's first picture fills its pad. The one that plays gets a green edge that runs round it, and
  the bar at the bottom shows what plays and what's next, with Stop, the volume and where it plays.
- “⇅ Sort” next to the search: My order (the one you drag), A–Z, Newest first, Most played, Shortest first or By group, and show
  them as pads, small pads or a list. Only My order can be dragged; the others only change what you see. It's the same in every
  group and stays as you leave it. (Newest and most played count from now on.)
- When the window is narrow, the groups are in a menu under the name of the group instead.
- “％ Chances” (also in the menu of a group): how likely each sound is when a random one of a group plays, with what picks
  from that group (rewards, Power-ups, the chat command). It follows your changes while it's open; double-click a sound to change it.
- Fixed: with Sound effects in a window of its own, adding a video, a part of a longer file, or opening a sound's settings
  brought the player's main window up over it. Those windows now belong to the Sound effects window, and open over it.

**1.3.0** (2026-12-24)
- Sounds with a video: add an MP4 (or another video), and choose “A sound with its video”. Its sound plays like every sound, and the
  video plays in the alert in OBS at the same moment: the sound waits until OBS has the video. An MP3 stays a sound as before.
  The video is made once into a small MP4 for OBS (at most 2 minutes and 720p); your own file isn't changed. This needs ffmpeg.
- “Only its sound, a part of it…” opens the window for a part of a longer file, with a new tick “Keep the picture”: the part of the
  video plays in its alert too.
- In the window of a sound (tab Alert and texts): a video for any sound (Choose… or None), what it shows (in the alert's box, or only
  the video), its sound (the video's own, the sound file with the video silent, or no sound) and its box. The window warns when that
  box isn't open in OBS: then only the sound plays.
- Boxes: Settings › Sound effects › Alert in OBS has a table of boxes, each one a browser source in OBS with its own link (?box=2) and
  look. Choose where sounds with a video go and where the others go; a sound can choose its own. Each box shows its own alerts.
- “Try it in OBS” for a sound with a video plays its sound too, together with the video, as it's set in the window (also before
  you save).
- The alert of a sound with a video goes as soon as the video ends. Alert in OBS › Sounds with a video: how it comes in and how it goes
  (at once, fade, zoom from small or big, slide from each side, pop, blur, wipe or spin), how fast, and whether the whole video shows
  (in its own shape, nothing cut off) or fills the box. A sound can have its own, in its window.
- “Only the video, filling the source”: for a sound (Shows) or a box (Look), the video uses all of the browser source in OBS, with
  nothing around it.
- Tiles of sounds with a video show its first picture, and 🎬 next to the length.
- “From a longer file…”: the video plays along next to it while you listen to a part, with the time on it.
- Fixed: listening to a part in “From a longer file…” while the Stream Deck was connected turned Sound effects off.
- Stream Deck plugin 1.1: the key Sound Effect of a sound with a video shows its first picture, with the name over it and a green
  frame while it plays. Settings › Sound offers the update.
- Needs Music Player 1.23.0 (OBS overlay 1.9.0).

**1.2.0** (2026-12-24)
- A plugin for the Stream Deck of its own, “Sound effects”, next to the music keys of Music Player. Settings › Sound installs it (and
  updates it: it comes with Sound effects). Keys: Sound Effect (one sound or a random one; “Press again” while it plays: stop it, play
  it again or one more; and a volume of its own), Stop Sounds, Sound Volume (up, down or mute), Viewer Sounds On/Off (pauses your
  viewers' rewards, Power-ups and commands, also on Twitch), Again (the last sound once more) and Music While a Sound Plays.
- Dials for the Stream Deck +: the volume of the sounds (press: stop them), and a soundboard (turn through your sounds, all or one
  group; press to play; it shows what plays).

**1.1.0** (2026-12-21)
- A sound from a longer file: choose the part you want from a video, a long recording or a song in the player, listen to it, give it
  a name and add it. You can take more than one from the same file. “From a longer file…” is next to “Add sounds…”, and dropping a
  long file or a video on your sounds opens it too. For a song there's also “Make a sound effect…” when you right-click it. The
  file itself isn't changed. This needs ffmpeg, a free program; without it, the window says how to get it.
- Wait between sounds: with “Waits for its turn”, choose how long it stays quiet after a sound, from 1 second to 5 minutes. There's one
  for the sounds you play yourself and one for those from Twitch (channel points, Bits, commands and Stream helper). The music comes
  back during a longer wait.
- Several texts: on the new page Texts, type as many as you like for your chat and for the alert. One of them is picked each
  time, never the same one twice in a row. There are lists for a sound that viewers choose, a random one and a rare one,
  and you choose which of those are said in chat. What you had typed before stays.
- New in the texts: {group}, {points} (what your channel points are called) and {times} (how often this sound played since you
  started the player), also {sound} in the alert.
- Type { in a text, and a list opens with everything that can be filled in and what it is.
- The alert has six variations: Card, Unlocked, Speech bubble, Banner, Big letters and News line, or ones you make
  yourself. Choose one for each kind of sound, or a different one each time.
- A sound can have its own variation, colour, and texts for chat and the alert. Its window has three tabs now, with a
  drawing of the alert and its name for your own CSS.
- Bits: on the new page Power-ups (Bits) you make Power-ups for a random sound or one sound, each with its own number of Bits,
  cooldown and most times per stream. A Power-up you made on Twitch yourself can play a sound too. Your channel needs Twitch's
  Custom Power-ups, and Twitch asks you once to allow it.
- Bits can't be given back, so a sound that's paid with Bits always gets a place in the line, at the front if you like, and Stop
  asks first. The Power-ups are paused when the sounds have no output, during “Starting soon…” and “Break…”, and while you
  aren't streaming.
- A reward for channel points can get more expensive each time it's used: by a number of points or a percentage, up to the most you
  choose. It goes back with a new stream, or some minutes after the last use. It's in the sound's own window, tab Viewers, and on the
  page Channel points. If the points go back, the price doesn't go up. Never for Bits. With Stream helper it's the same setting as there.
- Change the description of a reward, what viewers read on Twitch: under each reward on the page Channel points, or in the
  sound's own window. If Twitch's AutoMod doesn't accept it, the page says so.
- The alert shows how many Bits it was, can have its own variation for them, and {bits} works in every text.
- Other plugins can play your sounds, such as Stream helper with a command or a timer.
- With Stream helper, !sound, the commands of your sounds and their rewards are in its lists, so the pages Chat commands, Channel
  points and Power-ups (Bits) are hidden here.
- Needs Music Player 1.21.1.

**1.0.2** (2026-12-20)
- The player finds new versions of this plugin by itself now: Settings › Plugins › Downloaded. Tick “Update by itself” there if you
  don't want to press a button for them.

**1.0.1** (2026-12-20)
- The first version to download. It has a place of its own, and doesn't come with the player.

**1.0.0** (2026-12-20)
- Your sounds on tiles, in groups: click one to play it, or let the player pick a random one.
  Each sound has its own volume, the part of it that plays, and how often it's picked. The sounds can have their own
  output, such as a channel in Wave Link. Choose what the music does meanwhile, and if a new sound waits for its turn.
- Channel points (with the Twitch plugin): a reward for a random sound, of all of them or of one group, and a reward for
  one sound. Each has its own price, cooldown and most times per stream. Your chat reads what a random one was. If a
  sound can't be played, or you press Stop before its turn, the viewer gets the points back by itself. The rewards are
  paused while you aren't streaming, and during “Starting soon…” and “Break…”; turn that off if you like.
- Chat commands: !sound for a random one, or a command for one sound, such as !trombone. Choose who can use them, and
  how long a viewer waits before the next one.
- An alert on your stream (with the OBS overlay plugin): the name of the sound and who played it. For a random one, names
  roll by first, and a rare one is gold. Large or small, from any side, and a sound can have its own picture and text.
- Keys on a Stream Deck: one sound, a random one, or stop them all. A dial can change their volume.
