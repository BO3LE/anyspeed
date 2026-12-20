"""The retuning engine: vocal + maqam -> retuned vocal and a report of where its notes landed.

Two steps, so that one vocal can be recoloured to all five maqamat without being taken apart
five times:

    analysis = analyse(vocal, sample_rate)          # pitch, notes, WORLD frames, tonic and mode
    result = apply(analysis, "rast")                 # map, resynthesise, measure

``retune`` is the contract's one-call form of the same thing.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from anyspeed_contracts import MAQAM_IDS, MaqamResult, PitchTrack

from . import mapping, notes as notes_mod, pitch as pitch_mod, resynth, specs, tonic as tonic_mod

__all__ = ["Analysis", "analyse", "apply", "measure", "retonic", "retune"]

WITHIN_CENTS = 15.0
MOVED_CENTS = 5.0            # a vocal whose largest shift is below this is returned untouched: a vocoder pass
                             # costs more in colour than so small a correction gains in tuning


@dataclass
class Analysis:
    """Everything about a vocal that does not depend on the target maqam."""

    sample_rate: int                     # the caller's rate
    n_samples: int                       # the caller's length
    work_rate: int                       # the rate WORLD ran at (the caller's, unless that was below 16 kHz)
    frames: resynth.WorldFrames | None   # None when there is nothing voiced
    original: np.ndarray                 # the caller's audio, float32
    curve: np.ndarray                    # cents above notes.REF_HZ per 5 ms frame, NaN where unvoiced
    segments: list[notes_mod.Segment]
    tonic: tonic_mod.TonicEstimate | None
    tonic_detected: bool
    warnings: list[str] = field(default_factory=list)

    @property
    def hop_s(self) -> float:
        return resynth.FRAME_S


def analyse(vocal, sample_rate: int, *, tonic_hz: float | None = None, pitch: PitchTrack | None = None,
            source_mode: str | None = None) -> Analysis:
    """Take a vocal apart once. ``tonic_hz`` and ``source_mode`` override what would be detected."""
    x = pitch_mod.to_mono_float(vocal)
    rate = int(sample_rate)
    if rate < 8000:
        raise ValueError("sample_rate must be at least 8000 Hz")
    if tonic_hz is not None and not (math.isfinite(tonic_hz) and tonic_hz > 0):
        raise ValueError("tonic_hz must be a positive frequency")
    if source_mode is not None and source_mode not in specs.source_modes():
        raise ValueError(f"unknown source mode {source_mode!r}; known: {', '.join(specs.source_modes())}")
    warnings: list[str] = []
    work_rate = max(rate, resynth.MIN_RATE)
    work = resynth.resample(x, rate, work_rate)
    original = x.astype(np.float32)
    silent = len(x) < int(0.1 * rate) or float(np.max(np.abs(x), initial=0.0)) < 1e-4
    frames = None if silent else resynth.analyse(work, work_rate, pitch)
    if frames is None or not np.any(frames.f0 > 0):
        warnings.append("No pitched sound was found; the vocal is returned unchanged.")
        fallback = None
        if tonic_hz is not None:
            fallback = tonic_mod.TonicEstimate(float(tonic_hz), source_mode or "major", 0.0, (float(tonic_hz), "major", 0.0), 0.0)
        return Analysis(rate, len(x), work_rate, None, original, np.full(1, np.nan), [], fallback, False, warnings)

    track = PitchTrack(hop_s=resynth.FRAME_S, f0_hz=tuple(float(v) for v in frames.f0))
    curve = notes_mod.cents_curve(track)
    segments = notes_mod.find_segments(curve, resynth.FRAME_S)
    voiced_s = float(np.sum(np.isfinite(curve))) * resynth.FRAME_S
    in_notes_s = sum(s.end - s.start for s in segments) * resynth.FRAME_S
    if not segments:
        warnings.append("No note held still long enough to be measured; the melody is mapped as one continuous curve, "
                        "which bends vibrato and cannot correct intonation.")
    elif in_notes_s < 0.5 * voiced_s:
        warnings.append(f"Only {100 * in_notes_s / voiced_s:.0f}% of the sung time is in stable notes (fast runs or heavy ornament); "
                        "the rest is mapped as a continuous curve and is less exact.")

    modes = None if source_mode is None else (source_mode,)
    estimate = tonic_mod.analyse(track, segments=segments, tonic_hz=tonic_hz, modes=modes)
    if tonic_hz is None:
        warnings += _tonic_warnings(estimate)
    return Analysis(rate, len(x), work_rate, frames, original, curve, segments, estimate, tonic_hz is None, warnings)


def retonic(analysis: Analysis, *, tonic_hz: float | None = None, source_mode: str | None = None) -> Analysis:
    """The same analysis with another tonic or source scale, without taking the vocal apart again.
    ``tonic_hz=None`` detects the tonic afresh (within ``source_mode`` if that is given)."""
    if analysis.frames is None:
        return analysis
    if source_mode is not None and source_mode not in specs.source_modes():
        raise ValueError(f"unknown source mode {source_mode!r}; known: {', '.join(specs.source_modes())}")
    track = PitchTrack(hop_s=resynth.FRAME_S, f0_hz=tuple(float(v) for v in analysis.frames.f0))
    estimate = tonic_mod.analyse(track, segments=analysis.segments, tonic_hz=tonic_hz,
                                 modes=None if source_mode is None else (source_mode,))
    warnings = [w for w in analysis.warnings if not w.startswith(("Tonic detected", "The tonic is uncertain"))]
    if tonic_hz is None:
        warnings += _tonic_warnings(estimate)
    return Analysis(analysis.sample_rate, analysis.n_samples, analysis.work_rate, analysis.frames, analysis.original, analysis.curve,
                    analysis.segments, estimate, tonic_hz is None, warnings)


def _tonic_warnings(estimate: tonic_mod.TonicEstimate) -> list[str]:
    out = [f"Tonic detected as {estimate.tonic_hz:.1f} Hz; the original melody reads closest to {estimate.mode}. If that is wrong, set the tonic yourself."]
    if estimate.close_call:
        out.append(f"The tonic is uncertain: {estimate.runner_up[0]:.1f} Hz in {estimate.runner_up[1]} fits almost as well.")
    elif estimate.poor_fit:
        out.append(f"The tonic is uncertain: the melody fits no scale closely, as when it does not come to rest on its tonic "
                   f"or other instruments are still in the vocal. The next candidate is {estimate.runner_up[0]:.1f} Hz in {estimate.runner_up[1]}.")
    elif estimate.little_evidence:
        out.append(f"The tonic is uncertain: only {estimate.evidence_s:.1f} s of held notes to go on. "
                   f"The next candidate is {estimate.runner_up[0]:.1f} Hz in {estimate.runner_up[1]}.")
    return out


def measure(audio: np.ndarray, sample_rate: int, segments: list[notes_mod.Segment]) -> list[float]:
    """Centre of each note's time span in ``audio``, in cents above notes.REF_HZ (NaN if unvoiced there).

    The pitch is read afresh from the audio, and with YIN, not with the WORLD estimator the
    analysis used: nothing is carried over from the synthesis, so this is a measurement of the
    result and not a restatement of what was asked for."""
    track = pitch_mod.estimate(audio, sample_rate, hop_s=resynth.FRAME_S, method="yin")
    curve = notes_mod.cents_curve(track)
    centres = []
    for seg in segments:
        part = curve[seg.start:min(seg.end, len(curve))]
        voiced = np.isfinite(part)
        centres.append(notes_mod.centre_cents(part, resynth.FRAME_S) if voiced.sum() >= 0.5 * max(1, len(part)) else float("nan"))
    return centres


def apply(analysis: Analysis, maqam_id: str, *, flavour: str = specs.DEFAULT_FLAVOUR) -> MaqamResult:
    """Recolour an analysed vocal to ``maqam_id``."""
    if maqam_id not in MAQAM_IDS:
        raise ValueError(f"unknown maqam {maqam_id!r}; known: {', '.join(MAQAM_IDS)}")
    spec = specs.get_maqam(maqam_id, flavour)
    warnings = list(analysis.warnings)
    if spec.flavour != flavour:
        warnings.append(f"Flavour {flavour!r} has no table for {spec.name}; the {spec.flavour!r} table was used.")
    if analysis.frames is None or analysis.tonic is None:
        tonic_hz = analysis.tonic.tonic_hz if analysis.tonic is not None else 220.0
        if analysis.tonic is None:
            warnings.append("No tonic could be found; 220 Hz is reported only because a result must carry one.")
        return MaqamResult(audio=analysis.original.copy(), sample_rate=analysis.sample_rate, maqam_id=maqam_id, tonic_hz=tonic_hz,
                           tonic_detected=False, notes_before=[], notes_after=[], within_15_cents=None, source_mode=None, warnings=warnings)

    estimate = analysis.tonic
    mode = specs.source_modes()[estimate.mode]
    hop = analysis.hop_s
    offset = 1200.0 * math.log2(estimate.tonic_hz / notes_mod.REF_HZ)        # tonic above REF_HZ
    relative = [notes_mod.Segment(s.start, s.end, s.centre - offset) for s in analysis.segments]
    shift, assignments, targets = mapping.shift_curve(analysis.curve - offset, relative, hop, mode, spec)

    far = sum(1 for a in assignments if abs(a.deviation) > mapping.FAR_FROM_DEGREE)
    if far:
        warnings.append(f"{far} of {len(assignments)} notes lay more than {mapping.FAR_FROM_DEGREE:.0f} cents from any degree of the "
                        f"original's {estimate.mode} scale on this tonic and were sent to the nearest one. The tonic may be out of tune with the singer.")

    voiced = analysis.frames.f0 > 0
    largest = float(np.max(np.abs(shift[voiced]))) if np.any(voiced) else 0.0
    if largest < MOVED_CENTS:
        audio = analysis.original.copy()
        warnings.append("Every note already lies on this maqam's degrees; the vocal is returned untouched.")
    else:
        y = resynth.synthesise(analysis.frames, analysis.frames.f0 * 2.0 ** (shift / 1200.0))
        y = resynth.resample(y, analysis.work_rate, analysis.sample_rate)
        y = resynth.fit_length(y, analysis.n_samples)
        peak = float(np.max(np.abs(y), initial=0.0))
        if peak > 1.0:
            y = y * (0.999 / peak)
            warnings.append(f"The retuned vocal peaked at {peak:.2f} and was scaled down to stay within -1..1.")
        audio = y.astype(np.float32)

    degrees = [a.degree for a in assignments]
    notes_before = notes_mod.to_notes(analysis.segments, hop, tonic_hz=estimate.tonic_hz, degrees=degrees)
    after_centres = measure(audio, analysis.sample_rate, analysis.segments)
    # an octave slip of the checking tracker is not an intonation error, so each centre is read in its target's octave
    after_centres = [c - 1200.0 * round((c - offset - t) / 1200.0) if math.isfinite(c) else c for c, t in zip(after_centres, targets)]
    notes_after = notes_mod.to_notes(analysis.segments, hop, tonic_hz=estimate.tonic_hz, degrees=degrees, centres=after_centres)
    errors = [c - offset - t for c, t in zip(after_centres, targets) if math.isfinite(c)]
    lost = len(after_centres) - len(errors)
    if lost:
        warnings.append(f"{lost} notes could not be measured in the retuned vocal (no clear pitch there) and are left out of the score.")
    within = float(np.mean([abs(e) <= WITHIN_CENTS for e in errors])) if errors else None
    return MaqamResult(audio=audio, sample_rate=analysis.sample_rate, maqam_id=maqam_id, tonic_hz=estimate.tonic_hz,
                       tonic_detected=analysis.tonic_detected, notes_before=notes_before, notes_after=notes_after,
                       within_15_cents=within, source_mode=estimate.mode, warnings=warnings)


def retune(vocal, sample_rate: int, maqam_id: str, *, tonic_hz: float | None = None, flavour: str = "nominal",
           pitch: PitchTrack | None = None) -> MaqamResult:
    """Recolour a vocal to a maqam (docs/STUDIO_CONTRACT.md, section 4).

    Every note moves from its degree of the source scale to the same degree of ``maqam_id`` in
    ``flavour``; vibrato and ornaments stay as they were around the new centre; formants are
    kept. The audio that comes back has the input's length and rate. ``tonic_hz`` overrides the
    detected tonic; ``pitch`` is a pitch track the caller already has.
    """
    if maqam_id not in MAQAM_IDS:
        raise ValueError(f"unknown maqam {maqam_id!r}; known: {', '.join(MAQAM_IDS)}")
    specs.get_maqam(maqam_id, flavour)                       # fail on an unknown flavour before the heavy work
    return apply(analyse(vocal, sample_rate, tonic_hz=tonic_hz, pitch=pitch), maqam_id, flavour=flavour)
