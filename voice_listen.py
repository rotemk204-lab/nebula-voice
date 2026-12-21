"""Record from the microphone until a stop file appears, then print the Hebrew text as JSON.

Runs in the voice environment (C:\\Work\\tools\\voice-venv), not in the window's Python, because
faster-whisper and the NVIDIA libraries live there. Nothing is sent anywhere: the model is loaded
from C:\\Work\\models only, and the recording is deleted in memory after transcription.

    voice_listen.py <stop-file>

Prints one line: {"text": "..."} or {"error": "..."}. The caller puts the text into the request
box. Nothing here runs a request; the user still presses "בצע".
"""

import glob
import json
import os
import sys
import time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
# Output goes to a file, where Python would use the Windows code page (cp1255) and the Hebrew would break.
sys.stdout.reconfigure(encoding="utf-8")
MODEL = r"C:\Work\models\whisper-ivrit-ct2"

# The NVIDIA DLLs load only when their folders are on PATH (found by the GPU probe, 19.12).
VENV = Path(sys.executable).resolve().parent.parent
for bin_dir in glob.glob(str(VENV / "Lib" / "site-packages" / "nvidia" / "*" / "bin")):
    os.add_dll_directory(bin_dir)
    os.environ["PATH"] = bin_dir + os.pathsep + os.environ["PATH"]

import numpy as np  # noqa: E402
import sounddevice as sd  # noqa: E402
from endpoint import Endpointer  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

RATE = 16000


def mic_device():
    """The microphone named in FREEFALL_MIC (part of the name), or None for the Windows default."""
    want = os.environ.get("FREEFALL_MIC", "").lower()
    if want:
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and want in d["name"].lower():
                return i
    return None


def min_threshold() -> float:
    """FREEFALL_SENS 1..10 (10 hears the quietest voice, 1 only a close, loud one): the quietest sound that counts as speech."""
    sens = min(10, max(1, int(os.environ.get("FREEFALL_SENS", "6") or 6)))
    return 0.004 * 1.25 ** (10 - sens)


def record(stop_file: Path) -> tuple[np.ndarray, bool]:
    """Record until the stop file appears or the user stops talking. Returns the audio and whether speech was heard."""
    chunks, last = [], [0.0]
    ep = Endpointer(min_threshold=min_threshold())

    def callback(indata, frames, time_info, status):
        chunk = indata[:, 0].copy()
        chunks.append(chunk)
        last[0] = float(np.sqrt(np.mean(chunk ** 2)))
        ep.feed(last[0], frames / RATE)

    with sd.InputStream(device=mic_device(), samplerate=RATE, channels=1, dtype="float32", blocksize=RATE // 10,
                        callback=callback):
        ticks = 0
        while not stop_file.exists() and not ep.done:
            time.sleep(0.05)
            ticks += 1
            if ticks % 4 == 0:  # the window draws a level meter from these lines
                print(json.dumps({"level": round(last[0], 5), "threshold": round(ep.threshold(), 5)}), flush=True)
    audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    return audio, ep.heard


def load_model() -> WhisperModel:
    try:
        return WhisperModel(MODEL, device="cuda", compute_type="float16", local_files_only=True)
    except Exception:  # no GPU or missing DLL: the slower CPU model still works
        return WhisperModel(MODEL, device="cpu", compute_type="int8", local_files_only=True)


def main() -> int:
    if len(sys.argv) != 2:
        print(json.dumps({"error": "usage: voice_listen.py <stop-file>"}, ensure_ascii=False))
        return 2
    stop_file = Path(sys.argv[1])
    audio, heard = record(stop_file)
    stop_file.unlink(missing_ok=True)
    if not heard or len(audio) < RATE // 4:  # no speech (Whisper invents text for noise): do not transcribe
        print(json.dumps({"text": ""}, ensure_ascii=False))
        return 0
    print(json.dumps({"status": "transcribing"}), flush=True)  # the window shows "transcribing" while the model works
    start = time.perf_counter()
    model = load_model()
    loaded = time.perf_counter()
    segments, _ = model.transcribe(audio, language="he", beam_size=5, vad_filter=True)
    # Whisper invents sentences for noise; keep only parts the model itself rates as speech.
    kept = [s.text.strip() for s in segments if s.no_speech_prob < 0.5 and s.avg_logprob > -1.0]
    text = " ".join(t for t in kept if any("֐" <= c <= "׿" for c in t)).strip()  # the user speaks Hebrew
    secs = {"voice_load": round(loaded - start, 2), "voice_text": round(time.perf_counter() - loaded, 2)}
    print(json.dumps({"text": text, "secs": secs}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # shown in the window; there is no terminal to print to
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        sys.exit(1)
