import os

# Which webcam index is the Osmo Pocket 3? Find it with: python camera.py --list
CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "2"))
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "attendance.db"))

# Face matching (face_recognition distance: lower = more similar)
MATCH_THRESHOLD = float(os.environ.get("MATCH_THRESHOLD", "0.5"))  # 0.45 stricter, 0.6 looser
MATCHES_NEEDED = 2        # frames under threshold required to grant
VERIFY_TIMEOUT = 6.0      # seconds to look for a matching face after a tap
ENROLL_SAMPLES = 10       # face samples averaged at enrollment
ENROLL_TIMEOUT = 20.0
PROC_WIDTH = 640          # frames are downscaled to this width before detection (speed)
