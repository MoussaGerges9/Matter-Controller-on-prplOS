# Matter Controller on prplOS

A standalone Matter controller built on prplOS (Raspberry Pi 3 Model B) paired with an ESP32 Matter-over-Wi-Fi light accessory, developed at the Politecnico di Milano Embedded Systems & IoT Lab.

## Overview

The gateway runs prplOS 4.2.1 (`aarch64`) on a Raspberry Pi 3B and bridges Ethernet (`eth0`) and its native Wi-Fi access point (`wlan0`, managed by `pwhm`/`wld`) into `br-lan`. The CSA `chip-tool` controller runs inside a privileged LXC container sharing the host network stack so it can receive mDNS (UDP 5353) and Matter (UDP 5540) traffic directly, alongside a Python 3 Web UI (`server.py`) on port 8080.

An ESP32-WROOM-32 DevKit C running the ESP-Matter `light` example joins the Pi's Wi-Fi network, commissions On-Network over IPv6 and mDNS without BLE, and drives a physical LED via PWM on GPIO 5.

## Repository contents

- [`server.py`](server.py): zero-dependency Python 3 HTTP server (default port `8080`) exposing a Web UI and JSON API over `chip-tool`.
- [`firmware/esp32-matter-light-merged.bin`](firmware/esp32-matter-light-merged.bin): prebuilt single-image ESP32 Matter light firmware (`1.39 MiB`, flash at `0x0`).
- [`firmware/esp32-matter-light-merged.zip`](firmware/esp32-matter-light-merged.zip): zip archive of `esp32-matter-light-merged.bin` (`0.84 MiB`).
- [`Matter_prplOS_Final_Report.pdf`](Matter_prplOS_Final_Report.pdf): full project report covering architecture, troubleshooting, Multi-Admin interoperability with a commercial bulb, and the complete build procedure from scratch.
- `prplos-matter-rpi3b.img.xz` (`127.34 MB`): preconfigured Raspberry Pi 3B microSD image, hosted on [GitHub Releases](https://github.com/MoussaGerges9/Matter-Controller-on-prplOS/releases).

## Quick start with prebuilt images

Flash both boards once, then run the startup script on the Pi after each boot to launch the LXC container and Web UI.

### 1. Flash the Raspberry Pi image

Download `prplos-matter-rpi3b.img.xz` from [GitHub Releases](https://github.com/MoussaGerges9/Matter-Controller-on-prplOS/releases):

- Compressed size: `127.34 MB`
- Uncompressed size: `5.07 GiB` (requires an 8 GB or larger microSD card)
- SHA-256: `DFBC8E30D21C3C4C6F22EF0E32614D9B409584779E9512B6C252C15CFDB4EC6D`

Write `prplos-matter-rpi3b.img.xz` to the microSD card using Raspberry Pi Imager ("Use custom", with no OS customizations). Raspberry Pi Imager extracts `.img.xz` automatically.

The image already includes:

- Static IP `192.168.1.240/24` on `br-lan` with default gateway `192.168.1.254` and internal DHCP disabled (`Device.DHCPv4.Server.Pool.1.Enable=0`) to avoid conflicts on an existing LAN.
- Persistent native Wi-Fi access point with SSID `prplOS-Matter` and passphrase `Matter2026!` (`US` regulatory domain, EasyMesh agents disabled).
- `/lcm/matter_rootfs` with `chip-tool` and `/www/server.py`, plus `/etc/lxc/matter/config`.

SSH listens on `root@192.168.1.240` using the root password stored in `Device.Users.User.1.Password`.

### 2. Flash the ESP32 and wire the LED

The `firmware/` directory provides a prebuilt single-image binary for an ESP32-WROOM-32 DevKit C (4 MB flash), compiled from ESP-IDF v5.1.2 and the ESP-Matter `light` example and merged with `esptool merge-bin` (`dio`, `40m`, `4MB`) from four partitions: `0x1000` (`bootloader.bin`), `0xc000` (`partition-table.bin`), `0x1d000` (`ota_data_initial.bin`), and `0x20000` (`light.bin`).

1. Install Python and `esptool` (`pip install esptool`). On Windows, also install the Silicon Labs CP210x USB-to-UART VCP driver so the board exposes a COM port.
2. Locate the binary to flash: use [`firmware/esp32-matter-light-merged.bin`](firmware/esp32-matter-light-merged.bin) directly, or extract `esp32-matter-light-merged.bin` from [`firmware/esp32-matter-light-merged.zip`](firmware/esp32-matter-light-merged.zip).
3. Connect the ESP32 to the PC via USB and identify its serial port (for example `COM8` in Windows Device Manager or `/dev/ttyUSB0` on Linux).
4. Erase the flash and write the merged image at offset `0x0`, replacing `<PORT>` with the board's serial port:

   ```sh
   python -m esptool --chip esp32 -p <PORT> erase-flash
   python -m esptool --chip esp32 -p <PORT> -b 460800 --before default-reset --after hard-reset write-flash --flash-mode dio --flash-freq 40m --flash-size 4MB 0x0 firmware/esp32-matter-light-merged.bin
   ```

   If `esptool` reports `Wrong boot mode detected (0x13)`, hold the `BOOT` button while `Connecting...` appears and release it once the transfer starts. If the first boot after `erase-flash` loops on `Brownout detector was triggered` during RF calibration, power the ESP32 from a 5 V wall adapter or a short high-current USB cable.

5. Wire an external LED with a current-limiting resistor between `GND` and `GPIO 5` (`D5`) on the ESP32 (for a 4-pin RGB module with an integrated resistor, connect `-` to `GND` and `R` to `GPIO 5`).

Preconfigured firmware parameters:

- Wi-Fi auto-connect (On-Network only): SSID `prplOS-Matter`, passphrase `Matter2026!`.
- Radio and memory settings: Bluetooth and CHIPoBLE disabled (prevents CASE heap exhaustion on classic ESP32), channels 1 to 13 (`IT`), `WIFI_PS_NONE`, max TX power `78`.
- Matter commissioning: passcode `20202021`, discriminator `3840` (`0xF00`), Vendor ID `65521` (`0xFFF1`), Product ID `32768` (`0x8000`).

SHA-256 checksums:

- `firmware/esp32-matter-light-merged.bin`: `AF4C35E845AA518FD383E6350639AB75138434C2A3E4093DF3E36C4268F2F46B`
- `firmware/esp32-matter-light-merged.zip`: `3C920C287D7357E1134E1266658B6A3A2752991432C155C3F0D9208575551238`

### 3. Boot and start the controller

Connect the Raspberry Pi by Ethernet to a `192.168.1.0/24` router with gateway `192.168.1.254` (Demo 1) and boot it. Wait about one minute for `prplOS-Matter` to come up, power on the ESP32, log in via `ssh root@192.168.1.240`, and run this startup script to launch the LXC container, bind mounts, firewall rules, and Web UI (you can re-run it safely after any reboot):

```sh
ROOTFS="/lcm/matter_rootfs"
iw dev wlan0 info; brctl show
ip6tables -P INPUT ACCEPT; ip6tables -P FORWARD ACCEPT; ip6tables -F
lxc-start -n matter -f /etc/lxc/matter/config -d 2>/dev/null || true

grep -q "$ROOTFS/dev" /proc/mounts || mount --bind /dev "$ROOTFS/dev"
grep -q "$ROOTFS/proc" /proc/mounts || mount --bind /proc "$ROOTFS/proc"
grep -q "$ROOTFS/sys" /proc/mounts || mount --bind /sys "$ROOTFS/sys"

iptables -C INPUT -p tcp --dport 8080 -j ACCEPT 2>/dev/null || \
  iptables -I INPUT 1 -p tcp --dport 8080 -j ACCEPT 2>/dev/null || true
nft list chain inet fw4 input 2>/dev/null | grep -q "dport 8080 accept" || \
  nft add rule inet fw4 input tcp dport 8080 accept 2>/dev/null || true
netstat -tulpn 2>/dev/null | grep -q ":8080 " || \
  chroot "$ROOTFS" /usr/bin/python3 /www/server.py >/tmp/web.log 2>&1 &

iw dev wlan0 station dump
```

If your router uses a subnet other than `192.168.1.0/24`, either update `Device.IP.Interface.3.IPv4Address.1.IPAddress` and the default route over the Pi's local HDMI console, or skip Ethernet and run Demo 2 instead.

### 4. Pair and control the light

Press `EN`/`RST` on the ESP32 to open the 15-minute Matter commissioning window (`_matterc._udp.local`), then commission and control Node ID `1`, Endpoint `1`.

From a browser, open `http://192.168.1.240:8080`, click "Start IP Pairing" using the default Node ID `1`, Passcode `20202021`, and Discriminator `3840`, then use On, Off, Toggle, and the Level slider (1 to 254).

From the Pi shell using `chip-tool` inside the LXC container:

```sh
lxc-attach -n matter -- rm -rf /tmp/chip_* 2>/dev/null || true
lxc-attach -n matter -- /usr/local/bin/chip-tool pairing onnetwork-long 1 20202021 3840
lxc-attach -n matter -- /usr/local/bin/chip-tool onoff toggle 1 1
lxc-attach -n matter -- /usr/local/bin/chip-tool levelcontrol move-to-level 128 0 0 0 1 1
lxc-attach -n matter -- /usr/local/bin/chip-tool onoff read on-off 1 1
```

### 5. Operating modes (Demo 1 and Demo 2)

In Demo 1 (integrated gateway), the Pi stays connected by Ethernet to an existing router, which handles DHCP and Internet access while the Pi adds the `prplOS-Matter` Wi-Fi access point.

In Demo 2 (isolated standalone router), unplug the Ethernet cable and turn on the Pi's internal DHCPv4 server so it assigns IP addresses to both the ESP32 and your PC:

```sh
ba-cli 'Device.DHCPv4.Server.Pool.1.Enable=1'
```

Connect your PC to the `prplOS-Matter` Wi-Fi network (`Matter2026!`) to reach SSH and `http://192.168.1.240:8080`. Before reconnecting the Ethernet cable to another router, disable the internal DHCP server again:

```sh
ba-cli 'Device.DHCPv4.Server.Pool.1.Enable=0'
```

## Web UI

`server.py` serves a single-page dashboard and three `POST` JSON endpoints that invoke `chip-tool` sequentially under a thread lock without spawning a shell:

| Endpoint | Body fields | Action |
| :--- | :--- | :--- |
| `POST /api/pair` | `node_id`, `passcode`, `discriminator` | `chip-tool pairing onnetwork-long ...` |
| `POST /api/onoff` | `node_id`, `endpoint`, `action` (`on` \| `off` \| `toggle`) | `chip-tool onoff <action> ...` |
| `POST /api/level` | `node_id`, `endpoint`, `level` (`1` to `254`) | `chip-tool levelcontrol move-to-level ...` |

To start it manually inside the Matter rootfs (`chroot` or LXC container where `chip-tool` is installed):

```sh
python3 /www/server.py
```

Environment variables:

- `PORT`: HTTP listening port (default `8080`).
- `CHIP_TOOL`: custom path to the `chip-tool` binary (defaults to `/usr/local/bin/chip-tool`, `/usr/bin/chip-tool`, or `PATH`).

## Building from scratch

For TR-181 base network setup, `prplLCM` and LXC rootfs creation, `pwhm`/`wld` ODL configuration, ESP-IDF v5.1.2 / ESP-Matter patching, and Multi-Admin testing with a commercial Matter bulb, see [`Matter_prplOS_Final_Report.pdf`](Matter_prplOS_Final_Report.pdf).
