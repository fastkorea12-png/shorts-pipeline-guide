/** 밝은 종이, 먹선 손그림, 붉은 강조 하나, 줄 단위 자막. 그림판은 편마다 boards/에 새로 그린다. */
import React from "react";
import { AbsoluteFill, interpolate } from "remotion";
import { BOARDS } from "./boards";
import { INK, OUT, PAPER, RED, RED_SOFT, SOFT, clamp, ease, useClock, type Clock, type M } from "./draw";
import { FONT } from "./fonts";
import type { Line, ShortData } from "./types";

/* ------------------------------------------------------------------ captions */

const lineText = (l: Line) => l.toks.map((t, i) => (i > 0 && !t.glue ? " " : "") + t.text).join("");
const emWidth = (s: string) => Array.from(s).reduce((w, ch) => w + (ch === " " ? 0.28 : /[가-힣]/.test(ch) ? 0.9 : 0.55), 0);

const CapLine: React.FC<{ l: Line; c: Clock; size: number }> = ({ l, c, size }) => {
  const t0 = l.toks[0].ct[0];
  const q = ease(c, t0 - 0.04, 0.42);
  return (
    <div style={{ overflow: "hidden", paddingBottom: "0.08em", marginBottom: "-0.02em" }}>
      <div
        style={{
          fontFamily: FONT,
          fontWeight: 800,
          fontSize: size,
          lineHeight: 1.22,
          letterSpacing: "-0.035em",
          whiteSpace: "pre",
          textAlign: "center",
          color: INK,
          translate: `0 ${interpolate(q, [0, 1], [100, 0], clamp)}%`,
        }}
      >
        {l.toks.map((t, ti) => {
          const hq = t.style ? ease(c, t.ct[0], 0.5) : 0;
          return (
            <React.Fragment key={ti}>
              {ti > 0 && !t.glue ? " " : ""}
              <span
                style={
                  t.style
                    ? {
                        color: RED,
                        backgroundImage: `linear-gradient(${RED_SOFT}, ${RED_SOFT})`,
                        backgroundRepeat: "no-repeat",
                        backgroundPosition: "0 86%",
                        backgroundSize: `${hq * 100}% 36%`,
                      }
                    : undefined
                }
              >
                {t.text}
              </span>
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ composition */

export type Props = { data: ShortData };

export const Motion: React.FC<Props> = ({ data }) => {
  const c = useClock();
  const now = c.now;
  const total = data.durationInFrames / data.fps;
  const m: M = {};
  for (const x of data.motifs) m[x.kind] = x.t;
  if (data.motifs.length) m[data.motifs[0].kind] = -0.2; // first stroke on frame 1

  let idx = -1;
  data.phrases.forEach((p, i) => {
    if (now >= p.start - 0.05) idx = i;
  });
  const ph = idx >= 0 && now < data.phrases[idx].end ? data.phrases[idx] : null;
  const last = data.phrases.length - 1;
  const exit = ph && idx !== last ? interpolate(now, [ph.end - 0.2, ph.end], [0, 1], clamp) : 0;
  const outro = interpolate(now, [total - 1.2, total], [1, 0], { ...clamp, easing: SOFT });
  if (!BOARDS[data.board]) throw new Error(`그림판 ${data.board}이(가) boards/index.ts에 없습니다`);
  const Board = BOARDS[data.board];
  const boil = Math.floor(c.f / 4) % 4; // hand-drawn line boil, 7.5 fps
  const size = (l: Line) => {
    const fill = 950 / Math.max(1, emWidth(lineText(l)));
    const want = idx === 0 ? (l.mult > 1 ? 112 : 84) : l.mult > 1 ? 100 : 72;
    return Math.min(want, fill);
  };

  return (
    <AbsoluteFill style={{ background: "#0d0c0b" }}>
      <AbsoluteFill style={{ opacity: outro, background: PAPER }}>
        {/* paper grain + vignette */}
        <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
          <filter id="grain">
            <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves={2} seed={3} />
            <feColorMatrix values="0 0 0 0 0.35  0 0 0 0 0.3  0 0 0 0 0.25  0 0 0 0.09 0" />
          </filter>
          <rect width={1080} height={1920} filter="url(#grain)" />
        </svg>
        <AbsoluteFill style={{ boxShadow: "inset 0 0 220px rgba(80,60,40,0.22)" }} />

        {/* running head */}
        <div style={{ position: "absolute", top: 110, left: 0, right: 0, textAlign: "center", fontFamily: FONT, fontWeight: 700, fontSize: 28, letterSpacing: "0.2em", color: "rgba(29,27,24,0.55)" }}>
          {data.head}
        </div>

        {/* illustration stage */}
        <svg
          viewBox="0 0 1080 920"
          width={1080}
          height={920}
          style={{ position: "absolute", top: 170, left: 0, scale: interpolate(now, [0, 0.9, total], [1.18, 1, 1.05], { ...clamp, easing: OUT }) }}
        >
          <defs>
            <filter id="boil" filterUnits="userSpaceOnUse" x={-60} y={-60} width={1200} height={1040}>
              <feTurbulence type="fractalNoise" baseFrequency="0.018" numOctaves={2} seed={boil + 1} />
              <feDisplacementMap in="SourceGraphic" scale={5} />
            </filter>
            <radialGradient id="glow">
              <stop offset="0%" stopColor="#F6B777" stopOpacity={0.75} />
              <stop offset="55%" stopColor="#F6C99A" stopOpacity={0.25} />
              <stop offset="100%" stopColor="#F6C99A" stopOpacity={0} />
            </radialGradient>
          </defs>
          <g filter="url(#boil)"><Board c={c} m={m} /></g>
        </svg>

        {/* captions */}
        {ph ? (
          <div
            key={idx}
            style={{
              position: "absolute",
              left: 50,
              right: 50,
              top: 1330,
              translate: `0 calc(-50% - ${exit * 40}px)`,
              opacity: 1 - exit,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
            }}
          >
            {ph.lines.map((l, i) => (
              <CapLine key={i} l={l} c={c} size={size(l)} />
            ))}
          </div>
        ) : null}

        <div style={{ position: "absolute", bottom: 110, left: 0, right: 0, textAlign: "center", fontFamily: FONT }}>
          <div style={{ width: 60, height: 4, background: RED, margin: "0 auto 18px" }} />
          <div style={{ fontWeight: 900, fontSize: 40, color: INK, letterSpacing: "0.08em" }}>{data.foot}</div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
