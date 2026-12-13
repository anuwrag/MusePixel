"""24 kHz PCM adapter for Muse on this Pixel's PulseAudio server."""
import asyncio
from collections import deque
import ctypes as c
import math
import threading
import time
from pathlib import Path

RATE = 24000
FRAME = 1920
LIMIT = 12 * FRAME
START_BYTES = 3 * FRAME
START_WAIT = 0.12
ECHO_TAIL = 0.32
SILENCE = bytes(FRAME)
UNSET = 0xFFFFFFFF
SPEECH_MARK = Path("/run/pixel-muse-voice-activity/speaking")

pulse = c.CDLL("libpulse-simple.so.0")


class Sample(c.Structure):
    _fields_ = [("format", c.c_int), ("rate", c.c_uint32), ("channels", c.c_uint8)]


class Buffer(c.Structure):
    _fields_ = [(field, c.c_uint32) for field in ("maxlength", "tlength", "prebuf", "minreq", "fragsize")]


pulse.pa_simple_new.argtypes = [c.c_char_p, c.c_char_p, c.c_int, c.c_char_p,
                              c.c_char_p, c.POINTER(Sample), c.c_void_p,
                              c.POINTER(Buffer), c.POINTER(c.c_int)]
pulse.pa_simple_new.restype = c.c_void_p
pulse.pa_simple_free.argtypes = [c.c_void_p]
pulse.pa_simple_free.restype = None
for function in (pulse.pa_simple_read, pulse.pa_simple_write):
    function.argtypes = [c.c_void_p, c.c_void_p, c.c_size_t, c.POINTER(c.c_int)]
    function.restype = c.c_int
pulse.pa_simple_flush.argtypes = [c.c_void_p, c.POINTER(c.c_int)]
pulse.pa_simple_flush.restype = c.c_int


def open_stream(direction, device, label, settings):
    error = c.c_int()
    # The stable PulseAudio enum values for S16LE, playback, and record.
    sample = Sample(3, RATE, 1)
    handle = pulse.pa_simple_new(None, b"Muse", direction, device, label,
                                 c.byref(sample), None, c.byref(settings), c.byref(error))
    if not handle:
        raise OSError(f"PulseAudio stream {label.decode()} failed ({error.value})")
    return handle


def level(pcm):
    samples = memoryview(pcm).cast("h")[::8]
    return math.isqrt(sum(sample * sample for sample in samples) // max(1, len(samples)))


def echo_floor(playback_rms):
    # WebRTC removes the bulk of the echo. Avoid forwarding low-level
    # residual playback to Muse's VAD, while passing stronger nearby speech.
    return max(280, min(950, playback_rms // 6))


class CaptureFrames:
    def __init__(self, audio):
        self.audio = audio
        self.started = False

    def __aiter__(self):
        return self

    @property
    def backlog_bytes(self):
        with self.audio.lock:
            return len(self.audio.capture) * FRAME

    async def __anext__(self):
        audio = self.audio
        if not self.started:
            with audio.lock:
                audio.capture.clear()
                audio.capture_drops = 0
            self.started = True
        while not audio.stop.is_set():
            with audio.lock:
                frame = audio.capture.popleft() if audio.capture else None
            if frame is not None:
                return frame
            await asyncio.sleep(0.005)
        raise audio.error or OSError("PulseAudio stopped")


class PulseAudio:
    def __init__(self):
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.capture = deque(maxlen=8)
        self.playback = deque()
        self.bytes_waiting = 0
        self.flush_pending = False
        self.playback_started = False
        self.first_queued_at = None
        self.speaker_rms = 0
        self.speaker_until = 0.0
        self.capture_drops = 0
        self.playback_starvations = 0
        self.echo_muted_frames = 0
        self.error = None
        source = open_stream(2, b"muse_echo_mic", b"Capture",
                             Buffer(4 * FRAME, UNSET, UNSET, UNSET, FRAME))
        try:
            sink = open_stream(1, b"muse_echo_speaker", b"Playback",
                               Buffer(4 * FRAME, 2 * FRAME, 0, FRAME, UNSET))
        except BaseException:
            pulse.pa_simple_free(source)
            raise
        self.threads = [
            threading.Thread(target=self.capture_worker, args=(source,), daemon=True),
            threading.Thread(target=self.playback_worker, args=(sink,), daemon=True),
        ]
        for thread in self.threads:
            thread.start()

    def fail(self, action, error):
        with self.lock:
            self.error = OSError(f"PulseAudio {action} failed ({error})")
        self.stop.set()

    def capture_worker(self, stream):
        error = c.c_int()
        buf = c.create_string_buffer(FRAME)
        try:
            while not self.stop.is_set():
                if pulse.pa_simple_read(stream, buf, FRAME, c.byref(error)) < 0:
                    self.fail("capture", error.value)
                    return
                frame = buf.raw
                now = time.monotonic()
                with self.lock:
                    speaker = self.speaker_rms if now < self.speaker_until else 0
                if speaker and level(frame) < echo_floor(speaker):
                    frame = SILENCE
                    self.echo_muted_frames += 1
                with self.lock:
                    if len(self.capture) == self.capture.maxlen:
                        self.capture_drops += 1
                    self.capture.append(frame)
        finally:
            pulse.pa_simple_free(stream)

    def next_playback_frame(self, now):
        with self.lock:
            flush = self.flush_pending
            self.flush_pending = False
            if not self.playback:
                if self.playback_started and not flush:
                    self.playback_starvations += 1
                self.playback_started = False
                self.first_queued_at = None
                return flush, SILENCE
            if not self.playback_started:
                elapsed = now - self.first_queued_at
                if self.bytes_waiting < START_BYTES and elapsed < START_WAIT:
                    return flush, SILENCE
                self.playback_started = True
            data = self.playback.popleft()
            self.bytes_waiting -= len(data)
            return flush, data

    def playback_worker(self, stream):
        error = c.c_int()
        marked_at = 0.0
        try:
            while not self.stop.is_set():
                now = time.monotonic()
                flush, data = self.next_playback_frame(now)
                if flush and pulse.pa_simple_flush(stream, c.byref(error)) < 0:
                    self.fail("flush", error.value)
                    return
                if data is not SILENCE:
                    rms = level(data)
                    if rms >= 160:
                        with self.lock:
                            previous = self.speaker_rms if now < self.speaker_until else 0
                            self.speaker_rms = max(rms, previous * 4 // 5)
                            self.speaker_until = now + ECHO_TAIL
                        if now - marked_at >= 0.25:
                            try:
                                SPEECH_MARK.touch()
                            except OSError:
                                pass
                            marked_at = now
                if pulse.pa_simple_write(stream, data, len(data), c.byref(error)) < 0:
                    self.fail("playback", error.value)
                    return
        finally:
            pulse.pa_simple_free(stream)

    def frames(self):
        return CaptureFrames(self)

    def write(self, pcm):
        if not pcm or len(pcm) > FRAME or len(pcm) % 2:
            raise ValueError("Expected up to 960 PCM16 playback samples")
        with self.lock:
            if self.stop.is_set():
                raise self.error or OSError("PulseAudio stopped")
            if self.bytes_waiting + len(pcm) > LIMIT:
                raise OSError("Playback queue is full")
            if self.first_queued_at is None:
                self.first_queued_at = time.monotonic()
            self.playback.append(pcm)
            self.bytes_waiting += len(pcm)
        # The SDK uses a monotonic playback schedule when write returns None.
        # Reporting queue bytes makes it restart the clock at every frame, so
        # scheduler delays accumulate against the fixed-rate Pixel sink.

    def flush(self):
        with self.lock:
            discarded = self.bytes_waiting
            self.playback.clear()
            self.bytes_waiting = 0
            self.flush_pending = True
            self.playback_started = False
            self.first_queued_at = None
            return discarded

    def close(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(timeout=0.5)
        print(f"Muse audio counters: playback queue drains={self.playback_starvations}, "
              f"capture drops={self.capture_drops}, quiet echo frames={self.echo_muted_frames}",
              flush=True)
