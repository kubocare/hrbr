# ============================================================
# HRBR Sleep Service — Circular Data Buffer
# ============================================================

import time
from collections import deque

import numpy as np
from scipy.signal import detrend

from config import (
    BUFFER_MAX_SAMPLES, HR_MIN, HR_MAX, BR_MIN, BR_MAX,
    MIN_SAMPLES_FOR_CLASSIFY
)

# Minimum phase samples required for phase-derived features
MIN_PHASE_SAMPLES = 30


class VitalsSample:
    """Single vitals reading."""

    __slots__ = ('timestamp', 'hr', 'br', 'distance', 'presence', 'lux',
                 'total_phase', 'breath_phase', 'heart_phase')

    def __init__(self, timestamp, hr, br, distance, presence, lux=None,
                 total_phase=None, breath_phase=None, heart_phase=None):
        self.timestamp = timestamp
        self.hr = hr
        self.br = br
        self.distance = distance
        self.presence = presence
        self.lux = lux
        self.total_phase = total_phase
        self.breath_phase = breath_phase
        self.heart_phase = heart_phase


class DataBuffer:
    """Fixed-size circular buffer for vitals data with windowed feature extraction."""

    def __init__(self, max_samples=BUFFER_MAX_SAMPLES):
        self.max_samples = max_samples
        self.samples = deque(maxlen=max_samples)
        self.last_presence_time = None

    def add(self, sample: VitalsSample):
        """Add a sample, applying outlier rejection."""
        if sample.hr is not None and not (HR_MIN <= sample.hr <= HR_MAX):
            sample.hr = None
        if sample.br is not None and not (BR_MIN <= sample.br <= BR_MAX):
            sample.br = None

        self.samples.append(sample)

        if sample.presence:
            self.last_presence_time = sample.timestamp

    def clear(self):
        self.samples.clear()
        self.last_presence_time = None

    @property
    def count(self):
        return len(self.samples)

    @property
    def has_enough_data(self):
        return len(self.samples) >= MIN_SAMPLES_FOR_CLASSIFY

    def get_window_features(self):
        """Extract statistical features from the current buffer window.

        Returns dict with: hr_mean, hr_std, hr_cv, br_mean, br_std, br_cv,
                          movement, sample_count
        Returns None if insufficient data.
        """
        if not self.has_enough_data:
            return None

        hrs = [s.hr for s in self.samples if s.hr is not None]
        brs = [s.br for s in self.samples if s.br is not None]
        dists = [s.distance for s in self.samples if s.distance is not None]

        if len(hrs) < MIN_SAMPLES_FOR_CLASSIFY // 2:
            return None

        hr_arr = np.array(hrs, dtype=np.float64)
        hr_mean = float(np.mean(hr_arr))
        hr_std = float(np.std(hr_arr))
        hr_cv = hr_std / hr_mean if hr_mean > 0 else 0.0

        features = {
            'hr_mean': hr_mean,
            'hr_std': hr_std,
            'hr_cv': hr_cv,
            'sample_count': len(self.samples),
        }

        if len(brs) >= MIN_SAMPLES_FOR_CLASSIFY // 2:
            br_arr = np.array(brs, dtype=np.float64)
            features['br_mean'] = float(np.mean(br_arr))
            features['br_std'] = float(np.std(br_arr))
            features['br_cv'] = features['br_std'] / features['br_mean'] if features['br_mean'] > 0 else 0.0
        else:
            features['br_mean'] = None
            features['br_std'] = None
            features['br_cv'] = None

        if len(dists) >= 3:
            features['movement'] = float(np.std(dists))
        else:
            features['movement'] = 0.0

        # ---- Phase-derived features ----
        total_phases = [s.total_phase for s in self.samples if s.total_phase is not None]
        breath_phases = [s.breath_phase for s in self.samples if s.breath_phase is not None]

        if len(total_phases) >= MIN_PHASE_SAMPLES:
            # Phase movement: std of detrended unwrapped total phase
            tp = np.unwrap(np.array(total_phases, dtype=np.float64))
            tp_detrended = detrend(tp)
            features['phase_movement'] = float(np.std(tp_detrended))
        else:
            features['phase_movement'] = None

        if len(breath_phases) >= MIN_PHASE_SAMPLES:
            bp = np.unwrap(np.array(breath_phases, dtype=np.float64))
            bp_detrended = detrend(bp)

            # Breath amplitude: peak-to-peak of detrended breath phase
            features['breath_amplitude'] = float(np.ptp(bp_detrended))

            # Breath regularity: autocorrelation peak in breathing range
            features['breath_regularity'] = float(_breath_regularity(bp_detrended))
        else:
            features['breath_amplitude'] = None
            features['breath_regularity'] = None

        return features

    def get_all_phases(self):
        """Get all total_phase values (for diagnostics)."""
        return [s.total_phase for s in self.samples if s.total_phase is not None]

    def get_all_hr(self):
        """Get all valid HR values (for baseline calculation)."""
        return [s.hr for s in self.samples if s.hr is not None]

    def get_all_br(self):
        """Get all valid BR values (for baseline calculation)."""
        return [s.br for s in self.samples if s.br is not None]

    def seconds_since_presence(self):
        """Seconds since last presence detected. None if never seen."""
        if self.last_presence_time is None:
            return None
        return time.time() - self.last_presence_time


def _breath_regularity(signal_detrended):
    """Compute breath regularity via autocorrelation (Wiener-Khinchin).

    Returns value 0-1 where 1 = perfectly periodic breathing.
    Looks for autocorrelation peak in lag range 3-8 samples
    (corresponds to 12-24 BPM at 1Hz sampling).
    """
    n = len(signal_detrended)
    if n < 10:
        return 0.0

    # Wiener-Khinchin: autocorrelation via FFT
    f = np.fft.fft(signal_detrended, n=2 * n)
    acf = np.fft.ifft(f * np.conj(f)).real[:n]

    # Normalize by zero-lag (variance)
    if acf[0] <= 0:
        return 0.0
    acf /= acf[0]

    # Find peak in breathing-frequency lag range (3-8 samples at 1Hz = 7.5-20 BPM)
    lag_min = 3
    lag_max = min(8, n - 1)
    if lag_max <= lag_min:
        return 0.0

    search_region = acf[lag_min:lag_max + 1]
    peak_val = float(np.max(search_region))

    # Clamp to [0, 1]
    return max(0.0, min(1.0, peak_val))
