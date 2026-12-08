"""Clean the dictionary recordings and measure fidelity against their sources."""

from hashlib import sha256

import numpy as np
from scipy import signal

from prepare_meow_assets import CLIPS, QUIET, RATE, SOURCE_SHA256, denoise, read_recording
from prepare_natural_meows import SOURCES


RECORDINGS = (("pleading-cat.oga", SOURCE_SHA256, QUIET,
               tuple((i, *bounds) for i, bounds in enumerate(CLIPS))),
              *((name, digest, quiet, calls) for name, digest, _, quiet, calls in SOURCES))
BAND_HZ = (75, 9_000)
# The young-cat recording has persistent low rumble and noise around 300 Hz.
# Its visible voiced ridge starts around 680 Hz, with harmonics above it.
RUMBLE_HZ = {"young-cat.ogg": 550}
FRAME = 1024
HOP = 240
OCTAVES = np.array([0, 125, 250, 500, 1000, 2000, 4000, 8000, RATE / 2 + 1])


def segment(samples, start, end):
    return samples[round(start * RATE):round(end * RATE)]


def pcm(samples, peak, fade_in_ms):
    samples = samples.copy()
    for edge, duration in ((samples, fade_in_ms), (samples[::-1], 25)):
        width = duration * RATE // 1000
        edge[:width] *= np.linspace(0, 1, width)
    return np.rint(samples / np.max(np.abs(samples)) * peak).astype("<i2")


def pitch_lags(frames):
    """Estimate period from the first strong peak of normalized autocorrelation."""
    centered = frames - frames.mean(axis=1, keepdims=True)
    lags = np.arange(RATE // 1400, RATE // 140 + 1)
    correlations = np.stack([
        np.sum(centered[:, :-lag] * centered[:, lag:], axis=1) /
        np.maximum(np.linalg.norm(centered[:, :-lag], axis=1) *
                   np.linalg.norm(centered[:, lag:], axis=1), 1)
        for lag in lags
    ], axis=1)
    peaks = ((correlations[:, 1:-1] > correlations[:, :-2]) &
             (correlations[:, 1:-1] >= correlations[:, 2:]))
    candidates = np.where(peaks, correlations[:, 1:-1], 0)
    strength = candidates.max(axis=1)
    first = np.argmax(candidates >= .90 * strength[:, None], axis=1)
    return lags[1:-1][first], strength


def fidelity(raw, variants, rumble_hz):
    def frame_view(samples):
        if rumble_hz:
            highpass = signal.butter(4, rumble_hz, "highpass", fs=RATE, output="sos")
            samples = signal.sosfiltfilt(highpass, samples)
        return np.lib.stride_tricks.sliding_window_view(samples.astype(float), FRAME)[::HOP]

    frames = frame_view(raw)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    active = rms >= .20 * rms.max()
    frequencies = np.fft.rfftfreq(FRAME, 1 / RATE)
    bins = np.searchsorted(frequencies, OCTAVES[:-1])

    def describe(samples):
        frames = frame_view(samples)[active]
        power = np.abs(np.fft.rfft(frames * np.hanning(FRAME)))**2
        bands = np.add.reduceat(power, bins, axis=1)
        return bands / bands.sum(axis=1, keepdims=True), *pitch_lags(frames)

    reference, reference_lags, strength = describe(raw)
    voiced = strength >= .65
    if not voiced.any():
        raise ValueError("Recording has no confidently periodic active frames")
    report = {"active_frames": int(active.sum()), "periodic_reference_frames": int(voiced.sum())}
    for name, samples in variants.items():
        bands, lags, periodicity = describe(samples)
        distance = 0.5 * np.abs(bands - reference).sum(axis=1)
        difference = np.abs(1200 * np.log2(reference_lags[voiced] / lags[voiced]))
        report[name] = {
            "median_octave_power_distance": round(float(np.median(distance)), 6),
            "median_4k_to_8k_power_fraction": round(float(np.median(bands[:, -2])), 6),
            "pitch_within_semitone_fraction": round(float(np.mean(
                (difference <= 100) & (periodicity[voiced] >= .55))), 4),
        }
    report["raw_median_4k_to_8k_power_fraction"] = round(float(np.median(reference[:, -2])), 6)
    return report


def prepare(assets, stems, legacy):
    voices, references, measurements = {}, {}, []
    for filename, expected_hash, quiet, calls in RECORDINGS:
        path = assets / filename
        if sha256(path.read_bytes()).hexdigest() != expected_hash:
            raise ValueError(f"The archived recording has changed: {filename}")
        source = read_recording(path)
        # Leave a gap between the noise estimate and the independent measurement.
        training = [(start, start + .4 * (end - start)) for start, end in quiet]
        holdout = [(end - .4 * (end - start), end) for start, end in quiet]
        rumble_hz = RUMBLE_HZ.get(filename)
        edges = (rumble_hz or BAND_HZ[0], BAND_HZ[1])
        filtered = denoise(source, training, edges=edges)
        residual = np.concatenate([segment(filtered, start, end) for start, end in holdout])
        background = np.concatenate([segment(source, start, end) for start, end in holdout])
        noise_db = float(20 * np.log10(np.linalg.norm(residual) / np.linalg.norm(background)))
        if noise_db > -3:
            raise ValueError(f"Insufficient held-out background attenuation: {filename} ({noise_db:.1f} dB)")
        report = {"recording": filename, "sha256": expected_hash, "noise_estimate_intervals_s": training,
                  "held_out_intervals_s": holdout, "held_out_noise_change_db": round(noise_db, 2),
                  "before_peak_normalization": True, "band_hz": edges,
                  "fidelity_highpass_hz": rumble_hz, "calls": []}
        for index, start, end in calls:
            for suffix, finish, fade_in in (("", start + .42, 25), ("~", end, 10)):
                syllable = stems[index] + suffix
                old = np.frombuffer(legacy[syllable], dtype="<i2")
                clean = pcm(segment(filtered, start, finish), 6000, fade_in)
                raw = pcm(segment(source, start, finish), 6000, fade_in)
                if len(clean) != len(old) or len(raw) != len(old):
                    raise ValueError(f"Source frame count differs from the existing template: {syllable}")
                voices[syllable] = clean.tobytes()
                references[syllable] = raw.tobytes()
                metrics = fidelity(raw, {"previous": old, "clean": clean}, rumble_hz)
                previous_shape = metrics["previous"]["median_octave_power_distance"]
                cleaned_shape = metrics["clean"]["median_octave_power_distance"]
                if cleaned_shape >= previous_shape or metrics["clean"]["pitch_within_semitone_fraction"] < .95:
                    raise ValueError(f"Source fidelity check failed: {syllable}")
                report["calls"].append({"syllable": syllable, "source_interval_s": [start, finish],
                                        "frames": len(clean), **metrics})
        measurements.append(report)
    return {syllable: voices[syllable] for syllable in legacy}, references, measurements
