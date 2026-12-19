# Atom Echo firmware

Device: `m5stack-atom-echo-241f80`, MAC `E8:6B:EA:24:1F:80`.
The router reserves `192.168.208.125` for this MAC.

`atom-echo.yaml` imports the official Atom Echo voice-assistant package pinned
to the commit for upstream release **26.6.1**. Build with **ESPHome 2026.5.3**,
the builder version used by that upstream release. Its microphone, speaker,
wake-word, and voice-assistant configuration come from the upstream package.
Local overrides retain the device identity, enable API encryption, protect OTA
updates and the fallback access point with passwords, and retain USB provisioning.

The API key matches the existing Home Assistant ESPHome integration. In HA,
reconfigure that existing integration to host `192.168.208.125`, port `6053`;
no replacement key or new device entry is needed. A real encrypted connection
from the HA pod has been verified with this firmware.

## Secrets and generated files

Create a local `secrets.yaml` (mode `0600`) containing:

- `wifi_ssid`
- `wifi_password`
- `atom_echo_api_key`: existing ESPHome API encryption key (32 bytes, base64)
- `atom_echo_ota_password`
- `atom_echo_fallback_password`

The initial local secrets file was populated from HA's existing API key and
NetworkManager's saved Wi-Fi settings; new OTA and fallback passwords were
generated. Secret values were not printed. Keep an encrypted backup of this
file separately: it is ignored by Git and not automatically backed up here.

`secrets.yaml`, `.esphome/`, and firmware binaries are deliberately ignored.
Generated C++ sources and binaries contain credentials: never publish them or
commit them to Git. Keep build directories and logs private as well.

## Validate and compile

Run from the repository root:

```sh
mkdir -p "$HOME/.cache/esphome"
chmod 700 "$HOME/.cache/esphome"
docker run --rm --user "$(id -u):$(id -g)" \
  -e HOME=/cache \
  -v "$PWD/esphome:/config" \
  -v "$HOME/.cache/esphome:/cache" \
  ghcr.io/esphome/esphome:2026.5.3 config atom-echo.yaml
```

Use `compile` instead of `config` to build. The first build downloads the ESP32
toolchain. Compilation is limited to two processes. Build output is placed in
`esphome/.esphome/build/m5stack-atom-echo-241f80/`. Protect this directory with
mode `0700`. Do not use commands/options that print secret values.

For USB installation with esptool 5.x (confirm the serial device first):

```sh
esptool --chip esp32 --port /dev/ttyUSB0 --baud 115200 \
  write-flash --flash-size detect 0x0 \
  esphome/.esphome/build/m5stack-atom-echo-241f80/.pioenvs/m5stack-atom-echo-241f80/firmware.factory.bin
```

115200 baud worked reliably on this device/cable; 460800 did not.
No initial backup of the obsolete firmware was retained, as requested.

Do not replace this with the generic browser-install build without planning
for API settings: that build did not enable API encryption, while the existing
HA integration requires it. Rebuild this configuration to preserve encryption.
