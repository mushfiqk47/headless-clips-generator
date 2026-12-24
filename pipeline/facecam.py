from pathlib import Path

from pipeline.config import Config


def detect_facecam_box(cfg: Config, video_path: Path, sample_sec: float = 5.0) -> tuple[int, int, int, int] | None:
    """Optional YuNet facecam detector; returns (x, y, w, h) or None when disabled."""
    if not cfg.facecam_detect:
        return None
    if not cfg.yunet_model_path or not Path(cfg.yunet_model_path).exists():
        raise RuntimeError("FACECAM_DETECT=1 requires YUNET_MODEL_PATH pointing to a valid YuNet ONNX file")
    import cv2

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None
    try:
        cap.set(cv2.CAP_PROP_POS_MSEC, sample_sec * 1000)
        ok, frame = cap.read()
        if not ok:
            return None
        h, w = frame.shape[:2]
        detector = cv2.FaceDetectorYN.create(cfg.yunet_model_path, "", (w, h), 0.7, 0.3, 5000)
        _, faces = detector.detect(frame)
        if faces is None or len(faces) == 0:
            return None
        # Pick the face closest to a screen corner (typical streamer facecam placement).
        def corner_dist(f):
            fx, fy, fw, fh = f[:4]
            cx, cy = fx + fw / 2, fy + fh / 2
            return min(cx, w - cx) + min(cy, h - cy)

        fx, fy, fw, fh = map(int, min(faces, key=corner_dist)[:4])
        pad_x, pad_y = int(fw * 0.6), int(fh * 0.6)
        x1, y1 = max(0, fx - pad_x), max(0, fy - pad_y)
        x2, y2 = min(w, fx + fw + pad_x), min(h, fy + fh + pad_y)
        return (x1, y1, x2 - x1, y2 - y1)
    finally:
        cap.release()
