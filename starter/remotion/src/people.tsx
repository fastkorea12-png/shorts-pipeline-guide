/** 사람과 공용 소품 (먹선, 원점 = 발밑, 키 약 306) */
import React from "react";
import { interpolate } from "remotion";
import { INK, Ink, RED, SOFT, clamp, type Clock } from "./draw";

export const CREAM = "#FBF8F2";
export const HEART = "M0 110 C -150 20 -140 -110 -60 -110 C -20 -110 0 -80 0 -55 C 0 -80 20 -110 60 -110 C 140 -110 150 20 0 110 Z";
export const lerp = (a: number, b: number, q: number) => a + (b - a) * q;
export const kf = (now: number, ts: number[], vs: number[], easing = SOFT) => interpolate(now, ts, vs, { ...clamp, easing });
export const Show: React.FC<{ o: number; children: React.ReactNode; tf?: string }> = ({ o, children, tf }) => (o <= 0.004 ? null : <g opacity={o} transform={tf}>{children}</g>);

export type Hair = "short" | "bob" | "bun" | "curly" | "old";
export type Mood = "smile" | "flat" | "sad";

const Head: React.FC<{ c: Clock; t0: number; hair: Hair; mood: Mood; tilt?: number }> = ({ c, t0, hair, mood, tilt = 0 }) => (
  <g transform={`rotate(${tilt} 0 34)`}>
    <Ink c={c} t={t0} d={0.35} path="M38 0 A38 38 0 1 1 -38 0 A38 38 0 1 1 38 0 Z" w={7} fill={CREAM} />
    {hair === "short" ? <Ink c={c} t={t0 + 0.2} d={0.25} path="M-37 6 Q-44 -44 4 -42 Q36 -40 35 -16 Q14 -14 -4 -20 Q-20 -14 -24 8 Q-30 14 -37 6 Z" w={5} fill={INK} /> : null}
    {hair === "bob" ? <Ink c={c} t={t0 + 0.2} d={0.25} path="M-30 36 Q-52 20 -44 -14 Q-34 -46 6 -44 Q36 -40 34 -18 Q12 -22 -8 -18 Q-20 0 -14 34 Q-22 40 -30 36 Z" w={5} fill={INK} /> : null}
    {hair === "bun" ? (
      <>
        <Ink c={c} t={t0 + 0.2} d={0.25} path="M-37 6 Q-46 -44 4 -42 Q34 -40 33 -20 Q8 -24 -12 -8 Q-26 2 -30 14 Z" w={5} fill={INK} />
        <Ink c={c} t={t0 + 0.25} d={0.2} path="M-22 -46 A17 17 0 1 1 -54 -34 A17 17 0 1 1 -22 -46 Z" w={5} fill={INK} />
      </>
    ) : null}
    {hair === "curly" ? <Ink c={c} t={t0 + 0.2} d={0.3} path="M-38 10 q-16 -14 -2 -26 q-8 -20 14 -22 q4 -18 24 -10 q16 -12 26 4 q20 2 12 22 q-14 6 -26 0 q-12 8 -24 2 q-6 14 -12 30 Z" w={5} fill={INK} /> : null}
    {hair === "old" ? (
      <>
        <Ink c={c} t={t0 + 0.2} d={0.25} path="M-37 10 Q-46 -20 -26 -30 Q-20 -6 -28 14 Z" w={5} fill="#CFC7B8" />
        <Ink c={c} t={t0 + 0.3} d={0.2} path="M6 -4 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 M6 -4 L-24 -6" w={4} />
      </>
    ) : null}
    <Ink c={c} t={t0 + 0.3} d={0.1} path="M17 -4 l0 5" w={7} />
    <Ink c={c} t={t0 + 0.32} d={0.12} path={mood === "smile" ? "M10 15 Q19 23 27 14" : mood === "flat" ? "M12 18 L26 18" : "M11 21 Q19 13 27 20"} w={4} />
  </g>
);

export type P = {
  c: Clock; t0: number; x: number; y: number; s?: number; flip?: boolean; hair?: Hair; mood?: Mood;
  /** hands in local coordinates */
  near?: [number, number]; far?: [number, number]; lean?: number; tilt?: number; step?: number; stride?: number; dark?: boolean; o?: number;
};

export const Person: React.FC<P> = ({ c, t0, x, y, s = 1, flip, hair = "short", mood = "smile", near = [34, -118], far = [-30, -116], lean = 0, tilt = 0, step = 0, stride = 0, dark, o = 1 }) => {
  if (c.now < t0 || o <= 0) return null;
  const k = Math.sin(step) * stride;
  const bob = Math.abs(Math.cos(step)) * 5 * stride;
  const arm = ([hx, hy]: [number, number], sx: number) => `M${sx} -196 Q${(sx + hx) / 2 + (hy > -170 ? -10 : 14)} ${(hy - 196) / 2 + (hy > -170 ? 12 : 26)} ${hx} ${hy}`;
  return (
    <g transform={`translate(${x} ${y - bob}) scale(${flip ? -s : s} ${s}) rotate(${lean})`} opacity={o}>
      <Ink c={c} t={t0 + 0.2} d={0.3} path={arm(far, -8)} w={8} />
      <Ink c={c} t={t0 + 0.2} d={0.3} path={`M-10 -92 L${-12 - k * 26} ${-6 + Math.max(0, -k) * -16} l20 0`} w={7} />
      <Ink c={c} t={t0 + 0.25} d={0.3} path={`M12 -92 L${10 + k * 26} ${-6 + Math.max(0, k) * -16} l20 0`} w={7} />
      <Ink c={c} t={t0} d={0.4} path="M-20 -226 Q-48 -160 -54 -84 Q-4 -72 50 -84 Q44 -160 22 -226 Q0 -236 -20 -226 Z" w={7} fill={dark ? "#4A453D" : CREAM} />
      {dark ? null : <Ink c={c} t={t0 + 0.25} d={0.25} path="M8 -214 Q14 -150 12 -80 M-34 -122 L-12 -120 L-14 -100" w={4} opacity={0.5} />}
      <g transform="translate(0 -268)">
        <Head c={c} t0={t0 + 0.05} hair={hair} mood={mood} tilt={tilt} />
      </g>
      <Ink c={c} t={t0 + 0.25} d={0.3} path={arm(near, 6)} w={8} color={INK} />
    </g>
  );
};

/** hugging knees on the ground, height ~245; bow 0..1 = head sinking to the knees */
export const Sitting: React.FC<{ c: Clock; t0: number; x: number; y: number; s?: number; flip?: boolean; hair?: Hair; mood?: Mood; bow?: number; press?: number; o?: number }> = ({ c, t0, x, y, s = 1, flip, hair = "short", mood = "flat", bow = 0, press = 0, o = 1 }) => {
  if (c.now < t0 || o <= 0) return null;
  const br = 1 + 0.012 * Math.sin(c.now * 2.4); // breathing
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -s : s} ${s * (1 - press * 0.05)})`} opacity={o}>
      <Ink c={c} t={t0 + 0.2} d={0.35} path="M-14 -14 L56 -98 L76 -6 l26 0" w={8} />
      <g transform={`scale(1 ${br})`}>
        <Ink c={c} t={t0} d={0.45} path="M-70 0 Q-92 -110 -34 -164 Q2 -182 20 -150 Q34 -100 28 -56 Q18 0 0 0 Z" w={7} fill={CREAM} />
        <Ink c={c} t={t0 + 0.3} d={0.2} path="M-58 -40 Q-40 -34 -30 -40 M-44 -120 Q-34 -112 -22 -116" w={4} opacity={0.5} />
        <g transform={`translate(${lerp(2, 30, bow)} ${lerp(-206, -176, bow)})`}>
          <Head c={c} t0={t0 + 0.05} hair={hair} mood={mood} tilt={lerp(-4, 38, bow)} />
        </g>
        <Ink c={c} t={t0 + 0.3} d={0.3} path="M-6 -134 Q14 -72 68 -76" w={8} />
      </g>
    </g>
  );
};

/** red envelope with a heart seal, centre = origin, 130x88 */
export const Letter: React.FC<{ x: number; y: number; s?: number; rot?: number; open?: number }> = ({ x, y, s = 1, rot = 0, open = 0 }) => (
  <g transform={`translate(${x} ${y}) rotate(${rot}) scale(${s})`} stroke={RED} strokeLinejoin="round" strokeLinecap="round">
    {open > 0 ? <path d={`M-65 -44 L0 ${lerp(8, -92, open)} L65 -44 Z`} fill={CREAM} strokeWidth={7} /> : null}
    {open > 0 ? <g transform={`translate(0 ${lerp(0, -54, open)})`}><rect x={-48} y={-36} width={96} height={72} fill="#fff" strokeWidth={5} /><path d={HEART} transform="translate(0 -8) scale(0.19)" fill={RED} stroke="none" /></g> : null}
    <rect x={-65} y={-44} width={130} height={88} fill={CREAM} strokeWidth={7} />
    <path d={open > 0 ? "M-65 44 L-12 2 M65 44 L12 2 M-65 -40 L0 14 L65 -40" : "M-65 -40 L0 14 L65 -40"} fill="none" strokeWidth={6} />
    {open > 0 ? null : <path d={HEART} transform="translate(0 8) scale(0.16)" fill={RED} stroke="none" />}
  </g>
);

/** fades the drawing out toward the captions instead of cutting it at the stage edge */
export const SoftFloor: React.FC<{ id: string; children: React.ReactNode }> = ({ id, children }) => (
  <>
    <linearGradient id={`${id}g`} gradientUnits="userSpaceOnUse" x1={0} y1={845} x2={0} y2={915}><stop offset="0" stopColor="#fff" /><stop offset="1" stopColor="#000" /></linearGradient>
    <mask id={id} maskUnits="userSpaceOnUse" x={-60} y={-60} width={1200} height={1000}><rect x={-60} y={-60} width={1200} height={1000} fill={`url(#${id}g)`} /></mask>
    <g mask={`url(#${id})`}>{children}</g>
  </>
);

/** hand-drawn red cross-out */
export const Cross: React.FC<{ c: Clock; t?: number; x: number; y: number; r: number; w?: number }> = ({ c, t, x, y, r, w = 15 }) => (
  <>
    <Ink c={c} t={t} d={0.22} path={`M${x - r} ${y - r * 0.8} Q${x} ${y - 8} ${x + r} ${y + r * 0.8}`} w={w} color={RED} />
    <Ink c={c} t={t === undefined ? undefined : t + 0.16} d={0.22} path={`M${x + r} ${y - r * 0.8} Q${x + 8} ${y} ${x - r} ${y + r * 0.8}`} w={w} color={RED} />
  </>
);
