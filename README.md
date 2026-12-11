# Matter Controller on prplOS

Development and integration of a standalone **Matter Controller** running on **prplOS** (Raspberry Pi 3 Model B) with an **ESP32** Matter-over-Wi-Fi accessory, developed at the Politecnico di Milano — Embedded Systems & IoT Lab.

## Overview

The gateway runs **prplOS 4.2.1** (`aarch64`) on a Raspberry Pi 3B and bridges Ethernet (`eth0`) and its native Wi-Fi access point (`wlan0`, managed by `pwhm`/`wld`) into `br-lan`. The official CSA `chip-tool` controller runs inside a privileged LXC container sharing the host network stack (for mDNS on UDP 5353 and Matter on UDP 5540), paired with a lightweight Python 3 Web UI (`server.py`).

An **ESP32-WROOM-32 DevKit C** running the **ESP-Matter** `light` example connects to the Pi's Wi-Fi AP, is commissioned **On-Network** (IPv6/mDNS, without BLE), and drives a physical LED via PWM on GPIO 5.

## Repository Contents

- [`server.py`](server.py) — Zero-dependency Python 3 HTTP server (default port `8080`) providing a minimal Web UI and JSON API wrapping `chip-tool`.
- [`Matter_prplOS_Final_Report.pdf`](Matter_prplOS_Final_Report.pdf) — Complete project report covering architecture, troubleshooting, interoperability tests (Multi-Admin with a commercial Matter bulb), and a step-by-step reproducible setup guide.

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
