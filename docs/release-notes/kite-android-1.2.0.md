<!-- Draft for the KiteOS release that carries kite-android 1.2.0: fold it into that release's
     docs/release-notes/<version>.md, then delete this file. A public release has Waydroid's own
     windows (the KiteOS app windows have no licence to be shared); say so as below. -->
KiteOS Android Subsystem is back

## New
- **The KiteOS Android Subsystem is back.** Android 13 apps run on the computer itself, each with its own name and icon in Start and on the taskbar. Install it from **App Centre › KiteOS extras**; it is not on the ISO.
- **A third choice: With microG.** microG stands in for Google's services and **Aurora Store** brings Google Play's apps, without a Google account and with nothing to register. Android only (with F-Droid) and With Google Play are still there. Adding microG to Android only keeps your apps.
- **App info and store links** open in windows of their own.

## Improved
- **Android recovers by itself.** When Android restarts on its own (closing Android's own screen can do it), it is stopped, so that the next app you open starts it properly, with its network.
- **Adding microG no longer downloads Android again,** and the apps that come with a set-up are brought up to date when KiteOS pins newer ones.
- **The Android Subsystem shows which windows its apps use.**
- **Removing it** also takes away what Waydroid's packages leave behind.

## Updating
- KiteOS 2.x computers get this from **Update KiteOS** (or `kite-update`). The Android Subsystem is added only if you install it from App Centre; a computer that had it before 2.1.25 sets it up again.
- **Apps' windows in this release are Waydroid's own**: phone-shaped, with Android's own title bar, and videos may stay blank in them. KiteOS's app windows (KiteOS's title bar, tablet or phone layout by the window's size) are in a copy built on your own computer only.
- Apps that check for a certified device, such as X and some banks and games, may refuse to sign in, whichever choice you make. Use their website, or the app on your phone through KiteOS Phone.
