/** 손그림 도구: 스스로 그려지는 선(Ink), 튀어나오는 묶음(Pop), 글자(Label), 시간 함수(at·gone·plus) */
import React from "react";
import { Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT } from "./fonts";

export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
export const OUT = Easing.bezier(0.16, 1, 0.3, 1);
export const SOFT = Easing.bezier(0.33, 0, 0.2, 1);

export const PAPER = "#F3EDE2";
export const INK = "#1D1B18";
export const RED = "#D8461E";
export const RED_SOFT = "rgba(216,70,30,0.16)";

/** 지금 시각(now)과, 어떤 말이 나온 시각 t부터 d초 동안의 진행도(prog 0~1) */
export const useClock = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const since = (t: number) => (f - Math.floor(t * fps)) / fps;
  const prog = (t: number, d: number) => Math.min(1, Math.max(0, (since(t) + 1 / fps) / d));
  return { f, fps, now: f / fps, since, prog };
};

export type Clock = ReturnType<typeof useClock>;
export type M = Record<string, number>;

/* ------------------------------------------------------------------ drawing primitives */

export const ease = (c: Clock, t: number, d: number, e = OUT) => e(c.prog(t, d));
/** 0 before t, 1 after t+d, eased; returns `fallback` when the event is missing */
export const at = (c: Clock, t: number | undefined, d = 0.5, e = OUT) => (t === undefined ? 0 : ease(c, t, d, e));

/** A stroke that draws itself from t over d seconds. */
export const Ink: React.FC<{ c: Clock; t?: number; d?: number; path: string; w?: number; color?: string; fill?: string; opacity?: number; cap?: "round" | "butt" }> = ({
  c,
  t,
  d = 0.6,
  path,
  w = 7,
  color = INK,
  fill = "none",
  opacity = 1,
  cap = "round",
}) => {
  const p = t === undefined ? 0 : ease(c, t, d, SOFT);
  if (p <= 0) return null;
  return (
    <path
      d={path}
      pathLength={1}
      fill={fill}
      fillOpacity={fill === "none" ? 0 : interpolate(p, [0.7, 1], [0, 1], clamp)}
      stroke={color}
      strokeWidth={w}
      strokeLinecap={cap}
      strokeLinejoin="round"
      strokeDasharray="1 1"
      strokeDashoffset={1 - p}
      opacity={opacity}
    />
  );
};

/** Pop-in group (scale from a point). */
export const Pop: React.FC<{ c: Clock; t?: number; x: number; y: number; d?: number; children: React.ReactNode; opacity?: number }> = ({ c, t, x, y, d = 0.45, children, opacity = 1 }) => {
  if (t === undefined) return null;
  const q = c.prog(t, d);
  if (q <= 0) return null;
  const s = Easing.bezier(0.34, 1.56, 0.64, 1)(q);
  return (
    <g transform={`translate(${x} ${y}) scale(${s}) translate(${-x} ${-y})`} opacity={Math.min(1, q * 3) * opacity}>
      {children}
    </g>
  );
};

export const arrowHead = (x: number, y: number, ang: number, s = 26) => {
  const a1 = ang + Math.PI * 0.82;
  const a2 = ang - Math.PI * 0.82;
  return `M${x + s * Math.cos(a1)} ${y + s * Math.sin(a1)} L${x} ${y} L${x + s * Math.cos(a2)} ${y + s * Math.sin(a2)}`;
};

export const plus = (t: number | undefined, d: number) => (t === undefined ? undefined : t + d);
/** 1 -> 0 fade starting at t */
export const gone = (c: Clock, t: number | undefined, d = 0.6) => 1 - at(c, t, d, SOFT);

export const Label: React.FC<{ c: Clock; t?: number; x: number; y: number; text: string; size?: number; color?: string; weight?: number; rot?: number }> = ({
  c,
  t,
  x,
  y,
  text,
  size = 40,
  color = INK,
  weight = 800,
  rot = 0,
}) => (
  <Pop c={c} t={t} x={x} y={y}>
    <text x={x} y={y} textAnchor="middle" dominantBaseline="middle" fontFamily={FONT} fontWeight={weight} fontSize={size} fill={color} transform={rot ? `rotate(${rot} ${x} ${y})` : undefined}>
      {text}
    </text>
  </Pop>
);
