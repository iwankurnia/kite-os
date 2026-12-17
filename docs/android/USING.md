# Android apps on KiteOS

The KiteOS Android Subsystem runs Android apps on the computer itself. Each app gets its own window and taskbar
button, and its own name and icon in Start. You use them with the mouse, keyboard and touch screen. Underneath
it is Waydroid: Android 13 (LineageOS 20) in a container that shares the computer's Linux kernel. It is not an
emulator, and it needs no phone.

It is not on the ISO. Install it from **App Centre > Home > KiteOS extras > KiteOS Android Subsystem > Install**
(or `kite-update --add kite-android`). **Remove** there takes it away again. It comes from your KiteOS release on
GitHub, checked like every update. Waydroid itself comes from Debian's trixie-backports, which KiteOS adds for
Waydroid's few packages only and takes away again when you remove the Subsystem. Afterwards `kite-update` keeps
it up to date.

You need a 64-bit Intel or AMD computer with about 4 GB free for Android only, or about 5 GB for With Google
Play. The set-up page says how much your choice takes and how much is free.

## Setting it up

Open **Android Subsystem** from Start and choose:

- **Android only** (chosen at first): Android without Google, with **F-Droid**, a store of free apps. It is about
  1 GB to download.
- **With Google Play**: Android with Google's apps and Play Store, about 1.4 GB. Google asks you to register the
  computer first; see below.

Then click **Set up Android** and type your password. The download carries on if you close the window. A download
that is cut off carries on from where it stopped. The images are checked against the sizes and checksums pinned
in this KiteOS release, so every computer on the same release gets the same Android.

Android's first start takes a minute or two. It unpacks and optimises its apps, and installs F-Droid on Android
only.

### With microG

microG is a free stand-in for Google's services. Apps come from **Aurora Store**, which has Google Play's apps: choose
**Anonymous** there, no Google account is needed. Once, open **microG Services** (in the Android Subsystem) and switch on
**Google device registration** and, for push messages, **Cloud Messaging**.

Apps that ask Google whether this is a certified device may refuse to sign in: X does, some banks and games do. Use
their website as a web app, or the app on your phone through KiteOS Phone.

### With Google Play: registering the computer

Google's Play Store refuses devices it does not know. After setting up, the Android Subsystem shows a
**Google Play** row with **Register…**:

1. Copy the number it shows (Google calls it the Android ID).
2. Open Google's page, sign in with your Google account, paste the number and confirm.
3. Wait a few minutes, then stop Android and open Google Play again.

Some apps (banking, some games and streaming apps) still refuse to run on Waydroid, with or without Google Play,
because Android tells them it is not a certified phone.

## Using Android apps

- **Opening:** Android apps are in Start (search finds them) and in the Android Subsystem. A window with the app's
  icon opens at once and gives way to the app when Android has started it. Opening an app that is already open
  brings its window forward.
- **Windows:** each app has its own window, with KiteOS's title bar and its own taskbar button. Make the window wide and
  an app shows its tablet layout, narrow and it shows its phone layout. **Esc** is Android's Back. (A kite-android built
  without its window service shows Waydroid's own windows instead.)
- **Android's own screen:** **Open Android** at the top of the Android Subsystem (or `androidctl full`) shows
  Android's home screen and settings in one window. While it is open, single app windows go away; they come back
  when you open the apps again.
- **Installing apps:** in F-Droid or Google Play, as on a phone; or double-click an `.apk` file in Files; or use
  **Install app file…** in the Android Subsystem. A new app shows up in Start within a few seconds.
- **Uninstalling:** each app's **…** menu in the Android Subsystem has **App info** and **Uninstall**.
- **Android's own apps** (Settings, Files, Contacts and the rest) are not in Start. They are under **Android's own
  apps** in the Android Subsystem, and in Android's own screen.
- **Files:** **Shared folders** in the Android Subsystem lists every folder in your home folder, each with its own
  switch; the change applies at once. Downloads, Pictures, Documents and Music are shared until you switch them off,
  as Android's Download, Pictures, Documents and Music; every other folder only once you switch it on. Videos
  becomes Android's Movies, any other folder a folder of its own name in Android (with " (KiteOS)" added when the
  name is one of Android's own, such as DCIM). What an Android app saves there is an ordinary file in your folder.
- **Clipboard:** text copied in an Android app can be pasted in KiteOS, and the other way round.
- **Internet:** Android uses the computer's connection.

## Battery

Android runs only while one of its apps is open.

- It starts when you open an Android app, which takes 30 to 60 seconds from cold.
- It pauses 10 seconds after its last window closes, and then uses no processor at all. It keeps its memory, so
  opening an app again takes under a second.
- It stops 5 minutes later (1 minute in Battery saver) and frees its memory, about 1.8 GB with one app open.
- **Stop** in the Android Subsystem, or `androidctl stop`, stops it at once.

So Android apps do not run, sync or show notifications in the background. That is the price of the battery rule,
chosen on purpose. Nothing of Android runs while no Android window is open, apart from a small KiteOS agent that
waits for you to open one and ends after two idle minutes.

## Apps made for phones (ARM)

Most phones have ARM processors, and some Android apps (many games, media and messaging apps) carry code made
only for them. Such an app does not install, or closes at once, until **ARM translation** is on: in the Android
Subsystem, under **Apps made for phones**, switch **ARM translation** on.

- KiteOS downloads a translator for your processor: Google's **libndk_translation** on AMD (18 MB), Intel's
  **libhoudini** on Intel (75 MB). KiteOS cannot include either itself: they are Google's and Intel's own software,
  kept by the Android community on GitHub, and neither company checks or supports them there. KiteOS checks every
  file against the copy it audited for this release (see [ARM.md](ARM.md)).
- Android stops while the translator is installed, and starts with it the next time you open an app.
- Translated apps are slower, and use more battery while they are open, than apps made for computers.
- Switching it off removes the translator; apps made only for phones then stop working, but they and their data
  stay.
- If the download does not work (the copies on GitHub have gone), **Use an archive file…** takes the translator's
  archive (.zip) if you have it; every file in it is still checked.
- An app that starts ARM programs of its own (rare) still does not work: see [ARM.md](ARM.md), binfmt_misc.

## Changing or removing it

All three are in the Android Subsystem, under **Android**:

- **Change to With Google Play** (or **Change to Android only**) downloads the other Android. Android's apps and
  their data are erased; your shared folders are not touched.
- **Erase apps and data** starts Android again as new. Your shared folders are not touched.
- **Remove the Android Subsystem** is in App Centre, KiteOS extras. It takes Android, its apps and their data
  away, and Waydroid with it. Your shared folders are not touched.

When a newer KiteOS release pins a newer Android, the Android Subsystem offers **Update Android**. Your apps and
their data are kept.

## From a terminal

```
androidctl                     # set up? running? the apps
androidctl open PACKAGE        # open an app in its own window
androidctl full                # Android's own screen in one window
androidctl install FILE.apk    # install an app file
androidctl stop                # stop Android now
androidctl shares              # every folder that can be shared, and which are
androidctl share pictures off  # stop sharing a folder (download, pictures, documents, music, videos)
androidctl share ~/Projects on # share any other folder of your home folder
androidctl arm on              # ARM translation on (off: androidctl arm off)
androidctl arm file X.zip      # ARM translation from your own copy of the translator's archive
```

## Known limits

- Android apps do not run in the background (see Battery).
- Apps that need a certified device, Google's SafetyNet or Play Integrity may refuse to run.
- Apps made only for phones' ARM processors need **ARM translation** (above), on Intel and AMD processors. Some
  still do not work with it, and those that do are slower.
- Graphics are drawn by the processor in a virtual machine and on computers whose graphics Android cannot use
  directly. Apps work but heavy games are slow there.
- Closing Android's own screen (**Open Android**) has, once in our tests, stopped Android's graphics. Apps then
  open no window. Click **Stop** in the Android Subsystem and open the app again.
- Android's own on-screen keyboard does not open in app windows; KiteOS's does.
- App windows work for the first account on the computer; others get Waydroid's own windows.
- If the app store still says "App not supported" after ARM translation is switched on, sign out of the store and in
  again: it tells Google what this Android can run only when you sign in.
