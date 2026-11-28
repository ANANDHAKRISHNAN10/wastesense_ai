import cv2
import numpy as np

def enhance_frame_for_lighting(frame: np.ndarray, low_light_thresh: float = 85.0) -> np.ndarray:
    """Applies CLAHE on the L-channel if average frame brightness is low."""
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)

    mean_brightness = float(np.mean(l_channel))
    if mean_brightness < low_light_thresh:
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        l_channel = clahe.apply(l_channel)
        enhanced = cv2.merge((l_channel, a_channel, b_channel))
        return cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)

    return frame