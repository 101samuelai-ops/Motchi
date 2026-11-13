# Smart Digital Calendar compatibility entry

The calendar product now lives at
[`smart-digital-calendar/`](../../../../smart-digital-calendar/README.md), including
its Android source and canonical build command. This older `build.py` forwards all
arguments to that entry point; `edition.json` identifies the new source location.

From repository root, prefer:

```sh
python3 smart-digital-calendar/build.py --help
```

The signing configuration, package ID, pairing and installed app data are unchanged.
The shared Mac engine remains in the plugin; no calendar server is enabled by this
source reorganization.
