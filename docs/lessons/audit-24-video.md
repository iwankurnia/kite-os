# Audit: subtitles in Video, words and pictures (27 December 2026, branch claude/picture-subs at 481bc168)

By somebody who did not build it. The released app (8039e45d) and this one side by side, each on a desk of its own, with the same films; what is on the screen was noted every 15 ms. The films came from
ffmpeg and from tests/shell/picfilms.py. No product code was changed. **Nothing found stops a release; 1 to 4 should be mended before it.**

## Found
| | How bad | What |
|---|---|---|
| 1 | medium | **Each jump that looks for the line that is on leaves a pipeline and two file handles behind for good.** `substream.before()` on two.mkv or DVD.mkv: 6 handles after the first time, 86 after 41. With the usual limit of 1024, GStreamer began to fail before 530 (`gst_bus_timed_pop_filtered: ... poll != NULL`). In the app 53 handles became 142 in 2,600 random actions. What Video itself does at the limit was not tried. **The released app has it too** (`subline.py`, .mkv only); now it is also for pictures in .ts, .m2ts, .vob. Cause: substream.py:314, `track` holds the pipeline and the demuxer holds `track`. Mend, tried on a copy (6 became 4 and stayed there): keep the number of `demux.connect`, `demux.disconnect(number)` after the state NULL |
| 2 | medium, for a damaged or hostile file | **An .idx whose places have nothing of its language keeps a whole core busy: also when paused, also after another film was opened, until the window is closed** (998 and 1000 ms a second). 100,000 places into a .sub of 6 MB with packets of filling only. Cause: picfile.py:187, `steps()` searches up to 4 MB for each place and gives nothing back meanwhile, so `_work` (picfile.py:269) never sees that it was closed. 1,500 such places, as an .idx with the wrong number for its language would have: 5.6 s at each jump. Mend: `steps()` yields None (or asks a "closed" function) after each place, and stops after some 50 places without anything |
| 3 | low, worse than released | **A long line with a short one inside it is gone after the short one, also after a jump.** 5 to 9 s "two long", 6 to 7 s "inside two" in an .mkv, jump to 8 s: the released app shows "two long", this one nothing. (Played through, both lose it.) Cause: picsub.py:822, `Timeline.at` knows only the last line that began. Two lines that begin together: only the second is shown, as released. Mend: for words, all lines with start <= now < end, one below the other; this mends 4 in part |
| 4 | medium, new with .ass beside a film | **Drawings in .ass files are shown as words, and in place of what is said**: `{\p1}m 0 0 l 100 0 ...` is on the screen as "m 0 0 l 100 0 100 100 0 100", and the line said at the same time is not. A sign during a sentence takes the sentence away and does not give it back. Files with styles are full of both. Cause: picsub.py:135 takes the braces out and keeps the drawing; and 3. Mend: leave out what follows `\p1` (or higher) up to `\p0`, and 3. Tracks inside a film have the same through GStreamer, as released |
| 5 | low | **A recording whose shape changes (4:3, then 16:9) keeps the first shape for its picture subtitles.** Two .ts one after the other: the sink has 64/45, `pic_view.film` still says 1.333. So the pictures are laid on a film that is a quarter too narrow (from the code: such a file with subtitles was not made). Cause: kite-video:501, `set_film` only in `_ready`. Mend: also at `notify::caps` of the video pad, through an idle |
| 6 | low | **The limit of 64 MB for what is kept does not hold for long.** `Timeline.size` counts a picture when it is added and again, larger, when it is taken out, for it was made ready in between: -155 MB after 20 full HD pictures. Cause: picsub.py:795. Mend: count five bytes a pixel, ready or not |
| 7 | low | `ass.mkv` (7 KB, a try) is in the top folder of the repository since e0271a13. In the worktree it is deleted, but not committed |
| 8 | low | A subtitle file that cannot be read is chosen without a word: an .idx without its .sub gets its dot in the menu and nothing is ever shown. As released for damaged .srt; new for .idx and .sup |
| 9 | low, hostile only | Reading cannot be stopped: 60 MB of empty .sup pieces 1.6 s, a .sub of 286 MB without .idx 17 s, and each is read twice (for the menu and for the film). A DVB packet of 65 KB with 60 regions and thousands of tiny objects: 0.66 s on the film's thread |
| 10 | low | .ass beside a film: Cyrillic, Greek and Chinese code pages come out as Western letters (for .srt so too, as released); UTF-16 without its mark: nothing |

## Was so in the released app, and still is
`{\an8}` is shown as it is; a line with tags and a bare "&" shows its tags; .srt in Windows-1251 and -1253 comes out as Western letters, and the dash of Windows-1252 as a control character; WebVTT inside .mkv and .webm (as ffmpeg writes it) shows nothing;
a named pipe called film.sub holds the window up for good, in both.
The .vob from ffmpeg, opened paused at 5.5 s, showed the film's picture of 0.7 s in both apps (the subtitle was the right one for 5.5 s); not looked into further.

## Held
- **Words, played through:** .mkv, .mp4, a film without a picture, .srt beside a film: the same lines at the same moments (within 0.05 s), and .ass beside a film now shows. UTF-8 with and without its mark, UTF-16 both ways, Windows-1252; files that are empty, full of
  zeros, out of order, without a last blank line, with ends before beginnings; 3,600 lines in 0.25 s: as released or better.
- **Jumps, changes of track, Off and on, another file,** paused and playing: right, but for 3. The released app hung for good at the first change of track while paused; this one never did.
- Resuming in the middle of a line (words, DVD, .sup), Off for the next film, a film cut short, a film deleted while it plays.
- **2,600 random actions** (open, jump, drag, track, file, pause, sound, size, full screen; 5 to 400 ms apart, 19 films): always an answer, no traceback, no thread left (15 to 21), one film open. Memory 189 MB, 203 MB, 221 MB. 31 films opened and closed: every demuxer gone.
- Closing the window in the middle of a reader's work, six kinds: the program ends.
- **Battery:** paused, with words or a picture on: 0 wake-ups, 0 ms, both apps. Playing with words: 322 wake-ups and 44 ms a second, released 365 and 49; off: 317 and 40, released 372 and 45; the Blu-ray film: 96 and 14, released 123 and 15.
- Hardware decoding and the direct way are kept: `vavp8dec`, `waylandsink`, `memory:VAMemory`, as released.
- **Films made by ffmpeg** rather than by the builder's own code: PGS and VobSub in .mkv, VobSub in .mp4 and .vob, DVB in .ts whose clock begins at 50,000 s and where it starts anew: right times. For .ts checked against the clock in the film, for the others only against the times ffmpeg names.
- Places: Blu-ray for a wide film, DVD, television, .idx, .sup, .vob with .IFO; light at 1366x768; dark at 1920x1080 and 125 %, full screen and 360 px wide: whole, above the controls.
- The builder's tests: 71 passed.

## Not in the app, so not tried
Speed, subtitle delay, settings for size and look, repeat, playlists, the next film, chapters, addresses (it only takes files; so there is no second reader of a stream).

## Not proved
A real Blu-ray, DVD or recording; the Chromebook; a slow disk or share; a film still being downloaded; a real hour (the random use took some four minutes); how colours that change within a line look; DVDs of 4:3 whose black bars were cut off (picsub.canvas_rect takes them for 16:9, from the code).

## Mended by the builder (27 December 2026)
Each with a test that was seen to fail without the mend, but for 5 and 8, which were looked at on a desk (their tests only read the code).
| | | |
|---|---|---|
| 1 | d8d5ec97 | The look back lets go of its handlers, and nothing it keeps leads to a pad; the list of a .vob's streams did the same. Open files counted over 36 jumps in four kinds of film, and over 24 in the app: 27 before, 27 after |
| 2 | 5bc7778c | A place without anything gives the word back; after 50 one after the other the file is given up; closing ends it at once |
| 3 | be79b844 | Words stand until their own end, one below the other, also after a jump, for which a .mkv is now always read back (about 10 MB of a full HD film). Six lines at the foot and three at the top at most |
| 4 | be79b844 | Drawings are left out. What has a place of its own, or stands high by its style, is a sign and goes to the top; what is said stays whole at the foot. The same for tracks inside a film: `.ass` is taken as it is now, not through GStreamer's reader. A sign is not at its very place in the picture: that would need its size and turn too |
| 5 | e72f0005 | The shape is followed in the middle of the film (a made .ts, 4:3 then 16:9) |
| 6 | 5bc7778c | Five bytes a pixel, ready or not |
| 7 | 9984af68 | Gone |
| 8 | e72f0005 | "No subtitles can be read in NAME", or that the .sub is not there; the file leaves the menu and the film's own subtitles come back |
| 9 | 5bc7778c | Reading asks whether it is still wanted, and is done once for the menu and the film; a .sub of 140 MB without .idx takes 0.25 s (it was read in steps of 8 KB). The packet of tiny television objects: below 0.3 s on the laptop, 1.6 before |
| 10 | be79b844 | The letters are guessed from the text, the same way for every file with words: Cyrillic (two), Greek, Hebrew, Arabic, Thai, Chinese (two), Japanese (two), Korean, central European, Turkish, western; UTF-16 without its mark. A guess: very short files, and Hungarian's two long letters, may come out wrong |

Of what was so in the released app: `{\an8}` stands at the top, a bare "&" is one, Windows-1251, -1253 and the dash of -1252 are right, a pipe called film.sub is passed over. **WebVTT inside .webm and .mkv shows now** (D_WEBVTT/SUBTITLES as ffmpeg writes it, S_TEXT/WEBVTT as mkvmerge does;
films made by both looked at): GStreamer's demuxer calls it "unknown" and playbin lets it fall, so the track gets the name of plain words before playbin sees it (`substream.name_tracks`; DVB pictures in .mkv the same way). `.vtt` files are read by ourselves:
who speaks, classes and times are left out, `line:` near the top goes to the top. **A jump reads the seconds before it only when the jumping has stopped** (0.7 s after the last of several), and a look that is under way ends at the next jump: eight quick jumps, two looks.
The test by ffmpeg itself is passed over in the tests' container, which has none; it was run in one that has. **Stays:** the first picture of ffmpeg's .vob after a paused start (not looked into).
