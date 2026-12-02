# Install Motchi Hub Beta

Accept your GitHub invitation and visit the [private beta releases](https://github.com/101samuelai-ops/Motchi-Hub-Downloads/releases) while signed in.

- **Mac with Apple Silicon**. Download the macOS ZIP, unzip it, and drag Motchi Hub to Applications. Try opening it. If macOS blocks this beta because the developer could not be verified, open System Settings → Privacy & Security and select **Open Anyway** for Motchi Hub if your device allows it.
- **Windows x64**. Download the Windows setup executable and run it. Windows may show a SmartScreen warning for the beta. Follow your device policy.
- **Linux x64**. Download the AppImage, mark it executable, and open it. Keep the AppImage in a directory you can write to, such as `~/Applications`. If your desktop lacks FUSE support, run it with `APPIMAGE_EXTRACT_AND_RUN=1`.

For in-app updates, install [GitHub CLI](https://cli.github.com/) and run `gh auth login` once per computer with the invited account. Open **Settings → Updates** and select **Update** when a newer version is available. Motchi checks the package signature before installing. Existing preview users need to install the first beta from this page manually.
