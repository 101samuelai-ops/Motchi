# 2 · Motchi Smart Calendar / App

**Product target: one device interface for one chosen agent.**

Existing implementation is an Android calendar client with a Mac host. A strict
single-agent boundary and installation on every device are not yet qualified.
Phone work is paused; this folder is not included in the Companion or Hub offers.
[All three products](../README.md) · [Current boundaries](../docs/PRODUCT_LEVELS.md)


The Android calendar/touchscreen client lives here. It provides project cards,
touchscreen discussion and opt-in paired HTTPS access to the Mac project service.
The Motchi plugin and Motchi HUD live separately in
[`plugins/progress-pet/`](../plugins/progress-pet/README.md).

```text
smart-digital-calendar/
├── README.md
├── edition.json
├── build.py                 Calendar build entry point
└── android/
    ├── app/                 Kotlin application and WebView assets
    ├── gradle/              Pinned Gradle wrapper
    ├── build.py             Existing APK/signing workflow
    ├── preview.py           Sample preview or explicit local live preview
    └── preview_live.py      Preview transport to the shared Mac service
```

From the repository root:

```sh
python3 smart-digital-calendar/build.py --help
python3 smart-digital-calendar/build.py --output /tmp/Motchi.apk
python3 smart-digital-calendar/android/preview.py --apk /path/to/Motchi.apk
```

Read [Android setup](../docs/ANDROID.md) for SDK, Java and private signing
configuration. The package ID, signing configuration location, device pairing
and existing app data are unchanged. No skill ZIP or HUD application is included
in the APK. The old plugin calendar/build commands delegate here for compatibility.

The shared Mac project/voice engine remains in the plugin's
`skills/completion-pet/scripts/`; `edition.json` identifies its host entry point.
Calendar networking remains opt-in. Building source does not install an APK,
enable pairing or change a device's settings. Calendar rollout and voice behavior
need their own validation; see [verification](../docs/ANDROID_VERIFICATION.md)
and [voice limits](../docs/ANDROID_VOICE.md).
