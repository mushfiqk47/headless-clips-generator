"""Isolated worker for parakeet.dll so CUDA driver shutdown errors stay out of the main process."""

from pathlib import Path
import argparse
import ctypes
import json
import os
import sys


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--parakeet-dir", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--vad", default="")
    parser.add_argument("--wav", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-segment", type=int, default=30)
    args = parser.parse_args()

    pdir = Path(args.parakeet_dir)
    os.add_dll_directory(str(pdir))
    lib = ctypes.CDLL(str(pdir / "parakeet.dll"))

    lib.parakeet_capi_load.argtypes = [ctypes.c_char_p]
    lib.parakeet_capi_load.restype = ctypes.c_void_p
    lib.parakeet_capi_load_error.restype = ctypes.c_char_p
    lib.parakeet_capi_free.argtypes = [ctypes.c_void_p]
    lib.parakeet_capi_free_string.argtypes = [ctypes.c_void_p]
    lib.parakeet_capi_last_error.argtypes = [ctypes.c_void_p]
    lib.parakeet_capi_last_error.restype = ctypes.c_char_p
    lib.parakeet_capi_transcribe_path_json.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    lib.parakeet_capi_transcribe_path_json.restype = ctypes.c_void_p
    lib.parakeet_capi_transcribe_path_json_vad_with.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p,
    ]
    lib.parakeet_capi_transcribe_path_json_vad_with.restype = ctypes.c_void_p

    ctx = lib.parakeet_capi_load(args.model.encode("utf-8"))
    if not ctx:
        err = lib.parakeet_capi_load_error()
        sys.stderr.write(f"ASR load failed: {err.decode('utf-8', 'replace') if err else 'unknown'}\n")
        sys.stderr.flush()
        os._exit(2)

    vad = None
    if args.vad and Path(args.vad).exists():
        vad = lib.parakeet_capi_load(args.vad.encode("utf-8"))
        if not vad:
            err = lib.parakeet_capi_load_error()
            sys.stderr.write(f"VAD load failed: {err.decode('utf-8', 'replace') if err else 'unknown'}\n")
            sys.stderr.flush()
            os._exit(2)

    opts = json.dumps({"max_segment": args.max_segment}).encode("utf-8")
    if vad:
        raw = lib.parakeet_capi_transcribe_path_json_vad_with(ctx, vad, args.wav.encode("utf-8"), 0, opts)
    else:
        raw = lib.parakeet_capi_transcribe_path_json(ctx, args.wav.encode("utf-8"), 0)

    if not raw:
        err = lib.parakeet_capi_last_error(ctx)
        sys.stderr.write(f"Transcribe failed: {err.decode('utf-8', 'replace') if err else 'unknown'}\n")
        sys.stderr.flush()
        os._exit(3)

    payload = ctypes.cast(raw, ctypes.c_char_p).value.decode("utf-8")
    data = json.loads(payload)
    lib.parakeet_capi_free_string(raw)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    if vad:
        lib.parakeet_capi_free(vad)
    lib.parakeet_capi_free(ctx)
    sys.stdout.write(f"OK words={len(data.get('words', []))}\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
