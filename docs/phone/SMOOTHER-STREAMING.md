# KiteOS Phone: smoother app windows on the Chromebook and the Fujitsu

Written 2026-12-11 on the Mac, after the macOS edition of KiteOS Phone
([kite-phone-mac](https://github.com/iwankurnia/kite-phone-mac), v1.0.0) turned
out visibly smoother than KiteOS Phone on KiteOS with the same phone (Iwan's
Sense 10, Android 17) over the same Wi-Fi. Nothing here is built or tried yet.
Continue on the Fujitsu: measure first (§1), then work down the list, trying
each step on the device before committing (request → try on the device →
owner's OK → commit, push, release).

## Why the Mac is smoother

1. **Decoding (the main reason).** KiteOS runs the stock `scrcpy` program,
   which decodes H.264/H.265 in software with FFmpeg (scrcpy has no hardware
   decoding). Every frame of every window is decoded by the processor, copied
   to the GPU through SDL, drawn, then composited again by Wayfire. The Mac
   edition has its own client: the compressed frames go straight to an
   `AVSampleBufferDisplayLayer`, decoded by the M2's media engine
   (VideoToolbox) and scaled on the GPU; no decoded picture passes the
   processor.
2. **The machines.** A low-power Celeron (Chromebook) decoding video in
   software runs near its limit, so any other work shows as uneven frames. The
   Fujitsu (10th-gen Core, AX201 Wi-Fi) has more room but pays the same way.
3. **Frame pacing.** The Mac shows each frame at once (`DisplayImmediately`)
   at the next refresh. On KiteOS a frame passes SDL, Wayland and Wayfire,
   and each can hold it a refresh.
4. **Scrolling.** The Mac sends the trackpad's precise fractional deltas as
   fractional scroll steps, tuned with the owner: **64 points of finger travel
   = one wheel step** (Android scrolls 64 dp a step), **one axis per gesture**
   (the first 3 points decide; the rest and its glide stay on that axis),
   **40 % of the Mac's momentum** (none felt abrupt, all of it ran on).
   KiteOS turns the touchpad into SDL wheel clicks, or since kite-phone 1.2.10
   / plug-ins 0.5.20 a finger drag in phone windows.
5. **Not the reason:** the phone side is the same (encoder, scrcpy-server,
   30 fps / a few Mbit/s on Wi-Fi). The Mac asks the phone for 70 % of its
   pixels, but a 1× Chromebook screen already asks for fewer.

## 1. Measure first (both laptops, about 10 minutes)

- `top` while scrolling a feed in one phone window: `scrcpy` at 80 % or more
  of a core = decoding is the limit.
- `intel_gpu_top` (package `intel-gpu-tools`; ask before installing): the
  video engine idle while the CPU is busy confirms it.
- `vainfo` (package `vainfo`): which codecs the iGPU decodes (Gemini/Jasper
  Lake and Comet/Ice Lake should list H.264 and HEVC).
- The taskbar's "N fps" while scrolling (from `--print-fps`): 30 is the
  target; under about 25 the decoder is falling behind.
- Write the numbers (per laptop, H.264 and H.265, one and three windows) into
  this file before changing anything.

## 2. Quick changes (settings only)

| # | Change | Where | Why | Battery |
|---|---|---|---|---|
| 2a | **Codec by laptop, not only by phone** | `sessions.best_codec` (H.265 whenever the phone encodes it; owner's choice 2026-12-08 for busy Wi-Fi) | Software H.265 decode costs about twice H.264. Owner decides from §1's numbers: e.g. H.264 when there is no VA-API path and the CPU is weak, H.265 kept on a clean link or once §4 decodes in hardware. | Less with H.264 on CPU |
| 2b | **Make sure SDL draws on the GPU** | `sessions.scrcpy_env`; scrcpy's log should say `Renderer: opengles2`/`opengl` | A `software` renderer also draws every frame on the CPU. `LIBGL_ALWAYS_SOFTWARE` is set only for `vmwgfx`; add `--render-driver=opengles2` if needed. | Less |
| 2c | **Laptop Wi-Fi power saving off while a window streams** | the agent's `renew_link(streaming=True)` path, laptop side (`iw dev <if> set power_save off`, back on when the last window closes) | Power save batches packets: looks like stutter. The phone side already does this through the companion. | A little more, only while streaming |
| 2d | **Faster CPU policy while streaming, plugged in only** | kite-power / the power modes | A Celeron on Balanced ramps too slowly for software decode. Never in Battery saver; only on mains while a window streams. | More, plugged in |
| 2e | **Fewer pixels on scaled screens (trial)** | `sessions.follow_display` (and the window's size in pixels) | The Mac asks for 70 % of its pixels and scales up. The owner tried fewer pixels on KiteOS on 2026-12-08 and went back to the laptop's own (see the comment in `scrcpy_env`), so this is a measured trial on the Fujitsu's scaled screen only, his call. | Less |

## 3. Scrolling (port the Mac's tuning)

In the touchpad path for phone windows (compositor `kite-wayfire` plug-in
and/or kite-phone's input handling):

- fractional scroll steps from libinput's continuous values, **64 points per
  wheel step** (the Mac's `Geometry.trackpadPointsPerNotch`);
- **one axis per gesture**: accumulate the first 3 points, lock to the larger
  axis, zero the other until the next gesture begins (the Mac's
  `ScrollAxisLock`);
- **a short glide**: pass kinetic/momentum events at 40 %
  (`Geometry.momentumShare`), or none if the finger-drag path is kept;
- keep the finger-drag mode (2.1.20) if the owner prefers it, but add the axis
  lock there too: it is what made the Mac feel steady.

Code to copy from: kite-phone-mac `Sources/KitePhoneStream/Geometry.swift`
(`scrollAmount`, `ScrollAxisLock`, `momentumShare`) and its tests in
`Tests/KitePhoneStreamTests/GeometryTests.swift`.

## 4. The real fix: decode on the GPU (a week or more)

Option A (the Mac's way, recommended): **KiteOS Phone's own client**
instead of the `scrcpy` program for app windows.

- Python keeps the scrcpy-server protocol and controls (push the server, one
  file per session because the server deletes its own jar; `adb forward`
  `localabstract:scrcpy_<scid>`; the video socket header and 12-byte packet
  headers; the control socket's messages).
- GStreamer does the picture: `appsrc ! h264parse ! vah264dec !
  gtk4paintablesink` (or `waylandsink`), H.265 the same with `h265parse !
  vah265dec`, inside the kite-decor window. Frames stay on the GPU from
  decode to screen.
- The protocol is mapped out, tested, in kite-phone-mac:
  `Sources/KitePhoneStream/StreamSession.swift` (connect, sockets, retries),
  `StreamProtocol.swift` (headers), `ControlMessage.swift` (every control
  message incl. RESIZE_DISPLAY 21, START_APP 16, RESET_VIDEO 17),
  `ServerArguments.swift`, `NALUnits.swift`, with their tests.
- Lessons from the Mac port that apply here:
  - scrcpy-server 5.0.1 **deletes its own jar on start**: push it for every
    session, to its own file (`/data/local/tmp/kitephone-<scid>.jar`).
  - A flex display's resize only clips the long side to `max_size`
    (`Size.constrain(..., false)`): scale **both** sides yourself or a
    full-screen window gets bars at its sides.
  - Count a stream that never showed a picture as a quick failure, so a
    dropped adb link while pushing gets its retry.

Option B (smaller): build scrcpy with FFmpeg's VA-API hwaccel. Decoding
leaves the CPU, but each frame is copied back for SDL and it is a patched
scrcpy to keep up. Less gain.

Expected gain (A): per-window CPU from most of a core to a few percent,
several windows smooth at once, and less battery, which KiteOS's
battery-first rule favours.

## Suggested order

1. Measure (§1) on the Fujitsu and the Chromebook, write the numbers here.
2. 2b (GPU renderer) and 2a (codec) with the owner's call: likely most of the
   gain on the Chromebook.
3. 2c, 2d; 2e only as a trial he asks for.
4. §3 scrolling.
5. §4 GPU decoding if it is still not smooth enough.
