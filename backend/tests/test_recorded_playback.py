from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest

from app.services import recorded
from app.services.detector import YOLO11BusDetector
from app.services.geometry import VirtualLineConfig
from app.services.tracker import TrackedObject
from app.services.video_processor import SingleCameraRunner


class Clip:
    def __init__(self, values):
        self.values = values
        self.index = -1
        self.closed = False

    def isOpened(self):
        return True

    def grab(self):
        self.index += 1
        return self.index < len(self.values)

    def get(self, prop):
        return self.index * 40

    def retrieve(self):
        return True, np.full((48, 80, 3), self.values[self.index], dtype=np.uint8)

    def release(self):
        self.closed = True


def test_replay_cache_matches_exact_frame_and_model(monkeypatch):
    import sys

    calls = []
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=lambda path: None))
    monkeypatch.setattr(YOLO11BusDetector, "detect", lambda self, frame: calls.append(1) or [])
    detector = YOLO11BusDetector(__file__)
    frame = np.zeros((10, 20, 3), dtype=np.uint8)
    detector.detect_recorded(frame)
    detector.detect_recorded(frame.copy())
    frame[0, 0, 1] = 1
    detector.detect_recorded(frame)
    YOLO11BusDetector(__file__).detect_recorded(frame)
    assert len(calls) == 3


def test_interpolation_is_preview_only():
    frame = np.zeros((20, 20, 3), dtype=np.uint8)
    a = recorded.Sample(0, 0, frame, [TrackedObject(1, 0, 0, 10, 10, .9)])
    b = recorded.Sample(2, .08, frame, [TrackedObject(2, 0, 0, 1, 1, .5),
                                        TrackedObject(1, 6, 4, 16, 14, .8)])
    mid = recorded.preview_tracks(a, b, .04)
    assert len(mid) == 1 and mid[0].bottom_center == (8, 12)
    assert a.tracks[0].bottom_center == (5, 10)
    assert recorded.preview_tracks(a, None, .5) == []


def test_recorded_detection_compares_trucks_but_tracks_only_buses():
    detector = YOLO11BusDetector.__new__(YOLO11BusDetector)
    detector.recorded = True
    detector.conf_threshold = .35

    class Boxes:
        def __len__(self):
            return 2

        @staticmethod
        def tensor(values):
            return SimpleNamespace(cpu=lambda: SimpleNamespace(numpy=lambda: np.array(values)))

    boxes = Boxes()
    boxes.cls = boxes.tensor([7, 5])
    boxes.conf = boxes.tensor([.9, .8])
    boxes.xyxy = boxes.tensor([[0, 0, 30, 40], [45, 20, 70, 45]])

    def predict(**kwargs):
        assert kwargs["imgsz"] == 512 and kwargs["agnostic_nms"]
        assert kwargs["classes"] == [5, 7]
        return [SimpleNamespace(boxes=boxes)]

    detector.model = SimpleNamespace(predict=predict)
    result = detector.detect(np.zeros((48, 80, 3), dtype=np.uint8))
    assert len(result) == 1 and result[0].cls_id == 5 and result[0].x1 == 45


def test_invalid_saved_gate_does_not_leave_a_running_worker(test_env):
    from app.services.video_processor import CameraConfig
    runner = SingleCameraRunner()
    runner._running = True
    runner._run_loop(CameraConfig(line_x1=.4, line_x2=.4), test_env["SessionLocal"])
    assert not runner.is_running() and runner._status == "FAILED"
    assert "identical" in runner._error_message


def test_main_gate_cut_is_specific_to_installed_clip(tmp_path, monkeypatch):
    import hashlib

    demo = tmp_path / "sistec-campus.mp4"
    uploaded = tmp_path / "upload.mp4"
    demo.write_bytes(b"main gate edit")
    uploaded.write_bytes(demo.read_bytes())
    monkeypatch.setattr(recorded, "DEMO_PATH", demo)
    monkeypatch.setattr(recorded, "MAIN_GATE_SHA256", hashlib.sha256(demo.read_bytes()).hexdigest())
    worker = recorded.RecordedAnalysis(str(demo), 30, 640, 2, None, None)
    assert worker.line_override_at(14.99) is None
    assert worker.line_override_at(15) == recorded.MAIN_GATE_OUT
    assert not recorded.is_main_gate_demo(uploaded)
    demo.write_bytes(b"old recording")
    assert not recorded.is_main_gate_demo(demo)

    frame = np.zeros((20, 20, 3), dtype=np.uint8)
    bus = TrackedObject(1, 0, 0, 10, 10, .9)
    worker.before = recorded.Sample(448, 448 / 30, frame, [bus])
    worker.after = recorded.Sample(450, 15, frame, [TrackedObject(1, 6, 4, 16, 14, .9)], recorded.MAIN_GATE_OUT)
    assert worker.tracks_at(14.99) == [bus]
    assert worker.tracks_at(15.01) == []  # Old detections cannot appear in the new view.


def test_slow_detector_keeps_box_in_sync_and_preserves_last_event(monkeypatch):
    values = [0, 1, 2, 3, 2, 5, 6, 7, 8]
    worker_clip = Clip(values)
    monkeypatch.setattr(recorded, "open_recording", lambda path: worker_clip)
    release = Event()
    calls, samples = [], []

    def detect(frame):
        calls.append(frame[0, 0, 0])
        if len(calls) == 3:
            assert release.wait(5)
        return []

    def evaluate(**kwargs):
        samples.append((kwargs["video_time_sec"], kwargs["frame_bgr"][0, 0, 0]))
        return [SimpleNamespace(event_type="EXIT")] if len(samples) == 5 else []

    engine = SimpleNamespace(process_frame_tracks=evaluate, suppressed_duplicates_total=0, tracks={},
                             last_event_text="Exit")
    bus = TrackedObject(1, 10, 10, 25, 30, .85)
    analysis = recorded.RecordedAnalysis("test", 25, 80, 2, SimpleNamespace(detect=detect),
                                         SimpleNamespace(update=lambda boxes, frame: [bus]))
    monkeypatch.setattr(analysis, "prime", lambda cancel: None)
    runner = SingleCameraRunner()
    runner._status = "RUNNING"
    runner._total_frames = len(values)
    line = VirtualLineConfig(.1, .5, .9, .5, .4, .75)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(runner._play_recording, Clip(values), analysis, engine, None, line)
        try:
            with runner._frame_ready:
                assert runner._frame_ready.wait_for(lambda: runner._processed_frames == 6, 3)
                # Stall at index 6 for longer than the old 250 ms timeout.
                assert not runner._frame_ready.wait_for(lambda: runner._processed_frames > 6, .35)
                assert runner._status == "BUFFERING"
                assert runner._active_tracks and len(samples) == 3
            assert not job.done()
        finally:
            release.set()
        assert job.result(timeout=3) == len(values)
    assert calls == [0, 2, 6, 8]
    assert samples == [(0, 0), (.08, 2), (.16, 2), (.24, 6), (.32, 8)]
    assert runner._last_event_type == "EXIT" and worker_clip.closed
    assert runner._active_tracks and runner._processed_frames == len(values)


def test_cancel_when_detector_is_late():
    worker = recorded.RecordedAnalysis("test", 25, 80, 2, None, None)
    worker.job = SimpleNamespace(done=lambda: False)
    cancel = Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        stalled = Event()
        future = pool.submit(lambda: list(worker.due(0, cancel, stalled.set)))
        try:
            assert stalled.wait(2)
        finally:
            cancel.set()
        assert future.result(timeout=1) == []


def test_exit_color_does_not_require_a_flash_or_recolor_other_buses():
    from app.services.video_processor import _render_frame
    frame = np.zeros((320, 640, 3), dtype=np.uint8)
    buses = [TrackedObject(1, 20, 40, 120, 155, .9), TrackedObject(2, 250, 40, 380, 155, .9)]
    for flash in (None, "EXIT"):
        result = _render_frame(frame, buses, recorded.MAIN_GATE_OUT, flash, exit_ids={2})
        assert tuple(result[100, 20]) == (148, 251, 62)
        assert tuple(result[100, 250]) == (115, 108, 255)


def test_upload_does_not_inherit_pillar_span(test_env, monkeypatch):
    from app.routers import cameras
    from app.services.video_processor import CameraConfig, save_camera_config
    monkeypatch.setattr(cameras, "capture_preview_jpeg", lambda path: b"frame")
    monkeypatch.setattr(cameras, "camera_runner", SingleCameraRunner())
    save_camera_config(CameraConfig(source_uri=str(cameras.DEMO_PATH), line_x1=.31, line_x2=.65,
                                    inside_ref_y=.17, phone_key="test"))
    uploaded = cameras._select_video(test_env["tmp_path"] / "lane.mp4", None)
    assert uploaded.line_x1 < .1 and uploaded.line_x2 > .9
    assert uploaded.inside_ref_y < uploaded.line_y1


def test_cancel_with_full_lookahead_releases_decoder(monkeypatch):
    worker_clip = Clip(range(60))
    monkeypatch.setattr(recorded, "open_recording", lambda path: worker_clip)
    filled = Event()

    def detect(frame):
        if frame[0, 0, 0] == worker.queue.maxsize:
            filled.set()
        return []

    with recorded.RecordedAnalysis("test", 10, 80, 2, SimpleNamespace(detect=detect),
                                   SimpleNamespace(update=lambda boxes, frame: [])) as worker:
        assert worker.stride == 1
        assert filled.wait(2)
        assert worker.queue.full()
        assert [s.index for s in worker.due(0)] == [0]
    assert worker_clip.closed and worker.job.done()


def test_analysis_failure_is_visible(monkeypatch):
    clip = Clip([0])
    monkeypatch.setattr(recorded, "open_recording", lambda path: clip)

    def fail(frame):
        raise RuntimeError("failed detection")

    with recorded.RecordedAnalysis("test", 25, 80, 2, SimpleNamespace(detect=fail), None) as worker:
        worker.prime(Event())
        with pytest.raises(RuntimeError, match="failed detection"):
            list(worker.due(0))
    assert clip.closed
