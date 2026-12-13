"""Start the SDK call for the single leased VM in the paired device account."""
import subprocess
import sys
import time
from musegadget import cli, config, muse_api, voice_audio, voice_call
from captions import Captions
from pulse_audio import PulseAudio

for _ in range(30):
    if subprocess.run(["/usr/bin/pactl", "info"], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).returncode == 0:
        break
    time.sleep(0.2)
else:
    raise SystemExit("Pixel audio server did not become ready")

pairing = config.load_json(config.PAIRING_FILE)
if not pairing or not pairing.get("access_token"):
    raise SystemExit("Pair Muse before starting a voice call")

vms, status = muse_api.fetch_vms_with_status(
    pairing["access_token"], muse_api.api_root(pairing.get("api_url_v2", ""))
)
if status != 200:
    raise SystemExit(f"Muse VM lookup failed (HTTP {status})")
ids = {muse_api.vm_session_id(vm) for vm in vms} - {None, ""}
if len(ids) != 1:
    raise SystemExit("Voice needs exactly one leased Muse VM on this device")
vm_id = ids.pop()
print("Starting Muse full-duplex call through PulseAudio", flush=True)
voice_audio.LiveAudio = PulseAudio


class CaptionedVoiceCall(voice_call.VoiceCall):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("on_event", Captions())
        super().__init__(*args, **kwargs)


voice_call.VoiceCall = CaptionedVoiceCall
raise SystemExit(cli.main(["voice-call", "--vm-id", vm_id, "--live", "--full-duplex",
                           "--no-wake-word", "--idle-timeout", "60",
                           "--overall-timeout", "900"]))
