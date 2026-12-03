"""Background camera reader. The Osmo Pocket 3 in webcam mode is a normal UVC webcam.

    python camera.py --list      # find which index is the Osmo
    python camera.py --show 1    # live preview of index 1 (press q to quit)
"""
import argparse
import threading
import time

import cv2


class Camera:
    def __init__(self, index, width=1280, height=720):
        self.index, self.width, self.height = index, width, height
        self._frame = None
        self._frame_id = 0
        self._cond = threading.Condition()
        self._running = True
        self._cap = None
        self._open()
        threading.Thread(target=self._loop, daemon=True).start()

    def _open(self):
        if self._cap is not None:
            self._cap.release()
        self._cap = cv2.VideoCapture(self.index)
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        print(f"[camera] index {self.index} opened: {self._cap.isOpened()}")

    def _loop(self):
        failures = 0
        while self._running:
            ok, frame = self._cap.read()
            if not ok:
                failures += 1
                if failures > 50:  # Osmo went to sleep / was unplugged: reopen
                    print("[camera] lost signal, reopening...")
                    self._open()
                    failures = 0
                time.sleep(0.1)
                continue
            failures = 0
            with self._cond:
                self._frame = frame
                self._frame_id += 1
                self._cond.notify_all()

    def read(self):
        """Latest frame (copy) or None."""
        with self._cond:
            return None if self._frame is None else self._frame.copy()

    def next_frame(self, timeout=1.0):
        """Block until a frame newer than the current one arrives."""
        with self._cond:
            start_id = self._frame_id
            self._cond.wait_for(lambda: self._frame_id != start_id, timeout=timeout)
            return None if self._frame is None else self._frame.copy()

    def stop(self):
        self._running = False
        self._cap.release()


def _list(max_index=6):
    for i in range(max_index):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ok, f = cap.read()
            print(f"index {i}: OPEN  frame={'%dx%d' % (f.shape[1], f.shape[0]) if ok else 'none'}")
        cap.release()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--list", action="store_true")
    p.add_argument("--show", type=int)
    a = p.parse_args()
    if a.list:
        _list()
    elif a.show is not None:
        cam = Camera(a.show)
        while True:
            f = cam.next_frame()
            if f is not None:
                cv2.imshow(f"camera {a.show}", f)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
        cam.stop()
    else:
        p.print_help()
