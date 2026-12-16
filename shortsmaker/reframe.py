"""Вертикальный кадр 9:16: трекинг лица и плавная «виртуальная камера»."""
from __future__ import annotations

from pathlib import Path

import os
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import cv2  # noqa: E402
import numpy as np

from .utils import MODELS_DIR, warn

YUNET_FILE = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
YUNET_URL = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
             "face_detection_yunet/face_detection_yunet_2023mar.onnx")


class FaceDetector:
    def __init__(self):
        self.kind = None
        if not YUNET_FILE.exists():
            try:
                import requests
                r = requests.get(YUNET_URL, timeout=30)
                r.raise_for_status()
                YUNET_FILE.parent.mkdir(parents=True, exist_ok=True)
                YUNET_FILE.write_bytes(r.content)
            except Exception:
                pass
        if YUNET_FILE.exists() and hasattr(cv2, "FaceDetectorYN"):
            try:
                self.net = cv2.FaceDetectorYN.create(str(YUNET_FILE), "", (320, 320), 0.7, 0.3, 50)
                self.kind = "yunet"
            except Exception:
                self.kind = None
        if self.kind is None:
            warn("Детектор YuNet недоступен — использую Haar (менее точный)")
            self.haar = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
            self.kind = "haar"

    def detect(self, frame) -> list[tuple]:
        """Возвращает [(cx, cy, w, h, score)] в долях кадра."""
        H, W = frame.shape[:2]
        scale = 640 / W if W > 640 else 1.0
        small = cv2.resize(frame, (int(W * scale), int(H * scale))) if scale != 1.0 else frame
        sh, sw = small.shape[:2]
        out = []
        if self.kind == "yunet":
            self.net.setInputSize((sw, sh))
            _, faces = self.net.detect(small)
            if faces is not None:
                for f in faces:
                    x, y, w, h, score = f[0], f[1], f[2], f[3], f[-1]
                    out.append(((x + w / 2) / sw, (y + h / 2) / sh, w / sw, h / sh, float(score)))
        else:
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            for (x, y, w, h) in self.haar.detectMultiScale(gray, 1.15, 6, minSize=(int(sw * 0.04),) * 2):
                out.append(((x + w / 2) / sw, (y + h / 2) / sh, w / sw, h / sh, 0.8))
        return out


_DETECTOR: FaceDetector | None = None


def analyze(video: Path, start: float, end: float, sample_fps: float = 8.0) -> list[dict]:
    """Проходит по фрагменту, находит главное лицо и склейки (смены сцен)."""
    global _DETECTOR
    if _DETECTOR is None:
        _DETECTOR = FaceDetector()
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0, start) * 1000)
    every = max(1, int(round(fps / sample_fps)))
    samples, prev_cx, prev_hist, k = [], None, None, 0
    while True:
        if k % every:
            if not cap.grab():
                break
            k += 1
            continue
        okk, frame = cap.read()
        k += 1
        if not okk:
            break
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
        if t > end + 0.2:
            break
        if t < start - 0.5:
            continue
        # склейка: резкая смена гистограммы
        tiny = cv2.cvtColor(cv2.resize(frame, (64, 36)), cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([tiny], [0, 1], None, [16, 8], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        cut = prev_hist is not None and cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA) > 0.45
        prev_hist = hist
        if cut:
            prev_cx = None
        faces = _DETECTOR.detect(frame)
        main = None
        if faces:
            def rank(f):
                area = f[2] * f[3] * f[4]
                return area / (1 + 4 * abs(f[0] - prev_cx)) if prev_cx is not None else area
            main = max(faces, key=rank)
            prev_cx = main[0]
        samples.append({"t": t, "cx": main[0] if main else None, "fw": main[2] if main else 0.0,
                        "n": len(faces), "cut": bool(cut)})
    cap.release()
    return samples


def choose_layout(samples: list[dict], src_w: int, src_h: int, want: str) -> str:
    crop_w = src_h * 9 / 16
    if crop_w > src_w * 1.01:
        return "blur"  # исходник уже уже 9:16 — вписываем
    if want in ("crop", "blur"):
        return want
    if not samples:
        return "blur"
    with_face = sum(1 for s in samples if s["cx"] is not None) / len(samples)
    # много людей в кадре широким планом — кроп кого-то отрежет
    crowded = np.mean([s["n"] >= 3 for s in samples]) > 0.5
    return "crop" if with_face >= 0.35 and not crowded else "blur"


def camera_path(samples: list[dict], src_w: int, src_h: int, deadzone: float = 0.05) -> tuple[int, list]:
    """Плавный путь левого края кропа. Возвращает (ширина кропа, [(t, x)])."""
    crop_w = int(src_h * 9 / 16) // 2 * 2
    max_x = src_w - crop_w
    if not samples:
        return crop_w, [(0.0, max_x / 2)]

    # 1) цель для каждого сэмпла; пропуски заполняем ближайшим известным лицом в пределах сцены
    targets = [None if s["cx"] is None else s["cx"] * src_w - crop_w / 2 for s in samples]
    scene = np.cumsum([1 if s["cut"] else 0 for s in samples])
    for sc in set(scene.tolist()):
        idx = [i for i in range(len(samples)) if scene[i] == sc]
        known = [i for i in idx if targets[i] is not None]
        for i in idx:
            if targets[i] is None:
                targets[i] = targets[min(known, key=lambda j: abs(j - i))] if known else max_x / 2
    targets = np.clip(np.array(targets, dtype=float), 0, max_x)

    # 2) виртуальная камера: стоит на месте, пока лицо в «мёртвой зоне», затем мягко догоняет
    dz = deadzone * src_w
    cam = np.zeros(len(targets))
    cur, vel = targets[0], 0.0
    for i, tgt in enumerate(targets):
        if samples[i]["cut"]:
            cur, vel = tgt, 0.0
        else:
            diff = tgt - cur
            if abs(diff) > dz:
                vel = 0.75 * vel + 0.25 * (diff - np.sign(diff) * dz * 0.5) * 0.35
            else:
                vel *= 0.6
            cur = float(np.clip(cur + vel, 0, max_x))
        cam[i] = cur

    # 3) сглаживание внутри сцен (без размазывания склеек)
    out = cam.copy()
    for sc in set(scene.tolist()):
        idx = np.where(scene == sc)[0]
        if len(idx) >= 5:
            seg = cam[idx]
            k = min(len(seg) // 2 * 2 - 1, 9)
            pad = np.pad(seg, (k // 2, k // 2), mode="edge")
            out[idx] = np.convolve(pad, np.ones(k) / k, mode="valid")
    path = []
    for i, s in enumerate(samples):
        if s["cut"] and path:
            path.append((s["t"] - 0.001, path[-1][1]))  # жёсткий переход на склейке
        path.append((s["t"], float(out[i])))
    return crop_w, path
