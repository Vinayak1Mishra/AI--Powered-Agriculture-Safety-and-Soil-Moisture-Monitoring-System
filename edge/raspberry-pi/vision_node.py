#!/usr/bin/env python3
"""AgriSense camera node: animals, birds, unknown people and fire, reported to the AgriSense API.

This is the detection pipeline of the original scripts in this repository (MobileNet-SSD for animals and birds, LBPH
for the owner's face, a colour test for flames), tidied up and pointed at the new API. The Telegram token is no longer
in the script: the server sends the Telegram alert, so a detection becomes a dashboard event and a phone message.

    python3 vision_node.py                       # live camera
    python3 vision_node.py --image field.jpg     # one picture, handy for testing without a camera
    python3 vision_node.py --dry-run             # print what would be sent, send nothing

Model files (put them in MODEL_DIR): deploy.prototxt and mobilenet_iter_73000.caffemodel (MobileNet-SSD),
haarcascade_frontalface_default.xml (comes with OpenCV), face_model.yml (made by train.py in this repository).
Whatever is missing is skipped with a message: fire detection needs no model file at all.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np

from agrisense_node import load_env, post_json

CLASS_NAMES = ["background", "aeroplane", "bicycle", "bird", "boat", "bottle", "bus", "car", "cat", "chair", "cow", "diningtable",
               "dog", "horse", "motorbike", "person", "pottedplant", "sheep", "sofa", "train", "tvmonitor"]
ANIMALS = {"dog", "cat", "cow", "horse", "sheep"}
CONFIDENCE = 0.6
MIN_BOX_FRACTION = 1500 / (320 * 240)       # the original ignored boxes under 1500 px on a 320x240 picture: same share of any size
FIRE_FRACTION = 12000 / (320 * 240)         # the original: 12000 flame-coloured pixels on a 320x240 picture (about 15 %)
OWNER_CONFIDENCE = 68                       # LBPH distance below this = the owner (lower is a closer match)
MIN_FACE_PX = 80
CONFIRM_FRAMES = 3                          # a detection must hold for this many frames in a row before it is reported


class Debounce:
    """Report only what stays true for several frames in a row. One orange frame or one odd box is not an alarm."""

    def __init__(self, need: int = CONFIRM_FRAMES) -> None:
        self.need, self.count = need, 0

    def update(self, hit: bool) -> bool:
        self.count = self.count + 1 if hit else 0
        return self.count >= self.need


# ------------------------------------------------------------------ detectors (each is a plain function of one picture)
def fire_fraction(img_bgr) -> float:
    """Share of the picture that is flame coloured (bright orange-red). Limitation: a sunset or an orange jacket also scores
    high, which is why CONFIRM_FRAMES exists and why the farm's flame sensor should back this up."""
    import cv2
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0, 150, 220), (20, 255, 255))
    return cv2.countNonZero(mask) / float(mask.size)


def load_detector(model_dir: str):
    import cv2
    d = Path(model_dir)
    proto, weights = d / "deploy.prototxt", d / "mobilenet_iter_73000.caffemodel"
    if not (proto.is_file() and weights.is_file()):
        print(f"[vision] {proto.name} / {weights.name} not found in {d}: animal and bird detection is off", flush=True)
        return None
    return cv2.dnn.readNetFromCaffe(str(proto), str(weights))


def count_objects(net, img_bgr) -> dict:
    """{'animal': n, 'bird': n, 'person': n} using MobileNet-SSD."""
    import cv2
    out = {"animal": 0, "bird": 0, "person": 0}
    if net is None:
        return out
    h, w = img_bgr.shape[:2]
    blob = cv2.dnn.blobFromImage(cv2.GaussianBlur(img_bgr, (3, 3), 0), 0.007843, (300, 300), 127.5)
    net.setInput(blob)
    det = net.forward()
    for i in range(det.shape[2]):
        if det[0, 0, i, 2] <= CONFIDENCE:
            continue
        name = CLASS_NAMES[int(det[0, 0, i, 1])]
        x1, y1, x2, y2 = (det[0, 0, i, 3:7] * np.array([w, h, w, h])).astype(int)
        if (x2 - x1) * (y2 - y1) < MIN_BOX_FRACTION * w * h:
            continue
        if name in ANIMALS:
            out["animal"] += 1
        elif name == "bird":
            out["bird"] += 1
        elif name == "person":
            out["person"] += 1
    return out


def load_faces(model_dir: str):
    import cv2
    d = Path(model_dir)
    if not hasattr(cv2, "face"):
        print("[vision] OpenCV has no 'face' module (install opencv-contrib-python-headless): unknown-person detection is off", flush=True)
        return None, None
    cascade_path = d / "haarcascade_frontalface_default.xml"
    cascade = cv2.CascadeClassifier(str(cascade_path) if cascade_path.is_file() else cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    model = d / "face_model.yml"
    if not model.is_file():
        print(f"[vision] {model.name} not found (run train.py): unknown-person detection is off", flush=True)
        return None, None
    rec = cv2.face.LBPHFaceRecognizer_create()
    rec.read(str(model))
    return cascade, rec


def unknown_person(cascade, recognizer, img_bgr) -> bool:
    import cv2
    if cascade is None or recognizer is None:
        return False
    gray = cv2.equalizeHist(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY))
    for (x, y, w, h) in cascade.detectMultiScale(gray, 1.2, 5):
        if w < MIN_FACE_PX or h < MIN_FACE_PX:
            continue
        _, dist = recognizer.predict(cv2.resize(gray[y:y + h, x:x + w], (200, 200)))
        if dist >= OWNER_CONFIDENCE:
            return True
    return False


def analyse(img, net, cascade, recognizer) -> dict:
    """One picture in, one raw result out (before debouncing)."""
    fire = fire_fraction(img) > FIRE_FRACTION
    objs = count_objects(net, img) if not fire else {"animal": 0, "bird": 0, "person": 0}   # same as the original: skip when on fire
    return {"fire": fire, "animal": objs["animal"], "bird": objs["bird"], "intruder": unknown_person(cascade, recognizer, img)}


def report_payload(raw: dict, confirmed: dict) -> dict | None:
    """What to send to the API, or None when there is nothing confirmed to say."""
    p = {"source": "vision", "fire": int(confirmed["fire"]), "intruder": int(confirmed["intruder"]),
         "animal": raw["animal"] if confirmed["animal"] else 0, "bird": raw["bird"] if confirmed["bird"] else 0}
    return p if any((p["fire"], p["intruder"], p["animal"], p["bird"])) else None


# ------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser(description="AgriSense camera node")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--image", help="analyse one picture and exit")
    ap.add_argument("--dry-run", action="store_true", help="print the report, do not send it")
    ap.add_argument("--show", action="store_true", help="open a preview window (needs a display)")
    ap.add_argument("--env", default=".env")
    a = ap.parse_args()
    load_env(a.env)
    url, key = (os.environ.get("AGRISENSE_URL", "").rstrip("/"), os.environ.get("AGRISENSE_KEY", ""))
    if not a.dry_run and not (url and key):
        sys.exit("Set AGRISENSE_URL and AGRISENSE_KEY in .env, or use --dry-run.")
    import cv2
    model_dir = os.environ.get("MODEL_DIR", ".")
    net = load_detector(model_dir)
    cascade, recognizer = load_faces(model_dir)

    def send(p: dict) -> None:
        if a.dry_run:
            print(f"[vision] would send {p}", flush=True)
            return
        status, reply = post_json(url, key, p)
        print(f"[vision] sent {p} -> {status} {reply.get('error', '')}", flush=True)

    if a.image:
        img = cv2.imread(a.image)
        if img is None:
            sys.exit(f"Cannot read {a.image}")
        raw = analyse(img, net, cascade, recognizer)
        print(f"[vision] {raw}", flush=True)
        p = report_payload(raw, {k: bool(v) for k, v in raw.items()})        # a single picture is its own confirmation
        send(p) if p else print("[vision] nothing to report", flush=True)
        return

    cap = cv2.VideoCapture(a.camera)
    if not cap.isOpened():
        sys.exit("Camera not opened. Check the cable, or try --camera 1.")
    cap.set(3, 320)
    cap.set(4, 240)
    db = {k: Debounce() for k in ("fire", "intruder", "animal", "bird")}
    last_sent = 0.0
    print("[vision] running. Ctrl+C to stop.", flush=True)
    try:
        while True:
            ok, img = cap.read()
            if not ok:
                time.sleep(0.2)
                continue
            raw = analyse(img, net, cascade, recognizer)
            confirmed = {k: db[k].update(bool(raw[k])) for k in db}
            p = report_payload(raw, confirmed)
            if p and time.time() - last_sent >= 5:          # the server also de-duplicates alerts, this just saves requests
                send(p)
                last_sent = time.time()
            if a.show:
                cv2.imshow("AgriSense camera", img)
                if cv2.waitKey(1) == 27:
                    break
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()


if __name__ == "__main__":
    main()
