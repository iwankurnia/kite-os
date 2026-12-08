# Your phone's apps on KiteOS

KiteOS Phone shows your Android phone's apps as windows on the computer. Each app gets its own window and taskbar
button, and you can open them from Start. You use them with the mouse, keyboard and touch screen, and the
phone's sound plays on the computer. Underneath it is scrcpy over adb (Android's developer connection). Nothing
goes through the internet.

It is not on the ISO. Install it from **App Centre > Home > KiteOS extras > KiteOS Phone > Install** (or
`kite-update --add kite-phone`); **Remove** there takes it away again. It comes from your KiteOS release on GitHub,
checked like every update, and brings scrcpy and adb with it (about 40 MB), so there is nothing more to install;
afterwards `kite-update` keeps it up to date.

You need Android 11 or later. Phone apps on separate windows need Android 13 or later.

## Connecting a phone for the first time

**On the phone:**

1. Settings › About phone › tap **Build number** seven times. This turns on Developer options.
2. Settings › System › Developer options:
   - **Wireless debugging** on (computer and phone on the same Wi-Fi), or
   - **USB debugging** on, if you use a cable.

**On KiteOS**, open **Phone**:

- **Wi-Fi, QR code:** choose **Pair a phone**. On the phone, go to Wireless debugging › **Pair device with QR
  code** and scan the code on the screen.
- **Wi-Fi, pairing code:** if the phone can't scan, choose Wireless debugging › **Pair device with pairing code**
  on the phone. Open **Use a code or an address instead**, type the address and the six digits it shows,
  and click **Pair with code**.
- **Cable:** plug the phone in and tap **Allow** on the phone when it asks about USB debugging. That's all.

Pairing gives this computer full control of the phone. Only pair computers you trust.

From a terminal:

```
phonectl pair                    # shows the QR code to scan
phonectl pair-code ADDR CODE     # "Pair device with pairing code"
phonectl connect ADDR            # an already-paired phone at ip:port
```

## After that

- On Wi-Fi the phone reconnects by itself whenever both are on the same network and Wireless debugging is on.
  Android switches Wireless debugging off after a restart or a Wi-Fi change on some phones. If that happens,
  switch it on again.
- The phone's apps are in Start (search finds them) and in the Phone app only **while the phone is connected**.
  They leave the moment it goes away, and come back when it reconnects.
- **On the phone** (companion setup, opened after pairing): the KiteOS accessibility service, no battery
  restrictions, auto-start and the **KiteOS** Quick Settings tile. Then, while the computer is connected, the
  phone does not sleep or lock by itself: after a quiet spell the **KiteOS lock** appears (touch and hold to
  unlock; Back does nothing), and with the tile on the phone switches Wireless debugging on whenever it joins
  Wi-Fi, so the computer finds it again by itself.
- Open an app from Start or from the Phone app. Opening it again brings its window forward.
  A window with the app's icon opens at once and gives way to the app when the phone has started it.
  Closing the window closes the app on the phone too (it leaves the phone's recent apps), unless the phone's
  own screen is showing it.
- **An app's window** has Android's **Back** at the left of its title bar, and Up and Down scroll (the next or
  previous video in TikTok, Reels and Shorts). The switch left of minimise sets how the app fits its window:
  **following the window** (the default: it lays out again when you resize it) or **the phone's own size**
  (for apps such as TikTok that come out too big when they follow it). The app reopens the new way, and KiteOS
  remembers the choice for that app (`~/.config/kite/phone-fit`, or `phonectl fit APP-ID`). The button beside
  it shows the app on the **whole screen**; **F11** brings the window back.
- **The phone's own screen:** click the phone in the Phone app (it shows your wallpaper) or choose **Phone screen**
  in Start: its whole screen in a window, the KiteOS lock out of the way until you close it.
- **What the phone plays** shows under the phone in the Phone app and in Quick settings, with previous, play/pause
  and next. The phone's sound plays here for the whole connection (**Play the phone's sound here**).
- **Protected videos** (DRM) are black here and Android refuses input to them; the app then moves to the phone's
  own screen so you can scroll there, and comes back here when the next video can be shown.
- **The taskbar** shows the phone beside Wi-Fi while it is connected, with how quickly it answers ("19 ms";
  "USB" on a cable).
- **The phone's status** is beside its name in the Phone app and at the top of Quick settings (only while it is
  connected): Wi-Fi, mobile network and battery as in Android's status bar, and how quickly the phone answers.
  It is read from the phone only while one of the two is open.
- **Reconnect:** a phone that is away is looked for by itself (soon, then every 15 s; every minute in Battery
  saver), by its Wi-Fi announcement and at its last address. The Phone app's **Reconnect** button, or
  `phonectl reconnect`, tries at once and says so when the phone cannot be reached.

## Phone settings

Open **Phone** and click the gear button.

- **Connection:** the phone's name and how it is connected. **Disconnect** drops a Wi-Fi connection and closes
  its windows. **Connect by address** connects to a phone that is already paired, at the ip:port shown in
  Wireless debugging.
- **Turn off the phone's screen:** the phone's own screen goes dark while its apps are open here. The apps keep
  running and the windows keep working. This saves the phone's battery. From a terminal:
  `phonectl set screen-off on`.
- **Play the phone's sound here:** the first window carries the phone's sound. Turn it off to keep the sound
  on the phone; it applies to apps opened after the change. From a terminal: `phonectl set sound off`.
- **Read the app list again** and **Forget this phone**.

## When the phone is locked

You can leave the phone locked while you use its apps here. While windows are open, the KiteOS companion app on
the phone shows a black screen over the lock screen that says the apps are open on your computer. It keeps the
phone from falling asleep: a sleeping phone switches every display off, and the windows here would go black.

- It unlocks nothing. Press **Back** on the phone and the lock screen is there as before.
- After you press Back, KiteOS leaves the phone alone. If it then falls asleep, the windows go black until you
  wake it or open another app from KiteOS.
- It goes away when you close the last window. If the computer goes away (lid closed, cable pulled), it goes
  away by itself within 5 minutes.
- With **Turn off the phone's screen** on, the phone's screen stays dark the whole time.

**After the phone restarts, unlock it once.** Until the first unlock Android runs no ordinary app, so a window
would stay empty. KiteOS tells you when that is the case.

## Battery

- **Computer:** while a phone is paired, a small agent and adb wait for it (no polling: adb reports changes).
  Each open window costs about as much as a video playing. In Battery saver the windows run at a lower frame
  rate and quality.
- **Phone:** each open window encodes video, and the screen stays awake while windows are open. Turn on **Turn
  off the phone's screen** to save the phone's battery.

## Known limits

- One phone at a time.
- Android Studio's own adb takes a USB phone away from KiteOS while it runs.
- The phone's power button puts it to sleep, and the windows go black until you wake it.
