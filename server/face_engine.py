import time

import cv2
import face_recognition
import numpy as np

from config import (ENROLL_SAMPLES, ENROLL_TIMEOUT, MATCH_THRESHOLD, MATCHES_NEEDED,
                    PROC_WIDTH, VERIFY_TIMEOUT)


def largest_face(frame_bgr):
    """Return (128-d embedding, box(top,right,bottom,left) in full-frame coords) or (None, None)."""
    h, w = frame_bgr.shape[:2]
    scale = min(1.0, PROC_WIDTH / w)
    small = cv2.resize(frame_bgr, None, fx=scale, fy=scale) if scale < 1 else frame_bgr
    rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
    locs = face_recognition.face_locations(rgb, model="hog")
    if not locs:
        return None, None
    loc = max(locs, key=lambda l: (l[2] - l[0]) * (l[1] - l[3]))
    enc = face_recognition.face_encodings(rgb, [loc])[0]
    box = tuple(int(v / scale) for v in loc)
    return enc, box


def verify(camera, known_embedding, on_box=None):
    """1:1 verification: does the person in front of the camera match this embedding?

    Returns (matched, best_distance). Grants after MATCHES_NEEDED frames under threshold.
    """
    best, hits = None, 0
    deadline = time.time() + VERIFY_TIMEOUT
    while time.time() < deadline:
        frame = camera.next_frame()
        if frame is None:
            continue
        enc, box = largest_face(frame)
        if enc is None:
            continue
        dist = float(np.linalg.norm(enc - known_embedding))
        best = dist if best is None else min(best, dist)
        if on_box:
            on_box(box, dist < MATCH_THRESHOLD)
        if dist < MATCH_THRESHOLD:
            hits += 1
            if hits >= MATCHES_NEEDED:
                return True, best
    return False, best


def enroll(camera, on_box=None):
    """Capture ENROLL_SAMPLES face embeddings and return their mean."""
    samples = []
    deadline = time.time() + ENROLL_TIMEOUT
    while len(samples) < ENROLL_SAMPLES and time.time() < deadline:
        frame = camera.next_frame()
        if frame is None:
            continue
        enc, box = largest_face(frame)
        if enc is None:
            continue
        samples.append(enc)
        if on_box:
            on_box(box, True)
        time.sleep(0.2)  # spread samples out so slight head movement is captured
    if len(samples) < ENROLL_SAMPLES // 2:
        raise RuntimeError(f"Only got {len(samples)} face samples - check lighting / framing")
    return np.mean(samples, axis=0)
