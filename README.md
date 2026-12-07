# ktrmnl
A TRMNL client for e-reader devices.
<p>
  <img src="assets/screenshots/welcome.png" alt="ktrmnl Welcome and language selection" width="49%">
  <img src="assets/screenshots/mode-selection.png" alt="ktrmnl Mode selection" width="49%">
</p>

<p>
  <img src="assets/screenshots/menu.png" alt="ktrmnl Main menu" width="49%">
  <img src="assets/screenshots/display-settings.png" alt="ktrmnl Display settings" width="49%">
</p>

<p>
  <img src="assets/screenshots/wifi-setup.png" alt="ktrmnl Wi-Fi setup" width="49%">
  <img src="assets/screenshots/keyboard.png" alt="ktrmnl On-screen keyboard" width="49%">
</p>

Turn a Kindle or Kobo into an e-ink dashboard. ktrmnl displays screens from a
TRMNL server, cycles through images stored on the reader, and accepts images
and notifications from scripts or home automations on your network.

Use it for a status screen, desk calendar, a weather display, or a photo slideshow.

## What can it display?

| Mode | What it does |
| --- | --- |
| **TRMNL** | Fetches dashboard images from your TRMNL server and refreshes on the server's schedule. |
| **Local images** | Cycles through a folder of images, with an adjustable interval and optional shuffle. Works offline. |
| **HTTP push** | Displays the latest image sent to the reader over your local network. |
| **Interrupt** | Shows temporary text alerts over a TRMNL dashboard, then returns to the dashboard when the alert expires or is dismissed. |

Local images and HTTP push do not need a TRMNL server or API token.

## Getting started

You need a supported Kindle or Kobo running its stock firmware with the e-reader
SDK and opkg installed. Kindle devices must be jailbroken.

1. Install the package with `opkg install ktrmnl` or through k2.
2. On Kindle, open the **ktrmnl** scriptlet from the library. On Kobo,
   use **ktrmnl** in NickelMenu. If you use k2, you can also open ktrmnl
   from its Device page or cog menu.
3. Choose your language and continue past **Ways to use ktrmnl**. Choose
   **TRMNL.com** to enter your device ID, **BYOS** to enter your own server URL
   and API token, or **Skip for now** to open Content settings.
4. For network content, open **Network → Select Wi-Fi network** and connect.
   You can reuse a saved network or enter a password on the reader.
5. To change modes later, open **Content → Content source**.

Tap the dashboard or press **Menu** to open the menu. Touch and physical navigation
buttons are supported; use the direction buttons and **Select** to navigate
menus and the on-screen keyboard. **Back** returns to the previous page.

## Connect a TRMNL dashboard

In **Content**, choose **TRMNL** as the content source. **Service** defaults to
**TRMNL.com**. Enter the six-character Friendly ID supplied for your device in
**Device ID** and save it.

If the reader asks you to connect, add the device ID to your TRMNL.com account.
Open the device’s settings on TRMNL.com, select **Developer Perks**, and save the
Wi-Fi MAC address shown on the reader. Choose **Retry** on the reader. Once the
registration matches, ktrmnl saves the device key and loads the dashboard.

For a self-hosted dashboard, choose **BYOS** under **Service**. Enter your
**Server URL** (for example, `https://trmnl.example.com`) and **API token**.
Use the base address without an `/api/display` path. Changing the server clears
the previous connection’s credentials.

Choose **Interrupt** instead if you also want to receive text alerts while
showing that dashboard. It uses the same server settings.

When the server assigns **Identify** as the device’s special function, open the
main menu and choose **Identify device** to show the server’s identification
image. Tap anywhere on that image, or press **Next Page** on Kindle 4, to
return to the dashboard. Without input, the playlist resumes on the next
scheduled refresh.

## Show local images

Create an `images` folder at the root of the reader's USB storage and copy your
images into it. Choose **Local images** in Content settings. You can change the
folder, refresh interval, and shuffle setting there.

The default folder is `/mnt/us/images` on Kindle or `/mnt/onboard/images` on
Kobo. Supported formats are PNG, JPEG, GIF, BMP, and WebP.

## Send content from another device

Connect the sender and reader to the same local network. In the examples below,
replace `READER_IP` with the reader's Wi-Fi address, available from your router's
connected-device list.

### Send an image

Select **HTTP push** on the reader, then send an image from your computer or
an automation:

```sh
curl --data-binary @dashboard.png \
  -H 'Content-Type: image/png' \
  http://READER_IP:8080/push/image
```

Each successful push replaces the displayed image. Pushed images are temporary
and are discarded when you exit the app.

### Send an alert

Select **Interrupt** on the reader, then send a message:

```sh
curl -H 'Content-Type: application/json' \
  -d '{"title":"Home","message":"Front door opened","expires_in":30}' \
  http://READER_IP:8080/push/interrupt
```

This shows the alert for 30 seconds. Dismissing it early also returns to the
underlying dashboard.

Only the endpoint for the selected mode is active. These endpoints have no
authentication; use them on a trusted local network.

## Display, battery, and settings

- **Display** controls rotation, dark mode, and the frontlight on readers that
  have one. The frontlight is off by default.
- **Sleep between updates** lets supported readers sleep between TRMNL or
  local-image updates while keeping the last image on screen. The reader wakes
  for the next update. If a TRMNL refresh fails, ktrmnl stays awake and retries
  until the refresh succeeds. The power button also provides manual sleep and wake.
- **HTTP push and Interrupt keep the reader awake** to receive content. They
  cannot receive anything while the reader is asleep.
- **System** lets you change the language, dashboard name, and low-battery
  warning threshold, or reset the app's settings. Choose **Wi-Fi MAC address**
  to see the address used for TRMNL registration.
- **Exit ktrmnl** in the main menu returns to the reader's normal interface.

Settings are saved on the reader in `/mnt/us/ktrmnl/config.json` on Kindle or
`/mnt/onboard/ktrmnl/config.json` on Kobo. Most settings can be changed in the
app; [config.example.json](config.example.json) lists the configuration keys.

## Device crash diagnostics

Set `KTRMNL_DIAGNOSTICS_DIR` to a writable directory on persistent storage
when launching ktrmnl. The UI syncs its records to `device.log` (128 KiB with
one rotated copy), including suspend entry and return. Native crashes write
thread stacks to `device.fault`. Sending `SIGUSR1` to the UI writes a thread
dump while it continues running. The native `reader-session` launcher records
the UI PID and terminating signal in the firmware system log.

## Development

The host simulator runs the same interface with simulated device and Wi-Fi
backends. With Python 3.11 or later and `uv` installed:

```sh
uv sync --python 3.11
uv run ktrmnl-sim --first-run
uv run pre-commit install
```

Use `--controls` to open the simulator's display and content controls, or
`--config /tmp/ktrmnl-preview.json` for a separate set of preview settings.
All simulator profiles under the same local user account share one Wi-Fi MAC
address. It stays the same when you restart the simulator or reset its settings.

Run formatting, lint, and dead-code checks with
`uv run pre-commit run --all-files`. Run the Python tests with
`QT_QPA_PLATFORM=offscreen uv run python -m unittest discover -s tests`.
