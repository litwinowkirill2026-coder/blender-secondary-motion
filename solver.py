"""Pure-numpy physics for Secondary Motion Baker.

Each baked object is modelled as a damped angular spring (a stiff antenna, a
hanging chain link, a mirror on a stalk). Its pivot is driven by the
acceleration of the point it is attached to. Two solvers are provided:

* ``solve_periodic`` - frequency-domain solution. The response is exactly
  periodic, so a looped animation closes without a seam or a warm-up pop.
* ``solve_transient`` - time-domain integration that starts at rest. Use it
  for one-shot shots (a vehicle stopping, a door slamming).

Nothing here imports ``bpy`` so the maths can be unit-tested anywhere.
"""

from __future__ import annotations

import math

import numpy as np

TAU = 2.0 * math.pi


def acceleration(positions: np.ndarray, dt: float, periodic: bool) -> np.ndarray:
    """Second derivative of an (N, 3) position track sampled every ``dt`` s."""
    p = np.asarray(positions, dtype=float)
    if len(p) < 3:
        return np.zeros_like(p)
    if periodic:
        return (np.roll(p, -1, axis=0) - 2.0 * p + np.roll(p, 1, axis=0)) / (dt * dt)
    v = np.gradient(p, dt, axis=0)
    return np.gradient(v, dt, axis=0)


def solve_periodic(force: np.ndarray, dt: float, freq_hz: float, damping: float) -> np.ndarray:
    """Steady-state response of  x'' + 2*z*w0*x' + w0^2*x = f(t)  for periodic f.

    ``force`` has shape (N,) or (N, k); columns are solved independently.
    """
    f = np.asarray(force, dtype=float)
    n = f.shape[0]
    w0 = TAU * max(freq_hz, 1e-4)
    zeta = max(damping, 1e-4)
    w = TAU * np.fft.rfftfreq(n, d=dt)
    h = 1.0 / (w0 * w0 - w * w + 2j * zeta * w0 * w)
    if f.ndim == 2:
        h = h[:, None]
    return np.fft.irfft(np.fft.rfft(f, axis=0) * h, n=n, axis=0)


def solve_transient(force: np.ndarray, dt: float, freq_hz: float, damping: float,
                    substeps: int = 8) -> np.ndarray:
    """Same oscillator integrated from rest with semi-implicit Euler."""
    f = np.asarray(force, dtype=float)
    squeeze = f.ndim == 1
    if squeeze:
        f = f[:, None]
    w0 = TAU * max(freq_hz, 1e-4)
    zeta = max(damping, 1e-4)
    h = dt / substeps
    x = np.zeros(f.shape[1])
    v = np.zeros(f.shape[1])
    out = np.zeros_like(f)
    for i in range(f.shape[0]):
        out[i] = x
        f0 = f[i]
        f1 = f[i + 1] if i + 1 < f.shape[0] else f[i]
        for s in range(substeps):
            fs = f0 + (f1 - f0) * (s / substeps)
            a = fs - 2.0 * zeta * w0 * v - w0 * w0 * x
            v = v + a * h
            x = x + v * h
    return out[:, 0] if squeeze else out


def soft_clamp(angle: np.ndarray, limit: float) -> np.ndarray:
    """Smoothly limit an angle track so it never exceeds ``limit`` radians."""
    if limit <= 0.0:
        return angle
    return limit * np.tanh(np.asarray(angle) / limit)


def snap_period(period_s: float, loop_s: float) -> float:
    """Nearest period that fits a whole number of times into ``loop_s``."""
    if period_s <= 0.0 or loop_s <= 0.0:
        return period_s
    cycles = max(1, round(loop_s / period_s))
    return loop_s / cycles


def wind_force(n: int, dt: float, strength: float, gust: float, period_s: float,
               phase: float = 0.0) -> np.ndarray:
    """Scalar wind push over time: a steady part plus a sinusoidal gust."""
    t = np.arange(n) * dt
    if period_s <= 0.0:
        return np.full(n, strength)
    return strength * (1.0 + gust * np.sin(TAU * t / period_s + phase))


def tilt_from_local_accel(acc_local: np.ndarray, length: float) -> np.ndarray:
    """Map local XY acceleration of the pivot to angular forcing about X and Y.

    A pivot accelerating towards +Y makes the tip lag towards -Y, which is a
    positive rotation about X. Accelerating towards +X tips it to -X, which is
    a negative rotation about Y.
    """
    a = np.asarray(acc_local, dtype=float)
    inv_len = 1.0 / max(length, 1e-4)
    return np.stack([a[:, 1] * inv_len, -a[:, 0] * inv_len], axis=1)
