"""Colour helpers. Images are OpenCV BGR; lighting maths is done in linear light."""

import cv2
import numpy as np


def to_lin(img_u8):
    x = img_u8.astype(np.float32) / 255.0
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def to_srgb(lin):
    lin = np.clip(lin, 0, 1)
    x = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    return x * 255.0


def lab_of(img_f_bgr):
    """Lab (float, L 0-100) from BGR float 0-255."""
    return cv2.cvtColor(np.clip(img_f_bgr, 0, 255).astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)


def wall_dist(lab, ref, shadow=0.35):
    """Colour distance to the wall that forgives shadow (darker, weighted by `shadow`) but not brighter or other hue."""
    d = lab - ref
    dl = np.where(d[..., 0] < 0, shadow * d[..., 0], d[..., 0])
    return np.sqrt(dl**2 + d[..., 1] ** 2 + d[..., 2] ** 2)
