# Matter Controller on prplOS

Development and integration of a standalone **Matter Controller** running on **prplOS** (Raspberry Pi 3 Model B) with an **ESP32** Matter-over-Wi-Fi accessory, developed at the Politecnico di Milano — Embedded Systems & IoT Lab.

## Overview

The gateway runs **prplOS 4.2.1** (`aarch64`) on a Raspberry Pi 3B and bridges Ethernet (`eth0`) and its native Wi-Fi access point (`wlan0`, managed by `pwhm`/`wld`) into `br-lan`. The official CSA `chip-tool` controller runs inside a privileged LXC container sharing the host network stack (for mDNS on UDP 5353 and Matter on UDP 5540), paired with a lightweight Python 3 Web UI (`server.py`).

An **ESP32-WROOM-32 DevKit C** running the **ESP-Matter** `light` example connects to the Pi's Wi-Fi AP, is commissioned **On-Network** (IPv6/mDNS, without BLE), and drives a physical LED via PWM on GPIO 5.

## Repository Contents

- [`server.py`](server.py) — Zero-dependency Python 3 HTTP server (default port `8080`) providing a minimal Web UI and JSON API wrapping `chip-tool`.
- [`firmware/esp32-matter-light-merged.bin`](firmware/esp32-matter-light-merged.bin) — Ready-to-flash merged ESP32 Matter light firmware (`1.46 MB`, flash at offset `0x0`).
- [`firmware/esp32-matter-light-merged.zip`](firmware/esp32-matter-light-merged.zip) — Compressed archive of `esp32-matter-light-merged.bin` (`863 KB`).
- [`Matter_prplOS_Final_Report.pdf`](Matter_prplOS_Final_Report.pdf) — Complete project report covering architecture, troubleshooting, interoperability tests (Multi-Admin with a commercial Matter bulb), and a step-by-step reproducible setup guide.

## Prebuilt ESP32 Firmware (`firmware/`)

Prebuilt single-image firmware for an **ESP32-WROOM-32 DevKit C** (4 MB flash), built from **ESP-IDF v5.1.2** and the **ESP-Matter `light`** example and merged via `esptool merge-bin` (`dio`, `40m`, `4MB`) from:

- `0x1000` — `bootloader.bin`
- `0xc000` — `partition-table.bin`
- `0x1d000` — `ota_data_initial.bin`
- `0x20000` — `light.bin`

### Preconfigured Settings

- **Wi-Fi (auto-connect, On-Network only):** SSID `prplOS-Matter`, Passphrase `Matter2026!`
- **Radio & memory tuning:** Bluetooth/CHIPoBLE disabled (avoids CASE heap exhaustion on classic ESP32), channels 1–13 (`IT`), Wi-Fi power save off (`WIFI_PS_NONE`), max TX power (`78`)
- **Matter commissioning:** Passcode `20202021`, Discriminator `3840` (`0xF00`), Vendor ID `65521` (`0xFFF1`), Product ID `32768` (`0x8000`)
- **Hardware wiring:** Connect an LED (with current-limiting resistor) between `GND` and `GPIO 5` (`D5`)

### Flashing and Running

1. Install Python + `esptool` (`pip install esptool`) and, on Windows, the Silicon Labs CP210x USB-to-UART driver.
2. Use `firmware/esp32-matter-light-merged.bin` directly (or extract it from `firmware/esp32-matter-light-merged.zip`).
3. Erase flash and write the merged image at offset `0x0` (replace `<PORT>` with your serial port, e.g. `COM8` on Windows or `/dev/ttyUSB0` on Linux):

```sh
python -m esptool --chip esp32 -p <PORT> erase-flash
python -m esptool --chip esp32 -p <PORT> -b 460800 --before default-reset --after hard-reset write-flash --flash-mode dio --flash-freq 40m --flash-size 4MB 0x0 firmware/esp32-matter-light-merged.bin
```

4. After flashing, the ESP32 connects automatically to `prplOS-Matter` and advertises `_matterc._udp.local` for 15 minutes (press `EN`/`RST` to reopen the commissioning window). Commission and control it via the Web UI (`http://192.168.1.240:8080`) or `chip-tool pairing onnetwork-long 1 20202021 3840` (Node ID `1`, Endpoint `1`).

Notes:
- If `esptool` reports `Wrong boot mode detected (0x13)`, hold the `BOOT` button while `Connecting...` is shown and release once flashing starts.
- If the first boot after `erase-flash` loops on `Brownout detector was triggered` during RF calibration, power the board from a 5 V wall adapter or a short high-current USB cable.

## Web UI (`server.py`)

`server.py` exposes a single-page dashboard and three `POST` JSON endpoints that invoke `chip-tool` (serialized via a thread lock, without a shell):

| Endpoint | Body Fields | Action |
| :--- | :--- | :--- |
| `POST /api/pair` | `node_id`, `passcode`, `discriminator` | `chip-tool pairing onnetwork-long ...` |
| `POST /api/onoff` | `node_id`, `endpoint`, `action` (`on` \| `off` \| `toggle`) | `chip-tool onoff <action> ...` |
| `POST /api/level` | `node_id`, `endpoint`, `level` (`1`–`254`) | `chip-tool levelcontrol move-to-level ...` |

### Running the Web UI

Inside the Matter rootfs (`chroot` or LXC container with `chip-tool` available):

```sh
python3 /www/server.py
```

Environment variables:
- `PORT` — HTTP listening port (default: `8080`).
- `CHIP_TOOL` — Custom path to the `chip-tool` binary (defaults to `/usr/local/bin/chip-tool`, `/usr/bin/chip-tool`, or `PATH`).

## Operating Modes

1. **Integrated Gateway (Demo 1):** Pi connected via Ethernet to an upstream router (external DHCP), providing Internet access and a bridged `prplOS-Matter` Wi-Fi AP.
2. **Isolated Standalone Router (Demo 2):** Ethernet unplugged; prplOS runs its own DHCPv4 server (`Device.DHCPv4.Server.Pool.1`) for completely self-contained demos.

For full hardware wiring, TR-181 configuration, LXC setup, and ESP-IDF v5.1.2 / ESP-Matter build instructions, see [`Matter_prplOS_Final_Report.pdf`](Matter_prplOS_Final_Report.pdf).
