"""Expose only the current Muse reply caption to the local panel."""
import grp
import os
from pathlib import Path
import tempfile
import time

from musegadget.voice_call import (
    PlaybackFlushed,
    ResponseStarted,
    TranscriptDelta,
    TranscriptDone,
)

DIRECTORY = Path("/run/pixel-muse-voice-activity")
CAPTION = DIRECTORY / "caption"
MAX_CHARS = 4096


class Captions:
    def __init__(self):
        self.response = None
        self.text = ""
        self.last_update = 0.0
        try:
            self.reader_group = grp.getgrnam("musepanel").gr_gid
        except KeyError:
            self.reader_group = None

    def __call__(self, event):
        if isinstance(event, ResponseStarted):
            self.response = event.response_id
            self.text = ""
            self.publish()
        elif isinstance(event, TranscriptDelta) and event.response_id == self.response:
            self.text = (self.text + event.text)[-MAX_CHARS:]
            if time.monotonic() - self.last_update >= 0.12:
                self.publish()
        elif isinstance(event, TranscriptDone) and event.response_id == self.response:
            self.text = event.text[-MAX_CHARS:]
            self.publish()
        elif isinstance(event, PlaybackFlushed) and self.response in event.response_ids:
            self.text = ""
            self.publish()

    def publish(self):
        if self.reader_group is None:
            return
        filename = None
        try:
            with tempfile.NamedTemporaryFile(dir=DIRECTORY, prefix=".caption-",
                                             delete=False) as out:
                filename = out.name
                out.write(self.text.encode("utf-8", errors="replace"))
                os.fchown(out.fileno(), -1, self.reader_group)
                os.fchmod(out.fileno(), 0o640)
            os.replace(filename, CAPTION)
            filename = None
            self.last_update = time.monotonic()
        except OSError:
            # A caption failure must never end the voice call.
            pass
        finally:
            if filename:
                try:
                    os.unlink(filename)
                except OSError:
                    pass
