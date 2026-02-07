from pathlib import Path
import soundfile as sf
import numpy as np


def audio_stats(path: Path) -> dict:
    data, sr = sf.read(str(path), always_2d=True)
    # Use float conversion for safe dbfs calculations
    x = data.astype(np.float64)
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    rms = float(np.sqrt(np.mean(x**2))) if x.size else 0.0

    def to_dbfs(v: float) -> float:
        if v <= 0:
            return -120.0
        return float(20.0 * np.log10(v))

    return {
        "sr": int(sr),
        "channels": int(x.shape[1]) if x.ndim == 2 else 1,
        "frames": int(x.shape[0]),
        "duration_sec": float(x.shape[0] / sr) if sr > 0 else 0.0,
        "peak_dbfs": to_dbfs(peak),
        "rms_dbfs": to_dbfs(rms),
    }
