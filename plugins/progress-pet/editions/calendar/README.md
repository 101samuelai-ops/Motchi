# Motchi Smart Calendar

This edition is the installed Android app: dashboard, project cards, touchscreen
discussion and paired Wi-Fi access to the Mac project service. Its source remains
in [android](../../android), with its existing package ID, signing configuration,
device pairing and app data. No skill ZIP or Codex helper is included in the APK.

The distinct build entry point delegates to the existing Android build:

```sh
python3 plugins/progress-pet/editions/calendar/build.py --help
```

Use the existing Android prerequisites/signing setup and build options. This
separation does not install an APK, reconnect a calendar or alter device policy.
The authenticated WLAN host remains opt-in through the existing calendar setup.
Its transport, device credentials and state are separate from Codex local mode.

The shared Mac project/voice engine remains one maintained source. Calendar
features and rollout must be tested independently; a Codex skill update is not
an Android update. See the repository's Android setup and verification documents.
