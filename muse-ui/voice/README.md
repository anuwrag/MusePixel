# Native Muse full-duplex voice on Pixel 3a

Use the paired Muse Gadget SDK and the built-in Pixel speaker and microphone. Voice starts only after a tap on **Voice** in the kiosk, and **End call** stops the call. There is no always-listening mode. The SDK may end a quiet call after 60 seconds and limits calls to 15 minutes. It resolves the exact VM through the stored pairing and requires exactly one leased VM. No token is copied into the GUI, a command argument, or the Mac workspace.

## Components

| File | Installed location or purpose |
|---|---|
| `pixel-muse-audio-route` | `/usr/local/sbin/`, selects the tested Pixel ALSA mixer routes and vendor gain values |
| `audio.pa` | `/opt/muse-ui/voice/`, dedicated PulseAudio server with simultaneous ALSA streams and WebRTC echo cancellation |
| `pulse_audio.py` | `/opt/muse-ui/voice/`, streams 24 kHz PCM through libpulse-simple with bounded capture and playback buffers |
| `pixel-muse-audio.service` | Runs the on-demand audio server as the native `droidian` user |
| `captions.py` | `/opt/muse-ui/voice/`, publishes the current Muse reply text for the local screen |
| `muse_call.py` | `/opt/muse-ui/voice/`, resolves the paired Muse VM and launches the official SDK with `--live --full-duplex` |
| `pixel-muse-voice.service` | On-demand SDK call with access to the existing pairing store |
| `panel-user.conf` | Service drop-in running the GUI as `musepanel`, separate from the remote Muse command account |
| `49-pixel-muse-voice.rules` | Lets the local active kiosk session start and stop only the voice unit |
| `pixel-muse-volume`, `pixel-muse-volume@.service` | Saved software speaker level and two fixed-volume actions |
| `50-pixel-muse-volume.rules`, `volume.conf` | Local-session authorization for the two volume actions, and reapplication of the stored level when audio starts |

Keep the paired gadget service running. Install Debian packages `pulseaudio`, `pulseaudio-utils`, `alsa-utils`, and `libpulse0` if missing. The SDK normally uses PortAudio and sounddevice on Linux, but the Pixel test reached the Muse server and then failed inside the ALSA polling code. The local launcher supplies a PulseAudio adapter to the SDK CLI instead. Recheck its audio interface when upgrading Muse. No recording is stored by these services.

The local UI account `musepanel` gets the `musegadget` group to reach the existing chat socket. The paired gadget executes remote commands as `musegadget`, an account that lacks the policy to start a voice call. Do not add the remote account to the audio or local GUI account's groups. When changing the GUI user, install the updated `79-pixel-muse-power.rules` and reload udev rules so the physical power button remains readable to the GUI.

Use the current [GUI guide](../README.md) for the frontend and kiosk setup. Copy the voice files to the native Pixel, then install as root:

```sh
install -d /opt/muse-ui/voice
install -m 0644 audio.pa muse_call.py pulse_audio.py captions.py /opt/muse-ui/voice/
install -m 0755 pixel-muse-audio-route /usr/local/sbin/
install -m 0644 pixel-muse-audio.service pixel-muse-voice.service /etc/systemd/system/
id musepanel >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/muse-panel --shell /bin/bash musepanel
install -m 0644 49-pixel-muse-voice.rules /etc/polkit-1/rules.d/
install -D -m 0644 panel-user.conf /etc/systemd/system/pixel-muse-ui.service.d/user.conf
systemctl daemon-reload
```

The PulseAudio socket and its credential are recreated under the private `/run/pixel-muse-audio` directory. Keep the voice unit’s write access limited to that audio runtime directory. Using the login user’s PulseAudio credential from a read-only home caused authentication to fail.

Neither audio nor voice should be enabled at boot. They start on demand. The voice unit uses the SDK's normal interruption handling. The audio service stops when the call no longer needs it. To troubleshoot without changing the kiosk, inspect both units and `/var/log/pixel-muse-voice.log` if the local log override is present. Keep voice transcripts and logs private. Retest acoustic echo and interruption whenever the speaker route or volume changes.

References: [Muse Linux realtime voice documentation](https://github.com/facebookincubator/muse-gadget-sdk/tree/main/linux#realtime-voice-wav-first).

The optional `activity.conf` drop-in gives the voice adapter a temporary directory for a reply-playback timestamp. Coco uses it to animate speaking. It contains no retained microphone audio or transcript.

## Physical volume buttons

A short press changes the Muse speaker level by **5 percentage points**. The UI shows the saved percentage. The default is 35%, and the range is 0–75%. At zero, the speaker is muted and the microphone path still works. The level applies to an ongoing call and is saved for the next call. Mixer amplifier gain and microphone gain stay at the configured vendor values. There is no volume boost over 100%.

On this Pixel, `gpio-keys` reports Volume Up and `qpnp_pon` reports Volume Down and Power. The kiosk listens to those two chassis-key devices. It ignores headset button devices. The udev rule in the UI directory gives `musepanel` read access to both chassis devices. The local kiosk's policy authorizes only the two fixed volume operations. Unlike the PulseAudio endpoint, the saved percentage is safe for the GUI to read.

Install the additional files as root from this directory after setting up voice:

```sh
install -m 0755 pixel-muse-volume /usr/local/sbin/
install -m 0644 pixel-muse-volume@.service /etc/systemd/system/
install -m 0644 50-pixel-muse-volume.rules /etc/polkit-1/rules.d/
install -D -m 0644 volume.conf /etc/systemd/system/pixel-muse-audio.service.d/volume.conf
systemctl daemon-reload
```

Then deploy the current GUI, `pixel_power.py` and the updated udev rule from the [kiosk guide](../README.md#physical-power-button). The stored level is a single integer in `/var/lib/pixel-muse-controls/volume`. The helper locks updates and applies the level to the physical Muse speaker sink. If no call is active, the setting is saved without starting audio. While audio is up, inspect it with:

```sh
sudo cat /var/lib/pixel-muse-controls/volume
sudo env PULSE_SERVER=unix:/run/pixel-muse-audio/native \
  PULSE_COOKIE=/run/pixel-muse-audio/cookie pactl get-sink-volume muse_speaker
```

## Verification and troubleshooting

- **Volume:** Both physical buttons changed the on-screen percentage in the hands-on test. A separate audio start loaded the stored level and reported the same level on both speaker channels.
- **Voice:** The Pixel resolved its leased Muse VM, opened separate capture and playback with WebRTC echo cancellation, and established a Muse Noise session through the direct PulseAudio adapter. The last observed call was stopped. Audible replies, echo quality, and interruption still need a hands-on confirmation. The old default PortAudio path did reach the server but failed in the ALSA polling loop.
- If voice fails with an audio-server error, check `pixel-muse-audio.service`, the mixer route, and the private PulseAudio runtime authentication file. If the call reaches Muse but cannot start, check the SDK voice log and the paired VM's voice admission.
- If the volume percentage changes but the speaker level does not, check that the call is using `muse_echo_speaker` and inspect the underlying `muse_speaker` level. While no call is active, the PulseAudio socket normally does not exist.
- If both buttons stop working, inspect `/var/log/pixel-muse-ui.log` for readiness of **both** chassis devices and check that the live kiosk is running as `musepanel`. Do not change permissions on every input device.

## Choppy or repeating speech

The Pixel playback adapter uses the SDK's monotonic playback schedule so late timer wakeups do not add up across a reply. It queues up to three 40 ms frames before starting a new stretch of speech, with a short timeout for smaller replies. The receive queue stays bounded, and interruption still flushes pending playback.

WebRTC echo cancellation runs with automatic microphone gain disabled on this device. During playback and its short tail, the local adapter replaces quiet microphone residuals with silence while passing stronger nearby speech. This keeps full duplex and is intended to reduce Muse hearing its own speaker. The threshold is conservative and may need adjustment for room noise, speaker volume, or a quiet voice.

The deployed build passed a 12.8-second local test of concurrent capture and silent playback with injected scheduling delays, zero playback queue drains and zero capture drops. A call-level test with audible speech is separate. At the end of a call, the voice log reports playback queue drains, dropped capture frames, and suppressed residual frames. Queue drains include natural pauses, so interpret the counters alongside what was heard. The counters do not contain audio.

## Captions for spoken replies

The Pixel displays reply words from the SDK’s transcript events. It does not run an extra transcription model or display the user's microphone transcript. The SDK can send words ahead of audio, so captions are not timed subtitles. If Muse does not supply transcript events for a particular response, no caption appears.

The latest reply text is limited to 4,096 characters and replaces the previous reply for a new response. It is transient, with a small root-owned, group-readable file under `/run/pixel-muse-voice-activity/`. The local `musepanel` account can read it. The remote command account cannot. The service removes the file when the call ends, and the GUI can keep the last caption visible until the next call or text message. Playback interruption clears a caption matched to a flushed response. Captions are not written into the service log.

The deployment needs the current `muse_call.py`, `captions.py`, `muse_ui.py`, and the existing `activity.conf` drop-in. This implementation uses the SDK callback types shipped with the tested installer. Recheck those types after SDK upgrades.
