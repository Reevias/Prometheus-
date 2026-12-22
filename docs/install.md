# Install Prometheus

For Windows 10 or 11 (the main way), plus an Android phone app. 8 GB of memory is enough; no graphics card is needed.
About 3 GB of disk for the program, Python and the small private AI; the voice models are another 250 MB.

## 1. On the laptop: Setup.exe
1. Open the **Releases** page of the repository (github.com/Reevias/Prometheus-/releases) and download
   **Prometheus-Setup.exe** from the newest release.
2. *(Optional, 30 seconds)* **Check the file.** On the same page download **SHA256SUMS.txt**. In PowerShell, in your
   Downloads folder:
   ```
   Get-FileHash .\Prometheus-Setup.exe -Algorithm SHA256
   ```
   The long code it prints must be the same as the code on the `Prometheus-Setup.exe` line of SHA256SUMS.txt. If it is
   different, don't open the file: download it again.
3. Open Prometheus-Setup.exe. **Windows will say "Windows protected your PC"**. That is because the file is not signed
   (a signature costs money; Prometheus is free). Click **More info**, then **Run anyway**. It does not need
   administrator rights.
4. Click through. A PowerShell window then shows the progress: it gets Git and Python 3.14 if you don't have them
   (through Windows' own `winget`), downloads Prometheus to `C:\Users\<you>\Prometheus-`, makes its private Python
   environment, and asks you to **choose a password** (the first time only).
5. When it says "All done", open **Prometheus** from the Start menu or the Desktop. Right-click the icon while it runs and
   choose *Pin to taskbar* if you like.

What exactly was installed and where: `install-manifest.json` on the Release page. Every part and its licence:
`sbom.md` on the same page.

**One-line alternative** (the same thing, without the exe), in PowerShell:
```
irm https://raw.githubusercontent.com/Reevias/Prometheus-/main/scripts/install-windows.ps1 | iex
```

## 2. First start
- The window opens on **Home**: the orbital core, the command bar, and on the right your laptop's real numbers.
- Type a question. Free AI is used first. To use a paid AI (Claude), add its key in **Settings → AI models and keys**;
  Prometheus asks before it spends anything.
- **System → Health** checks every part and says plainly what is wrong and what to do. `prometheus health` does the
  same in a terminal. Something odd? **System → Health → Copy a report** makes a text with no keys or private words that
  you can send to whoever helps.
- Your memory, settings and chats live in `%LOCALAPPDATA%\Prometheus`; your keys are in Windows Credential Manager,
  never in a file.

## 3. Updates and removal
- Prometheus updates itself at night (and `prometheus update` does it now). You can turn this off in Settings.
- Remove it: `scripts\uninstall-windows.ps1` (it closes Prometheus, deletes the program folder and the shortcuts, and
  **keeps your memory and keys** so a later install carries on). To delete your data too, set `$DeleteMyData = $true`
  in the same window first.

## 4. The phone app (Android)
1. On the phone, open the Release page in Chrome and download **Prometheus.apk**. (Check its SHA-256 against
   SHA256SUMS.txt if you like.)
2. Open the file. Android asks to allow "install unknown apps" for Chrome: allow it once.
3. Open **Prometheus**. Type the address of your cloud copy (step 5), or on the laptop open **Get it on your phone** and
   tap **Open in the app**.
- Without your own signing key the APK is signed with a throwaway key, so a **newer APK must be installed fresh**:
  uninstall the old one first. Setting the optional `ANDROID_KEYSTORE` and `ANDROID_KEYSTORE_PASSWORD` secrets on GitHub
  fixes that.
- The app only shows your own cloud copy; nothing is stored in the app. More: `docs/phone-setup.md`.

## 5. The cloud copy (optional, free)
It lets your phone work when the laptop is off and lets Prometheus move a small task off the laptop (it always asks first).
About 20 minutes, once, on **Render** with no card: follow `docs/cloud-setup.md`. The free plan sleeps after 15 minutes
without a visitor and loses its files on restart, so nothing is kept only there. Check the link any time with
`prometheus health --online` or **System → Devices → Check now**.

## If something goes wrong
- Windows blocked the installer: step 3 above ("Run anyway").
- The PowerShell window shows red text: take a photo of it. The installer stops at the first problem and says which.
- Prometheus opens but a part is broken: **System → Health**.
- The list of what Prometheus can't do yet: `docs/KNOWN_LIMITS.md`.
