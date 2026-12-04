"""녹음 파일 하나를 글로 바꾼다. 사용: python transcribe_one.py <녹음파일>
같은 폴더에 같은 이름의 .txt(줄마다 [분:초])를 만든다.
NVIDIA 그래픽카드가 있으면 GPU(large-v3), 없으면 CPU로 돌린다(CPU는 느려서 medium 모델).
진행률은 'PROGRESS 37' 꼴로 한 줄씩 찍는다(녹음 창이 읽는다).
"""
import sys, os, pathlib, subprocess, tempfile

try:   # pip으로 깐 NVIDIA DLL(cublas·cudnn)을 찾게 등록. 없으면 CPU로 간다
    import nvidia
    for r in nvidia.__path__:
        for d in os.listdir(r):
            b = os.path.join(r, d, "bin")
            if os.path.isdir(b):
                os.add_dll_directory(b); os.environ["PATH"] = b + os.pathsep + os.environ["PATH"]
except Exception:
    pass
import ctranslate2, imageio_ffmpeg
from faster_whisper import WhisperModel
from huggingface_hub import snapshot_download

src = pathlib.Path(sys.argv[1])
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def load(name, device, ctype):
    d = snapshot_download(f"Systran/faster-whisper-{name}", local_dir=pathlib.Path.home() / ".cache" / f"faster-whisper-{name}")
    return WhisperModel(d, device=device, compute_type=ctype)


model = None
if ctranslate2.get_cuda_device_count():
    try:
        model = load("large-v3", "cuda", "float16"); print("MODEL GPU large-v3", flush=True)
    except Exception as e:
        print(f"GPU 실패, CPU로 바꾼다: {e}", flush=True)
if model is None:
    model = load("medium", "cpu", "int8"); print("MODEL CPU medium", flush=True)

# 강의 소리는 작을 때가 많아 음량을 맞춘 16k wav로 바꿔 넣는다
wav = os.path.join(tempfile.gettempdir(), "lms_rec_tmp.wav")
subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(src), "-af", "loudnorm=I=-16:LRA=11:TP=-1.5",
                "-ac", "1", "-ar", "16000", wav], check=True, creationflags=0x08000000)
# av(PyAV) 버전 문제를 피하려고 파일 대신 소리 배열을 직접 넘긴다
import wave, numpy as np
with wave.open(wav, "rb") as w:
    audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
segs, info = model.transcribe(audio, language="ko", vad_filter=False, condition_on_previous_text=False, beam_size=5)
out = src.with_suffix(".txt")
tmp = out.with_suffix(".txt.part")
with open(tmp, "w", encoding="utf-8") as f:
    for s in segs:
        m, sec = divmod(int(s.start), 60)
        f.write(f"[{m:02d}:{sec:02d}] {s.text.strip()}\n")
        print(f"PROGRESS {min(99, int(s.end / max(info.duration, 1) * 100))}", flush=True)
tmp.replace(out)
os.remove(wav)
print(f"DONE {out}", flush=True)
