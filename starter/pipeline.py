#!/usr/bin/env python3
"""쇼츠 만들기 도구 (윈도우·맥 공용). 순서와 기준은 쇼츠_편집_지침.md를 본다.

  uv run python pipeline.py check                          설치 확인
  uv run python pipeline.py demo                           소리 없는 예시 영상 렌더 (설치 시험)
  uv run python pipeline.py transcribe 원본.m4a            전사 → transcript/
  uv run python pipeline.py cuts    shorts/s1.json         컷 경계를 파형 기준으로 다시 계산해 보여 줌
  uv run python pipeline.py build   shorts/s1.json         소리 + 자막 시각 → work/
  uv run python pipeline.py preview shorts/s1.json         저해상도 미리보기 + 프레임 표
  uv run python pipeline.py render  shorts/s1.json         1080x1920 렌더 + 소리 합치기 → output/
  uv run python pipeline.py qa      shorts/s1.json         완성본 자동 검사 → qa/
  uv run python pipeline.py sheet   기준.mp4 새영상.mp4      두 영상을 2초 간격으로 나란히
"""
from __future__ import annotations

import argparse
import difflib
import json
import math
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
RM = ROOT / "remotion"
WORK, OUT, QA, TR = (ROOT / d for d in ("work", "output", "qa", "transcript"))
FPS, SR = 30, 48000
TAIL = 2.2       # 마지막 말 뒤 여운(초)
LUFS = -16.0     # 완성본 전체 음량
SIL_MIN = 0.18   # 이보다 긴 침묵은 줄인다
SIL_KEEP = 0.08  # 침묵 양쪽에 남기는 길이
MAX_STILL = 2.6  # 이보다 오래 새 글자·그림 동작이 없으면 알려 준다 (상한 4초)
DEREVERB = {"off": None, "weak": (-6, 1.0), "mid": (-9, 1.3)}  # (최대로 낮추는 dB, 억제 세기)

for _s in (sys.stdout, sys.stderr):  # 윈도우 콘솔에서 한글이 깨지거나 멈추지 않게
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


# ------------------------------------------------------------------ 공용
def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def ff(*args):
    run(["ffmpeg", "-v", "error", "-y", *args])


def load_json(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def save_json(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def pcm(path, rate=SR) -> np.ndarray:
    raw = run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", 1, "-ar", rate, "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def write_wav(path: Path, x: np.ndarray):
    run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", SR, "-ac", 1, "-i", "-", "-c:a", "pcm_s24le", path],
        input=x.astype(np.float32).tobytes())


def resample16(x: np.ndarray) -> np.ndarray:
    raw = run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", SR, "-ac", 1, "-i", "-", "-ar", 16000, "-f", "f32le", "-"],
              input=x.astype(np.float32).tobytes(), capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def stamp(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


# ------------------------------------------------------------------ 전사
def whisper(audio: Path, model: str, device: str, words=True):
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device=device, compute_type="int8" if device == "cpu" else "float16")
    # 앞 문장을 이어받게 두면 같은 말을 반복해 지어내는 일이 잦다
    segs, info = m.transcribe(pcm(audio, 16000), language="ko", word_timestamps=words, condition_on_previous_text=False, beam_size=5)
    out = []
    for s in segs:
        out.append({"start": s.start, "end": s.end, "text": s.text,
                    "words": [{"start": w.start, "end": w.end, "word": w.word, "p": round(w.probability, 3)} for w in (s.words or [])]})
        if words:
            print(f"  {stamp(s.start)} / {stamp(info.duration)}  {s.text.strip()}", flush=True)
    return out


def transcribe(a):
    src = Path(a.input)
    if not src.exists():
        sys.exit(f"원본을 찾지 못했습니다: {src}")
    WORK.mkdir(exist_ok=True)
    ff("-i", src, "-vn", "-ac", 1, "-ar", SR, "-c:a", "pcm_s24le", WORK / "audio.wav")
    segs = whisper(WORK / "audio.wav", a.model, a.device)
    save_json(TR / "transcript.json", {"source": src.name, "model": a.model, "segments": segs})
    lines = []
    for s in segs:
        weak = [w["word"].strip() for w in s["words"] if w["p"] < 0.5]
        lines.append(f"[{s['start']:.2f} | {stamp(s['start'])}] {s['text'].strip()}" + (f"   <확인: {', '.join(weak)}>" if weak else ""))
    (TR / "transcript.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not (TR / "fixes.json").exists():
        save_json(TR / "fixes.json", {"replace": []})
    print("전사 끝: transcript/transcript.md")


@lru_cache(1)
def words():
    ws = [dict(w) for s in load_json(TR / "transcript.json")["segments"] for w in s["words"] if w["word"].strip()]
    for t, old, new in load_json(TR / "fixes.json")["replace"]:  # [단어 시작 초, "받아쓴 말", "바른 말"]
        hit = [w for w in ws if abs(w["start"] - t) < 0.06 and w["word"].strip() == old]
        if not hit:
            sys.exit(f"fixes.json의 {t}초 '{old}'를 전사에서 찾지 못했습니다")
        hit[0]["word"] = new
    return ws


# ------------------------------------------------------------------ 한글 → 소리
_DIG = "영일이삼사오육칠팔구"
CHO = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "", "j", "jj", "ch", "k", "t", "p", "h"]
JUNG = ["a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae", "oe", "yo", "u", "wo", "we", "wi", "yu", "eu", "ui", "i"]
JONG = ["", "k", "k", "k", "n", "n", "n", "t", "l", "k", "m", "l", "l", "l", "p", "l", "m", "p", "p", "t", "t", "ng", "t", "t", "k", "t", "p", "t"]


def num_ko(n: int) -> str:
    if n == 0:
        return _DIG[0]
    if n >= 10000:
        hi, lo = divmod(n, 10000)
        return ("" if hi == 1 else num_ko(hi)) + "만" + (num_ko(lo) if lo else "")
    out = ""
    for unit, name in ((1000, "천"), (100, "백"), (10, "십")):
        d, n = divmod(n, unit)
        if d:
            out += ("" if d == 1 else _DIG[d]) + name
    return out + (_DIG[n] if n else "")


def spoken(s: str) -> str:
    return re.sub(r"[^가-힣]", "", re.sub(r"\d+", lambda m: num_ko(int(m.group())), s))


def shown(s: str) -> str:
    return re.sub(r"[^0-9가-힣]", "", s)


def roman(ch: str) -> str:
    c = ord(ch) - 0xAC00
    return CHO[c // 588] + JUNG[(c % 588) // 28] + JONG[c % 28]


@lru_cache(1)
def aligner():
    import torchaudio
    b = torchaudio.pipelines.MMS_FA  # 모델 사용 조건: CC-BY-NC 4.0 (비영리)
    return b.get_model().eval(), b.get_tokenizer(), b.get_aligner()


def force_align(x16: np.ndarray, ws: list[str]):
    """단어(한글) 목록 → 단어마다 [(글자, 시작, 끝)]"""
    import torch
    m, tok, al = aligner()
    with torch.inference_mode():
        em, _ = m(torch.from_numpy(x16)[None])
    r = len(x16) / 16000 / em.shape[1]
    rom = [[roman(c) for c in w] for w in ws]
    out = []
    for w, rs, sp in zip(ws, rom, al(em[0], tok(["".join(q) for q in rom]))):
        k, row = 0, []
        for ch, q in zip(w, rs):
            seg = sp[k:k + len(q)]
            k += len(q)
            row.append((ch, seg[0].start * r, seg[-1].end * r))
        out.append(row)
    return out


# ------------------------------------------------------------------ 편 설정
class Short:
    def __init__(self, path):
        d = load_json(path)
        self.d, self.id = d, Path(path).stem
        if not re.fullmatch(r"[A-Za-z0-9_-]+", self.id):
            sys.exit("설정 파일 이름은 영문·숫자로 해 주세요 (예: s1.json)")
        self.cuts = [tuple(c) for c in d["cuts"]]
        self.drops = [tuple(c) for c in d.get("drops", [])]
        self.level = d.get("dereverb", "mid")
        self.align = d.get("align", "mms")
        if self.level not in DEREVERB:
            sys.exit(f"dereverb는 {list(DEREVERB)} 중 하나여야 합니다")
        if any(b <= a for a, b in self.cuts):
            sys.exit("cuts의 끝이 시작보다 빠릅니다")

    def base_t(self, src):
        acc = 0.0
        for a, b in self.cuts:
            if src < a:
                return acc
            if src <= b:
                return acc + src - a
            acc += b - a
        return acc

    def out_t(self, src):
        bt, acc = self.base_t(src), 0.0
        for a, b in self.segs:
            if bt < a:
                return acc
            if bt <= b:
                return acc + bt - a
            acc += b - a
        return acc

    def join(self, x):
        """원본에서 cuts만 이어 붙임 (이음매 페이드)"""
        out = []
        for a, b in self.cuts:
            s = x[round(a * SR):round(b * SR)].copy()
            n1, n2 = int(.04 * SR), int(.06 * SR)
            s[:n1] *= np.linspace(0, 1, n1)
            s[-n2:] *= np.linspace(1, 0, n2)
            out.append(s)
        return np.concatenate(out)

    def tighten(self, x):
        """긴 침묵과 drops를 뺀 구간 목록 self.segs (프레임 단위)"""
        hop = SR // 100
        n = len(x) // hop
        db = 20 * np.log10(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-12))
        db = np.convolve(db, np.ones(3) / 3, mode="same")
        lo, hi = np.percentile(db, 10), np.percentile(db, 90)
        silent, removed, i = db < lo + 0.22 * (hi - lo), np.zeros(n, bool), 0
        while i < n:
            j = i
            while j < n and silent[j] == silent[i]:
                j += 1
            if silent[i] and (j - i) / 100 >= SIL_MIN:
                k = int(SIL_KEEP * 100)
                a, b = i + (k if i else 0), j - (k if j < n else 0)
                if b > a:
                    removed[a:b] = True
            i = j
        for a, b in self.drops:
            removed[int(self.base_t(a) * 100):math.ceil(self.base_t(b) * 100)] = True
        self.segs, i = [], 0
        while i < n:
            j = i
            while j < n and removed[j] == removed[i]:
                j += 1
            a, b = round(i / 100 * FPS) / FPS, round(j / 100 * FPS) / FPS
            if not removed[i] and b - a >= 2 / FPS:
                self.segs.append((a, b))
            i = j

    def splice(self, x):
        fade = int(.004 * SR)
        ramp, out = np.linspace(0, 1, fade), []
        for a, b in self.segs:
            s = x[round(a * SR):round(b * SR)].copy()
            if len(s) > 2 * fade:
                s[:fade] *= ramp
                s[-fade:] *= ramp[::-1]
            out.append(s)
        return np.concatenate(out)

    def kept_words(self):
        """남긴 소리와 40% 이상(또는 0.08초 이상) 겹치는 전사 단어"""
        res = []
        for w in words():
            a, b = w["start"], w["end"]
            if b - a <= 0.001 or not spoken(w["word"]) or any(p <= (a + b) / 2 <= q for p, q in self.drops):
                continue
            keep = 0.0
            for c0, c1 in self.cuts:
                lo, hi = max(a, c0), min(b, c1)
                if hi > lo:
                    b0, b1 = self.base_t(lo), self.base_t(hi)
                    keep += sum(max(0.0, min(b1, s1) - max(b0, s0)) for s0, s1 in self.segs)
            if keep >= min(0.08, 0.4 * (b - a)):
                res.append((spoken(w["word"]), a, b))
        return res


def parse(markup: str):
    """'앞줄 / ^*붉게 크게*' → 줄 목록.  / 줄바꿈,  ^ 큰 줄,  *…* 붉은 강조"""
    lines, red = [{"mult": 1.0, "toks": []}], False
    for raw in markup.split():
        if raw == "/":
            lines.append({"mult": 1.0, "toks": []})
            continue
        if raw[0] == "^" and not lines[-1]["toks"]:
            lines[-1]["mult"], raw = 1.35, raw[1:]
        glue = False
        for i, part in enumerate(raw.split("*")):
            if i:
                red = not red
            if part:
                lines[-1]["toks"].append({"text": part, "style": "y" if red else "", "glue": glue})
                glue = True
    if red:
        sys.exit(f"* 표시가 짝이 맞지 않습니다: {markup}")
    return [ln for ln in lines if ln["toks"]]


# ------------------------------------------------------------------ 울림 줄이기
N, H = 1536, 384
WIN = np.sqrt(np.hanning(N + 1)[:N])


def stft(x):
    x = np.concatenate([np.zeros(N), x, np.zeros(2 * N)])
    return np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, N)[::H] * WIN, axis=1)


def istft(X, length):
    fr = np.fft.irfft(X, N, axis=1) * WIN
    out = np.zeros(H * (len(X) - 1) + N)
    w = np.zeros_like(out)
    for i, f in enumerate(fr):
        out[i * H:i * H + N] += f
        w[i * H:i * H + N] += WIN ** 2
    return (out / np.maximum(w, 1e-6))[N:N + length]


def env_db(x, hop=240):
    n = len(x) // hop
    return 10 * np.log10((x[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-12)


def reverb_time(x):
    """말이 끊긴 자리들의 평균 감쇠에서 울림 시간(T60)을 어림한다"""
    e = env_db(x)
    idx = np.where(e > np.percentile(e, 90) - 14)[0]
    c = [e[i:i + 64] - e[max(0, i - 6):i + 1].max() for i, j in zip(idx[:-1], idx[1:]) if 70 <= j - i and i + 64 < len(e)]
    if len(c) < 3:
        return None
    m = np.median(np.array(c), 0)
    ok = np.arange(64)[(m < -8) & (m > -38)]
    s = np.polyfit(ok * 0.005, m[ok], 1)[0] if len(ok) > 4 else -100
    return min(0.9, -60 / s) if s < -20 else 0.9


def dereverb(x, level):
    """1) WPE로 늦게 돌아온 울림을 예측해 빼고  2) 남은 울림을 정한 한도(dB)까지만 낮춘다. 길이와 위치는 그대로."""
    if DEREVERB[level] is None:
        return x
    floor_db, over = DEREVERB[level]
    t60 = reverb_time(x)
    if t60 is None:
        print("  말 사이 쉼이 적어 울림을 재지 못했습니다 → 울림 줄이기를 건너뜁니다")
        return x
    from nara_wpe.utils import istft as ni, stft as ns
    from nara_wpe.wpe import wpe
    Z = wpe(ns(x, size=1024, shift=256).T[:, None, :], taps=30, delay=4, iterations=3, statistics_mode="full")
    w = ni(Z[:, 0].T, size=1024, shift=256)[:len(x)]
    w = np.pad(w, (0, len(x) - len(w)))
    X, P = stft(w), np.abs(stft(x)) ** 2
    for i in range(1, len(P)):
        P[i] = 0.45 * P[i - 1] + 0.55 * P[i]
    a, delay = np.exp(-2 * 6.908 * H / SR / t60), 5
    late = np.zeros_like(P)
    for i in range(delay, len(P)):
        late[i] = np.maximum(a * late[i - 1], 0.35 * a ** delay * P[i - delay])
    G = np.maximum(np.sqrt(np.clip(1 - over * late / np.maximum(np.abs(X) ** 2, 1e-16), 0, 1)), 10 ** (floor_db / 20))
    ker = np.hanning(9)[1:-1]
    ker /= ker.sum()
    G = np.apply_along_axis(lambda r: np.convolve(np.pad(r, 3, "edge"), ker, "valid"), 1, G)
    for i in range(1, len(G)):  # 말 시작은 빠르게, 말끝은 천천히
        G[i] = np.where(G[i] > G[i - 1], 0.25 * G[i - 1] + 0.75 * G[i], 0.7 * G[i - 1] + 0.3 * G[i])
    y = istft(X * G, len(x))
    print(f"  울림 줄이기 {level}: 추정 울림 시간 {t60:.2f}초")
    return y * 10 ** ((np.percentile(env_db(x), 90) - np.percentile(env_db(y), 90)) / 20)


def loudness(path):
    log = run(["ffmpeg", "-hide_banner", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True).stderr.decode("utf-8", "replace")
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", log)[-1])


def mix(voice: Path, dur: float, bgm, out: Path):
    """목소리와 음악을 섞은 뒤 전체 음량을 재서 목표(LUFS)로 맞춘다"""
    tmp = out.with_name(out.stem + "_pre.wav")
    premix(voice, dur, bgm, tmp)
    gain = LUFS - loudness(tmp)[0]
    ff("-i", tmp, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.89:level=disabled", "-ar", SR, "-c:a", "pcm_s16le", out)
    print("  음량 {:.1f} LUFS, 최고 {:.1f} dB".format(*loudness(out)))


def premix(voice: Path, dur: float, bgm, out: Path):
    """목소리를 고르게 하고, 배경음악은 말할 때 자동으로 낮춘다"""
    end = f"afade=t=out:st={dur - 0.4:.2f}:d=0.4,aresample={SR}[a]"
    ln = "aformat=channel_layouts=stereo,loudnorm=I=-15:TP=-2:LRA=9,aresample=48000"
    if not bgm:
        ff("-i", voice, "-filter_complex", f"[0:a]{ln},{end}", "-map", "[a]", "-t", f"{dur:.3f}", "-c:a", "pcm_s24le", out)
        return
    bgm = ROOT / bgm
    if not bgm.exists():
        sys.exit(f"배경음악 파일이 없습니다: {bgm}  (없이 하려면 설정에서 bgm을 빈칸으로)")
    fc = (f"[0:a]{ln},asplit=2[v1][v2];"
          f"[1:a]atrim=0:{dur + 1:.2f},asetpts=PTS-STARTPTS,aresample={SR},afade=t=in:d=1.2,afade=t=out:st={dur - 1.6:.2f}:d=1.6[m];"
          f"[m][v1]sidechaincompress=threshold=0.04:ratio=5:attack=30:release=450:makeup=1[md];"
          f"[v2][md]amix=inputs=2:normalize=0:duration=first,{end}")
    ff("-i", voice, "-stream_loop", -1, "-i", bgm, "-filter_complex", fc, "-map", "[a]", "-t", f"{dur:.3f}", "-c:a", "pcm_s24le", out)


# ------------------------------------------------------------------ 만들기
def onsets(x, ratio):
    """조용하다가 소리가 시작되는 시각들"""
    hop = SR // 100
    n = len(x) // hop
    db = 20 * np.log10(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-9)
    lo, hi = np.percentile(db, 10), np.percentile(db, 90)
    on, below = [], 0
    for i in range(n):
        if db[i] < lo + ratio * (hi - lo):
            below += 1
        else:
            if below >= 8:
                on.append(i / 100)
            below = 0
    return on


def build(a):
    s = Short(a.spec)
    WORK.mkdir(exist_ok=True)
    src = pcm(WORK / "audio.wav").astype(float)
    if s.cuts[-1][1] > len(src) / SR + 0.05:
        sys.exit(f"cuts가 원본 길이({len(src) / SR:.1f}초)를 넘습니다")
    base = s.join(src)
    s.tighten(base)  # 컷 위치는 항상 처리 전 소리로 계산
    wet = src.copy()
    if DEREVERB[s.level]:
        spans = []  # 컷 앞뒤 20초를 넉넉히 넣어 처리하고, 가까운 컷은 한 덩어리로
        for c0, c1 in s.cuts:
            lo, hi = max(0, c0 - 20), min(len(src) / SR, c1 + 20)
            if spans and lo <= spans[-1][1]:
                spans[-1][1] = max(hi, spans[-1][1])
            else:
                spans.append([lo, hi])
        for lo, hi in spans:
            i, j = int(lo * SR), int(hi * SR)
            wet[i:j] = dereverb(src[i:j], s.level)
    tail = np.zeros(int(TAIL * SR))
    dry = np.concatenate([s.splice(base), tail])
    voice = np.concatenate([s.splice(s.join(wet)), tail])
    dur = len(dry) / SR
    write_wav(WORK / f"{s.id}_voice_raw.wav", dry)
    write_wav(WORK / f"{s.id}_voice.wav", voice)
    mix(WORK / f"{s.id}_voice.wav", dur, s.d.get("bgm"), WORK / f"{s.id}_mix.wav")

    # 글자마다 말한 시각
    kept = s.kept_words()
    if not kept:
        sys.exit("cuts 안에 전사된 말이 없습니다")
    if s.align == "mms":
        syl = [c for w in force_align(resample16(dry), [w for w, _, _ in kept]) for c in w]
        raw = run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", SR, "-ac", 1, "-i", "-", "-af", "highpass=f=80,lowpass=f=1000", "-f", "f32le", "-"],
                  input=dry.astype(np.float32).tobytes(), capture_output=True).stdout
        ons = onsets(np.frombuffer(raw, np.float32), 0.35)
        for i, (c, t0, t1) in enumerate(syl):  # 쉼 뒤 첫 글자는 실제 소리 시작에 맞춘다
            prev = syl[i - 1][1] if i else -1
            if t0 - prev > 0.28:
                cand = [o for o in ons if prev + 0.16 < o <= t0 + 0.15 and t0 - o <= 0.5]
                if cand:
                    syl[i] = (c, min(cand, key=lambda o: abs(o - t0)), t1)
    else:  # 전사 단어 시각을 글자 수로 나눔 (덜 정확)
        syl = [(ch, s.out_t(p + (q - p) * i / len(w)), 0) for w, p, q in kept for i, ch in enumerate(w)]

    phrases = [{"lines": parse(p)} for p in s.d["phrases"]]
    chars, owner = [], []
    for pi, p in enumerate(phrases):
        for ch in shown("".join(t["text"] for ln in p["lines"] for t in ln["toks"])):
            chars.append(spoken(ch) or ch)
            owner.append(pi)
    gt, used = [None] * len(chars), set()
    for blk in difflib.SequenceMatcher(None, chars, [c for c, _, _ in syl], autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            gt[blk.a + k] = syl[blk.b + k][1]
            used.add(blk.b + k)
    known = [i for i, x in enumerate(gt) if x is not None]
    if not known:
        sys.exit("자막과 전사가 하나도 맞지 않습니다. phrases와 cuts를 확인하세요")
    miss = "".join(c for c, x in zip(chars, gt) if x is None)
    print(f"  자막 글자와 말 맞춤: {len(known)}/{len(gt)}" + (f"  못 맞춘 글자: {miss}" if miss else ""))
    unsaid = "".join(c for j, (c, _, _) in enumerate(syl) if j not in used)
    if unsaid:
        print(f"  들리지만 자막에 없는 말: {unsaid}")
    for i in range(len(gt)):
        if gt[i] is None:
            lo = [k for k in known if k < i]
            hi = [k for k in known if k > i]
            lo = [k for k in lo if owner[k] == owner[i]] or lo
            hi = [k for k in hi if owner[k] == owner[i]] or hi
            if lo and hi:
                gt[i] = gt[lo[-1]] + (gt[hi[0]] - gt[lo[-1]]) * (i - lo[-1]) / (hi[0] - lo[-1])
            else:
                gt[i] = gt[lo[-1]] + 0.09 * (i - lo[-1]) if lo else max(0.0, gt[hi[0]] - 0.09 * (hi[0] - i))
    gt = list(np.maximum.accumulate(gt))

    k, events = 0, []
    for p in phrases:
        for ln in p["lines"]:
            for t in ln["toks"]:
                n = len(shown(t["text"]))
                t["ct"] = [round(float(x), 3) for x in gt[k:k + n]] or [round(float(gt[max(0, k - 1)]), 3)]
                k += n
                events.append(t["ct"][0])
            text = "".join(("" if i == 0 or t["glue"] else " ") + t["text"] for i, t in enumerate(ln["toks"]))
            if len(text) > 14:
                print(f"  긴 줄({len(text)}자, 기준 12~14자): {text}")
        p["start"] = p["lines"][0]["toks"][0]["ct"][0]
    for i, p in enumerate(phrases):
        last = p["lines"][-1]["toks"][-1]["ct"][-1]
        p["end"] = round(min(phrases[i + 1]["start"], last + 1.8) if i + 1 < len(phrases) else dur, 3)
    motifs = []
    for m in s.d.get("motifs", []):
        pi, li, ti = (list(m["at"]) + [0, 0])[:3]
        try:
            t = phrases[pi]["lines"][li]["toks"][ti]["ct"][0]
        except IndexError:
            sys.exit(f"motifs의 위치 {m['at']}({m['kind']})에 해당하는 말이 없습니다")
        motifs.append({"kind": m["kind"], "t": t})
        events.append(t)
    ev = sorted({0.0, *events, dur - TAIL})
    for x, y in zip(ev, ev[1:]):
        if y - x > MAX_STILL:
            print(f"  {x:.1f}~{y:.1f}초: {y - x:.1f}초 동안 새 글자·그림 동작이 없습니다")
    save_json(WORK / f"{s.id}.json", {"data": {
        "id": s.id, "board": s.d["board"], "head": s.d.get("head", ""), "foot": s.d.get("foot", ""),
        "fps": FPS, "durationInFrames": round(dur * FPS), "phrases": phrases, "motifs": motifs}})
    print(f"{s.id}: {dur:.1f}초, 자막 {len(phrases)}묶음, 그림 동작 {len(motifs)}개 → work/{s.id}.json")


def cuts(a):
    """대충 적은 컷을 첫 단어·마지막 단어의 실제 소리 경계로 옮긴 값을 보여 준다"""
    s = Short(a.spec)
    x = pcm(WORK / "audio.wav", 16000)
    res = []
    for c0, c1 in s.cuts:
        lo, hi = max(0, c0 - 2), min(len(x) / 16000, c1 + 2)
        ws = [w for w in words() if w["start"] >= lo and w["end"] <= hi and w["end"] > w["start"] and spoken(w["word"])]
        inside = [i for i, w in enumerate(ws) if w["start"] >= c0 - 0.12 and w["end"] <= c1 + 0.12]
        if not inside:
            sys.exit(f"{c0}~{c1}초 안에 온전히 들어온 말이 없습니다")
        se = [(lo + r[0][1], lo + r[-1][2]) for r in force_align(x[int(lo * 16000):int(hi * 16000)], [spoken(w["word"]) for w in ws])]
        f, l = inside[0], inside[-1]
        na = max(se[f][0] - 0.10, se[f - 1][1] + 0.04 if f else 0)
        nb = min(se[l][1] + 0.16, se[l + 1][0] - 0.04 if l + 1 < len(se) else hi)
        res.append([round(na, 3), round(nb, 3)])
        print(f"  [{c0}, {c1}] → [{na:.3f}, {nb:.3f}]  첫 말 '{ws[f]['word'].strip()}', 끝 말 '{ws[l]['word'].strip()}'")
    print('이 값으로 바꾸고 귀로 확인하세요:  "cuts":', json.dumps(res))


# ------------------------------------------------------------------ 그림
def remotion(props: Path, out: Path, *extra):
    cli = RM / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
    if not cli.exists():
        sys.exit("Remotion이 설치되지 않았습니다. remotion 폴더에서 npm.cmd ci (맥은 npm ci)를 실행하세요")
    run(["node", cli, "render", "src/index.ts", "Short", out, f"--props={props}", "--log=error", *extra], cwd=RM)


def tile(video: Path, out: Path, every: float, width=216, cols=8):
    n = max(1, round(duration(video) / every))
    ff("-i", video, "-vf", f"fps=1/{every},scale={width}:-2,tile={cols}x{math.ceil(n / cols)}", "-frames:v", 1, "-update", 1, out)


def duration(v):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", v], capture_output=True, text=True).stdout)


def final(s: Short) -> Path:
    return OUT / f"{s.id}_{s.level}.mp4"


def built(s: Short) -> Path:
    p = WORK / f"{s.id}.json"
    if not p.exists():
        sys.exit("먼저 build를 실행하세요")
    return p


def preview(a):
    s = Short(a.spec)
    QA.mkdir(exist_ok=True)
    v = QA / f"preview_{s.id}.mp4"
    remotion(built(s), v, "--scale=0.5", "--crf=24", "--muted", f"--concurrency={a.concurrency}")
    tile(v, QA / f"preview_{s.id}.jpg", 1)
    print(f"미리보기: qa/{v.name}, 1초 간격 프레임 표: qa/preview_{s.id}.jpg")


def render(a):
    s = Short(a.spec)
    OUT.mkdir(exist_ok=True)
    v = WORK / f"{s.id}_video.mp4"
    if not a.sound_only:
        remotion(built(s), v, "--codec=h264", "--crf=16", "--muted", f"--concurrency={a.concurrency}")
    ff("-i", v, "-i", WORK / f"{s.id}_mix.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
       "-shortest", "-movflags", "+faststart", final(s))
    print(f"완성본: output/{final(s).name}")


def demo(a):
    OUT.mkdir(exist_ok=True)
    remotion(ROOT / "examples" / "demo.json", OUT / "demo.mp4", "--crf=20", "--muted", f"--concurrency={a.concurrency}")
    tile(OUT / "demo.mp4", OUT / "demo.jpg", 1)
    print("예시 영상(소리 없음): output/demo.mp4")


# ------------------------------------------------------------------ 검사
def qa(a):
    s = Short(a.spec)
    QA.mkdir(exist_ok=True)
    v, d = final(s), load_json(built(s))["data"]
    rep, bad = [f"# 자동 검사: {v.name}", ""], 0

    def row(ok, text):
        nonlocal bad
        bad += ok is False
        rep.append(f"- {'통과' if ok else '확인 필요' if ok is None else '고칠 것'}: {text}")

    err = subprocess.run(["ffmpeg", "-v", "error", "-i", str(v), "-f", "null", "-"], capture_output=True)
    row(err.returncode == 0 and not err.stderr, "전체 디코딩 오류 " + ("0" if not err.stderr else err.stderr.decode("utf-8", "replace")[:200]))
    st = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", v], capture_output=True).stdout)["streams"]
    vs, au = (next((q for q in st if q["codec_type"] == t), {}) for t in ("video", "audio"))
    row((vs.get("width"), vs.get("height"), vs.get("r_frame_rate"), au.get("codec_name")) == (1080, 1920, "30/1", "aac"),
        f"화면 {vs.get('width')}x{vs.get('height')}, {vs.get('r_frame_rate')} fps, 소리 {au.get('codec_name')}")
    dd = abs(float(vs.get("duration", 0)) - float(au.get("duration", 0)))
    row(dd < 0.1, f"길이 {duration(v):.1f}초, 화면과 소리 길이 차이 {dd:.3f}초")
    row(None if not 20 <= duration(v) <= 45 else True, "길이 기준 25~35초 안팎 (20~45초 밖이면 이유를 확인)")
    lufs, peak = loudness(v)
    row(-17 <= lufs <= -15, f"음량 {lufs} LUFS (기준 -17 ~ -15)")
    row(peak <= -0.5, f"최고 음량 {peak} dBTP (기준 -0.5 이하)")

    show = sorted({math.floor(c * FPS) / FPS for p in d["phrases"] for ln in p["lines"] for t in ln["toks"] for c in t["ct"]})
    on = [o for o in onsets(pcm(WORK / f"{s.id}_voice_raw.wav"), 0.30) if o < d["durationInFrames"] / FPS - TAIL]
    e = [(o, min(show, key=lambda x: abs(x - o)) - o) for o in on]
    near = np.abs([x for _, x in e if abs(x) < 0.5]) * 1000
    if len(near):
        row(np.median(near) <= 34, f"자막 싱크 중앙값 {np.median(near):.0f}ms, 잰 곳 {len(near)}곳 (기준 1프레임=34ms 이하)")
    else:
        row(None, "자막 싱크: 쉼 뒤에 말이 시작되는 곳을 찾지 못해 재지 못함 → 귀로 확인")
    out = [f"{o:.2f}초({x:+.2f})" for o, x in e if abs(x) > 0.067]
    if e:
        row(None if out else True, "2프레임 넘게 어긋나게 측정된 곳: " + (", ".join(out) + " → 숨소리일 수 있으니 귀로 확인" if out else "없음"))

    raw = run(["ffmpeg", "-v", "error", "-i", v, "-vf", "scale=135:240,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 240, 135)
    best = cur = end = 0
    for i in range(1, len(fr)):
        cur = cur + 1 if np.abs(fr[i].astype(np.int16) - fr[i - 1]).mean() < 0.35 else 0
        if cur > best:
            best, end = cur, i
    still = best / FPS
    row(True if still <= MAX_STILL else None if still < 4 else False, f"가장 오래 멈춘 화면 {still:.1f}초 ({(end - best) / FPS:.1f}초부터, 목표 2.6초 이하, 4초 이상은 불합격)")

    want = shown("".join(t["text"] for p in d["phrases"] for ln in p["lines"] for t in ln["toks"]))
    if not a.no_asr:
        heard = "".join(q["text"] for q in whisper(v, a.model, a.device, words=False))
        diff = [f"자막 '{want[i1:i2]}' ↔ 들림 '{shown(heard)[j1:j2]}'" for t, i1, i2, j1, j2 in
                difflib.SequenceMatcher(None, want, shown(heard), autojunk=False).get_opcodes() if t != "equal"]
        row(None if diff else True, "완성본을 다시 받아쓴 결과와 자막 비교: " + ("; ".join(diff) + " → 해당 부분을 귀로 확인" if diff else "같음"))
    tile(v, QA / f"frames_{s.id}.jpg", 2)
    rep += ["", f"2초 간격 프레임 표: qa/frames_{s.id}.jpg (겹침·빈 화면·잘림은 눈으로 확인)",
            "자동 검사는 사람이 처음부터 끝까지 소리와 함께 보는 검수를 대신하지 않습니다."]
    (QA / f"qa_{s.id}.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep))
    sys.exit(1 if bad else 0)


def sheet(a):
    QA.mkdir(exist_ok=True)
    cols = math.ceil(max(duration(a.ref), duration(a.new)) / 2)
    f = f"fps=1/2,scale=216:384,tile={cols}x1"
    ff("-i", a.ref, "-i", a.new, "-filter_complex", f"[0:v]{f}[a];[1:v]{f}[b];[a][b]vstack", "-frames:v", 1, "-update", 1, QA / "compare.jpg")
    print("qa/compare.jpg (위: 기준 영상, 아래: 새 영상, 2초 간격)")


def check(a):
    ok = True
    for name, cmd in (("ffmpeg", ["ffmpeg", "-version"]), ("ffprobe", ["ffprobe", "-version"]), ("Node.js", ["node", "--version"])):
        if shutil.which(cmd[0]):
            print("있음 ", name, run(cmd, capture_output=True).stdout.decode("utf-8", "replace").split("\n")[0][:60])
        else:
            ok = False
            print("없음 ", name)
    for mod in ("faster_whisper", "torch", "torchaudio", "nara_wpe.utils"):
        try:
            __import__(mod)
            print("있음 ", mod)
        except Exception as e:  # 윈도우에서 VC++ 런타임이 없으면 OSError가 난다
            ok = False
            print("문제 ", mod, "-", str(e)[:200])
    r = (RM / "node_modules" / "@remotion" / "cli").exists()
    print("있음 " if r else "없음 ", "Remotion" + ("" if r else " → remotion 폴더에서 npm.cmd ci"))
    print(f"남은 디스크 {shutil.disk_usage(ROOT).free / 1e9:.0f}GB (10GB 이상 권장)")
    if not str(ROOT).isascii():
        print("알림  폴더 경로에 한글이 있습니다. 문제가 생기면 C:\\shorts 처럼 영문 경로로 옮기세요")
    sys.exit(0 if ok and r else 1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("check", check), ("demo", demo), ("transcribe", transcribe), ("cuts", cuts), ("build", build), ("preview", preview), ("render", render), ("qa", qa), ("sheet", sheet)):
        q = sub.add_parser(name)
        q.set_defaults(fn=fn)
        if name == "transcribe":
            q.add_argument("input")
        elif name == "sheet":
            q.add_argument("ref")
            q.add_argument("new")
        elif name not in ("check", "demo"):
            q.add_argument("spec")
        if name in ("transcribe", "qa"):
            q.add_argument("--model", default="large-v3-turbo", help="느린 PC는 small (정확도가 떨어짐)")
            q.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
        if name in ("demo", "preview", "render"):
            q.add_argument("--concurrency", default="50%", help="메모리가 모자라면 1")
        if name == "render":
            q.add_argument("--sound-only", action="store_true", help="그림은 그대로 두고 소리만 다시 합친다")
        if name == "qa":
            q.add_argument("--no-asr", action="store_true")
    a = p.parse_args()
    try:
        a.fn(a)
    except subprocess.CalledProcessError as e:
        err = e.stderr.decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        sys.exit(f"명령 실패: {' '.join(map(str, e.cmd))[:300]}\n{err[-1500:]}")
    except FileNotFoundError as e:
        sys.exit(f"프로그램이나 파일을 찾지 못했습니다: {e}\nffmpeg·node를 방금 설치했다면 터미널을 새로 여세요.")


if __name__ == "__main__":
    main()
