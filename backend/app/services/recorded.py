"""Time recorded playback against the source, with bounded detector lookahead."""
from __future__ import annotations

import hashlib
import math
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event
from typing import Callable, Iterator

import cv2
import numpy as np

from app.config import DEMO_PATH
from app.services.detector import YOLO11BusDetector
from app.services.geometry import VirtualLineConfig
from app.services.tracker import BusTracker, TrackedObject


# Only this edit of the local recording switches cameras. Both cameras look
# along the direction of travel, with the campus on opposite sides of the line.
MAIN_GATE_SHA256 = "971683e9a85b43e4f223034a2ed679502007e78031b35369559f03137f6a5058"
MAIN_GATE_IN = VirtualLineConfig(.31, .645, .65, .645, .48, .17, .02)
MAIN_GATE_OUT = VirtualLineConfig(.31, .625, .65, .625, .48, .87, .02)
MAIN_GATE_CUT_SEC = 15.0


def is_main_gate_demo(path: str | Path) -> bool:
    if Path(path) != DEMO_PATH or not DEMO_PATH.is_file():
        return False
    with DEMO_PATH.open("rb") as video:
        return hashlib.file_digest(video, "sha256").hexdigest() == MAIN_GATE_SHA256


def open_recording(path: str) -> cv2.VideoCapture:
    # Two independent readers should leave CPU capacity for inference and the UI.
    if hasattr(cv2, "CAP_PROP_N_THREADS"):
        cap = cv2.VideoCapture(path, cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 2])
        if cap.isOpened():
            return cap
        cap.release()
    return cv2.VideoCapture(path)


def resize_max_width(frame: np.ndarray, max_width: int) -> np.ndarray:
    """Resize BGR frame preserving aspect ratio when width exceeds max_width."""
    if max_width <= 0 or frame.shape[1] <= max_width:
        return frame
    scale = max_width / float(frame.shape[1])
    new_h = max(1, int(round(frame.shape[0] * scale)))
    return cv2.resize(frame, (max_width, new_h), interpolation=cv2.INTER_AREA)


def media_times(cap: cv2.VideoCapture, fps: float) -> Iterator[float]:
    """Grab every frame and preserve variable frame timing on both decoders."""
    last = -1.0
    origin = 0.0
    while cap.grab():
        pts = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
        if last < 0:
            origin = pts if math.isfinite(pts) else 0.0
        pts -= origin
        if not math.isfinite(pts) or pts <= last:
            pts = 0.0 if last < 0 else last + 1 / fps
        yield pts
        last = pts


def read_frame(cap: cv2.VideoCapture, width: int) -> np.ndarray:
    ok, frame = cap.retrieve()
    if not ok or frame is None:
        raise ValueError("Cannot decode recording frame.")
    return resize_max_width(frame, width)


@dataclass
class Sample:
    index: int
    pts: float
    frame: np.ndarray
    tracks: list[TrackedObject]
    line_override: VirtualLineConfig | None = None


def preview_tracks(before: Sample | None, after: Sample | None, pts: float) -> list[TrackedObject]:
    """Never pass these interpolated coordinates to crossing detection."""
    if before is None or pts - before.pts > .25:
        return []
    if after is None or not before.pts < pts < after.pts:
        return before.tracks
    weight = (pts - before.pts) / (after.pts - before.pts)
    following = {t.track_id: t for t in after.tracks}
    result = []
    for t in before.tracks:
        n = following.get(t.track_id)
        if n is None:
            result.append(t)
        else:
            result.append(replace(t, x1=t.x1 + (n.x1 - t.x1) * weight,
                                  y1=t.y1 + (n.y1 - t.y1) * weight,
                                  x2=t.x2 + (n.x2 - t.x2) * weight,
                                  y2=t.y2 + (n.y2 - t.y2) * weight))
    return result


class RecordedAnalysis:
    """Decode ahead, but publish samples only when their video frames are due."""

    def __init__(self, path: str, fps: float, width: int, stride: int,
                 detector: YOLO11BusDetector, tracker: BusTracker):
        self.path, self.fps, self.width = path, fps, width
        self.main_gate_demo = is_main_gate_demo(path)
        # Keep at least the original sample rate, using more frames on low-FPS clips.
        self.stride = max(1, min(stride, int(fps / 12)))
        self.detector, self.tracker = detector, tracker
        # About two seconds at 15 samples/s, bounded even for long uploads.
        self.queue: Queue[Sample] = Queue(maxsize=32)
        self.stop = Event()
        self.before: Sample | None = None
        self.after: Sample | None = None

    def line_override_at(self, pts: float) -> VirtualLineConfig | None:
        return MAIN_GATE_OUT if self.main_gate_demo and pts >= MAIN_GATE_CUT_SEC else None

    def tracks_at(self, pts: float) -> list[TrackedObject]:
        # Inference can lag playback. Never carry a box across the camera cut.
        line = self.line_override_at(pts)
        if self.before is None or self.before.line_override != line:
            return []
        after = self.after if self.after and self.after.line_override == line else None
        return preview_tracks(self.before, after, pts)

    def __enter__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="recorded-analysis")
        self.job = self.pool.submit(self._analyze)
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.pool.shutdown(wait=True)

    def _analyze(self) -> int:
        if isinstance(self.detector, YOLO11BusDetector):
            import torch
            threads = torch.get_num_threads()
            try:
                torch.set_num_threads(min(4, threads))
                return self._analyze_frames()
            finally:
                torch.set_num_threads(threads)
        return self._analyze_frames()

    def _analyze_frames(self) -> int:
        cap = open_recording(self.path)
        count = 0

        def frames():
            nonlocal count
            for idx, pts in enumerate(media_times(cap, self.fps)):
                if self.stop.is_set():
                    return
                count += 1
                if idx % self.stride == 0:
                    yield idx, pts, read_frame(cap, self.width)

        previous = None
        current_line = None
        boxes = []
        predict = getattr(self.detector, "detect_recorded", self.detector.detect)
        try:
            if not cap.isOpened():
                raise ValueError("Unable to open recording for detection.")
            # Prepare just one more sample while inference uses the current frame.
            with ThreadPoolExecutor(max_workers=1, thread_name_prefix="recorded-decode") as reader:
                stream = frames()
                pending = reader.submit(next, stream, None)
                while not self.stop.is_set():
                    item = pending.result()
                    if item is None:
                        break
                    pending = reader.submit(next, stream, None)
                    idx, pts, frame = item
                    line = self.line_override_at(pts)
                    if line != current_line:
                        self.tracker.reset()
                        previous = None
                        current_line = line
                    # Repeated frames still advance the tracker and crossing clock.
                    if previous is None or not np.array_equal(previous, frame):
                        boxes = predict(frame)
                    previous = frame
                    sample = Sample(idx, pts, frame, self.tracker.update(boxes, frame), line)
                    while not self.stop.is_set():
                        try:
                            self.queue.put(sample, timeout=.05)
                            break
                        except Full:
                            continue
        finally:
            cap.release()
        return count

    def prime(self, cancel: Event) -> None:
        # Absorb short CPU spikes without delaying replay of an already cached clip.
        target = min(self.queue.maxsize, math.ceil(1.25 * self.fps / self.stride))
        until = time.perf_counter() + 1.8
        while self.queue.qsize() < target and not self.job.done() and time.perf_counter() < until:
            if cancel.wait(.005):
                return

    def due(self, index: int, cancel: Event | None = None,
            on_stall: Callable[[], None] | None = None) -> Iterator[Sample]:
        """Wait only for scheduled samples, never for a future interpolation point.

        The renderer must not run past a pending detection. During shutdown and
        final draining the caller can still use the nonblocking form.
        """
        if self.job.done():
            self.job.result()  # surface worker failures during playback
        started = time.perf_counter()
        while True:
            if self.after is None:
                expected = 0 if self.before is None else self.before.index + self.stride
                wait = cancel is not None and expected <= index
                if wait and cancel.is_set():
                    return
                try:
                    self.after = self.queue.get(timeout=.025 if wait else 0)
                except Empty:
                    if not wait:
                        return
                    if self.job.done():
                        count = self.job.result()
                        if self.queue.empty():
                            if count <= index:
                                raise ValueError("The recording ended early during detection. Check the video file.")
                            raise ValueError("Missing detection sample for recording frame.")
                    if on_stall and time.perf_counter() - started > .2:
                        on_stall()
                        on_stall = None
                    continue
            if self.after.index > index:
                return
            self.before, self.after = self.after, None
            yield self.before

    def pending(self) -> bool:
        return not self.job.done() or self.after is not None or not self.queue.empty()


class PlaybackClock:
    def __init__(self, cancel: Event, pause: Event):
        self.cancel, self.pause = cancel, pause
        self.start = time.perf_counter()
        self.paused_seconds = 0.0

    def wait(self, pts: float) -> bool:
        while not self.cancel.is_set():
            if self.pause.is_set():
                paused_at = time.perf_counter()
                while self.pause.is_set() and not self.cancel.wait(.01):
                    pass
                duration = time.perf_counter() - paused_at
                self.start += duration
                self.paused_seconds += duration
                continue
            remaining = self.start + pts - time.perf_counter()
            if remaining <= 0:
                return True
            self.cancel.wait(min(remaining, .02))
        return False

    def behind(self, pts: float, fps: float) -> bool:
        return time.perf_counter() - self.start - pts > 1 / min(fps, 30)

    def resync(self, pts: float) -> None:
        # Don't race through the next buses to catch up after a detector stall.
        now = time.perf_counter()
        if now - self.start - pts > .10:
            self.start = now - pts
