# Home Assistant voice services

Local Wyoming backends for the Atom Echo/Home Assistant Assist pipeline.
All endpoints are ClusterIP-only in `home-assistant`; no ingress or public
Wyoming ports are required. Home Assistant connects to the Echo's ESPHome API
on its LAN address, while the Echo must be able to fetch HA's generated audio
using the configured Home Assistant URL.

| Backend | Home Assistant connection host | Port |
| --- | --- | --- |
| Whisper (speech to text) | `voice-whisper.home-assistant.svc.cluster.local` | 10300 |
| Piper (text to speech) | `voice-piper.home-assistant.svc.cluster.local` | 10200 |
| openWakeWord | `voice-openwakeword.home-assistant.svc.cluster.local` | 10400 |

## Deployment

Uses `bjw-s-labs/app-template` 5.4.0, matching the existing Home Assistant
application. `values.yaml` defines three controllers with separate model mounts;
`storage.yaml` keeps the PVC lifecycle independent of the chart. Service names
are explicitly retained as `voice-whisper`, `voice-piper`, and `voice-openwakeword`.

The existing `cluster-apps-kustomize` ApplicationSet discovers this directory
once it is committed and pushed to `main`. Argo CD already renders Helm-enabled
Kustomize applications in this repository. For a manual deployment/test:

```sh
kustomize build --enable-helm kustomize/voice-instance \
  | kubectl --context admin@magi-system --request-timeout=20s apply -f -
```

Chart downloads under `charts/` are generated and ignored by Git.

### Chart selection

Maintained generic charts exist in TrueCharts for
[Whisper](https://truecharts.org/charts/stable/wyoming-whisper/),
[Piper](https://truecharts.org/charts/stable/wyoming-piper/), and
[openWakeWord](https://truecharts.org/charts/stable/wyoming-openwakeword/).
They package the standard backends rather than solve Intel iGPU acceleration.
The more specific
[whisper-wyoming-openvino chart](https://github.com/mikesmitty/whisper-wyoming-openvino)
is archived. Piper-only charts also exist, but do not cover the complete stack.
Use the repository's existing app-template convention rather than introduce a
second common-chart framework without an Intel-specific benefit.

The current Whisper image is a **CPU baseline**, not an Intel GPU backend.
An i915 resource request alone will not accelerate faster-whisper. An Intel
OpenVINO/whisper.cpp image and model must be evaluated separately before
changing this controller; benchmark actual recognition latency and accuracy.

Whisper uses CPU inference (`small-int8`, English). All workloads select amd64
nodes. Whisper and Piper persist downloaded models on NVMe-oF PVCs and use
`Recreate` to avoid concurrent access to their RWO volumes during updates.
PVCs have the same Argo CD prune/delete protection as the HA config volume.
Initial startup requires Internet access for image and model downloads.

## Home Assistant migration

1. In **Settings > Devices & services > Wyoming Protocol**, reconfigure the
   old openWakeWord, faster-whisper, and Piper connections from
   `192.168.178.100` to the corresponding hosts above, retaining their ports.
   If HA does not offer reconfiguration, add the new Wyoming integrations
   first, then select their entities in the pipeline before removing old ones.
   Existing entity IDs are preserved only when reconfiguring existing entries;
   newly added entries may get suffixed IDs.
2. In **Settings > Voice assistants**, edit the English assistant. Select the
   working Whisper and Piper providers, `en_US-lessac-medium` as the Piper
   voice, and a wake word advertised by the new openWakeWord service.
   The old custom `glados` voice is NOT included in this deployment. Its ONNX
   model/config would need to be recovered and installed separately.
3. Test Assist from the browser using microphone input before testing the Echo.
   This isolates backend/pipeline issues from device/network issues.
4. Power on the Atom Echo and find its current DHCP address. HA previously
   stored `192.168.178.117:6053`, which is on the retired network. Update the
   ESPHome integration host if necessary. If it cannot join the current Wi-Fi,
   reprovision it over USB using the supported Atom Echo voice-assistant
   firmware. HA last recorded ESPHome 2024.2.2, so firmware should be updated.
5. Select the working assistant on the Echo. Test push-to-talk before wake-word
   operation, then test wake-word activation and spoken responses. Check that
   the device can reach HA's audio URL if transcription works but playback
   does not.

Do not edit HA `.storage` while HA is running. Use the supported UI/API instead.
Neither these manifests nor a successful TCP check prove microphone capture;
that requires an actual recording/voice-pipeline test with the powered device.

## Verified working setup and playback troubleshooting

The Echo is now reserved at `192.168.208.125` and uses the encrypted firmware
configuration in `../../esphome/atom-echo.yaml`. Its assistant is Home Assistant,
with **Okay Nabu detected on device**; that wake-word mode does not require the
openWakeWord server. Whisper and Piper remain the speech-to-text and
text-to-speech backends. Speaker volume was set to 100% on the device.

An end-to-end "What time is it?" test verified microphone capture, transcription,
HA's response, HTTPS audio download/playback, and return to wake-word detection.

HA originally advertised `http://10.244.6.230:8123`, a pod-only address that the
Echo could not reach. Playback repeatedly failed with `ESP_ERR_HTTP_CONNECT`
and the Echo remained blue instead of returning to wake-word detection. Both
HA's internal and external URLs were changed through **Settings > System >
Network > Home Assistant URL** to `https://hass.magi.furst.blue`. For the local
network URL, disable Automatic rather than accepting the detected pod address.
These settings live in HA's persistent configuration, not these manifests.

HA supplies the audio URL; Piper does not push audio directly to the Echo.
The Echo must resolve/reach the supplied hostname through the gateway. Internal
URL changes are global and can also affect callback URLs used by other
integrations. After correcting an unreachable URL, power-cycle the Echo if a
previous announcement is still stuck retrying.
