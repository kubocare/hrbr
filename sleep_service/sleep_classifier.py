# ============================================================
# HRBR Sleep Service — Rule-Based Sleep Stage Classifier
# ============================================================

import numpy as np

from config import (
    MOVEMENT_THRESHOLD,
    HR_DEEP_DROP_PCT, HR_LIGHT_DROP_PCT,
    HR_CV_REGULAR, HR_CV_VARIABLE,
    BR_CV_REGULAR, BR_CV_IRREGULAR,
    BASELINE_MIN_SAMPLES,
    PHASE_MOVEMENT_THRESHOLD,
    BREATH_REG_DEEP, BREATH_REG_REM,
    BREATH_AMP_DEEP,
    HRV_DEEP_LOW, HRV_REM_HIGH
)


# Stage definitions
STAGE_AWAKE = "AWAKE"
STAGE_LIGHT = "LIGHT"
STAGE_DEEP = "DEEP"
STAGE_REM = "REM"

# Numeric mapping: 0=AWAKE, 1=LIGHT, 2=DEEP, 3=REM
STAGE_NUM = {
    STAGE_AWAKE: 0,
    STAGE_LIGHT: 1,
    STAGE_DEEP: 2,
    STAGE_REM: 3,
}


class SleepClassifier:
    """Rule-based sleep stage classifier using HR/BR/movement features."""

    def __init__(self):
        self.hr_baseline = None
        self.br_baseline = None
        self.baseline_samples_hr = []
        self.baseline_samples_br = []
        self.baseline_ready = False

    def reset(self):
        """Reset classifier state for a new session."""
        self.hr_baseline = None
        self.br_baseline = None
        self.baseline_samples_hr.clear()
        self.baseline_samples_br.clear()
        self.baseline_ready = False

    def update_baseline(self, hr_values, br_values):
        """Accumulate samples for baseline calibration.

        Called with all HR/BR values collected so far.
        Baseline is set once we have enough samples (first ~10 min).
        """
        if self.baseline_ready:
            return

        self.baseline_samples_hr = list(hr_values)
        self.baseline_samples_br = list(br_values)

        if len(self.baseline_samples_hr) >= BASELINE_MIN_SAMPLES:
            self.hr_baseline = float(np.mean(self.baseline_samples_hr))
            if len(self.baseline_samples_br) >= BASELINE_MIN_SAMPLES:
                self.br_baseline = float(np.mean(self.baseline_samples_br))
            self.baseline_ready = True

    def classify(self, features):
        """Classify sleep stage from windowed features.

        Args:
            features: dict with hr_mean, hr_std, hr_cv, br_mean, br_std,
                      br_cv, movement, phase_movement, breath_amplitude,
                      breath_regularity

        Returns:
            (stage, stage_num, confidence) tuple
        """
        if features is None:
            return STAGE_AWAKE, STAGE_NUM[STAGE_AWAKE], 0.0

        hr_mean = features['hr_mean']
        hr_std = features.get('hr_std', 0.0)
        hr_cv = features['hr_cv']
        movement = features.get('movement', 0.0)
        br_cv = features.get('br_cv')

        # Phase-derived features (may be None if insufficient phase data)
        phase_movement = features.get('phase_movement')
        breath_reg = features.get('breath_regularity')
        breath_amp = features.get('breath_amplitude')

        # If no baseline yet, use a heuristic baseline (assume current is awake)
        if self.hr_baseline is None:
            self.hr_baseline = hr_mean

        # Calculate HR delta from baseline
        hr_delta = (self.hr_baseline - hr_mean) / self.hr_baseline if self.hr_baseline > 0 else 0.0
        features['hr_delta'] = hr_delta

        # ---- Rule-based classification ----
        confidence = 0.5  # default

        # Rule 1: Movement → Awake
        # Prefer phase-based movement (sub-mm sensitivity), fall back to distance
        if phase_movement is not None:
            is_moving = phase_movement > PHASE_MOVEMENT_THRESHOLD
        else:
            is_moving = movement > MOVEMENT_THRESHOLD

        if is_moving:
            conf = min(0.6 + (phase_movement or movement) * 0.5, 0.95)
            return STAGE_AWAKE, STAGE_NUM[STAGE_AWAKE], conf

        # Rule 2: HR at or above baseline → likely Awake
        if hr_delta < HR_LIGHT_DROP_PCT:
            return STAGE_AWAKE, STAGE_NUM[STAGE_AWAKE], 0.55

        # Below here: HR is at least slightly below baseline (sleeping)

        # Rule 3: Deep sleep — HR significantly below baseline, very regular
        if hr_delta >= HR_DEEP_DROP_PCT and hr_cv < HR_CV_REGULAR:
            confidence = 0.65
            if br_cv is not None and br_cv < BR_CV_REGULAR:
                confidence += 0.05
            # Phase confirmations boost confidence
            if breath_reg is not None and breath_reg > BREATH_REG_DEEP:
                confidence += 0.10
            if breath_amp is not None and breath_amp > BREATH_AMP_DEEP:
                confidence += 0.05
            if hr_std < HRV_DEEP_LOW:
                confidence += 0.05
            return STAGE_DEEP, STAGE_NUM[STAGE_DEEP], min(confidence, 0.95)

        # Rule 4: REM — HR variable, BR irregular, low movement
        if hr_cv > HR_CV_VARIABLE:
            confidence = 0.55
            if br_cv is not None and br_cv > BR_CV_IRREGULAR:
                confidence += 0.10
            # Phase confirmations
            if breath_reg is not None and breath_reg < BREATH_REG_REM:
                confidence += 0.10
            if hr_std > HRV_REM_HIGH:
                confidence += 0.05
            return STAGE_REM, STAGE_NUM[STAGE_REM], min(confidence, 0.95)

        # Rule 5: Default to Light sleep
        confidence = 0.60
        if hr_delta >= HR_LIGHT_DROP_PCT:
            confidence = 0.65
        return STAGE_LIGHT, STAGE_NUM[STAGE_LIGHT], confidence
