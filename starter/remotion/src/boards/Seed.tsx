/** 예시 그림판 「작은 씨앗」: 씨앗이 떨어짐 → 땅속에서 뿌리 → 사람이 물을 줌 → 싹이 나무가 되고 붉은 열매
 *  화면 좌표는 가로 1080 × 세로 920. m.이름 = 그 말이 나온 시각. 씨앗·뿌리·싹·나무는 같은 자리(X)에서 이어진다. */
import React from "react";
import { INK, Ink, Pop, RED, SOFT, at, gone, plus, type Clock, type M } from "../draw";
import { Person, lerp } from "../people";

const X = 640; // 씨앗이 자라는 자리
const G = 560; // 땅 높이
const FRUIT = [[-150, 235], [-70, 130], [50, 105], [140, 190], [10, 235], [-30, 325], [115, 300]];

export const Seed: React.FC<{ c: Clock; m: M }> = ({ c, m }) => {
  const now = c.now;
  const fall = at(c, m.fall, 0.55, (t) => t * t);
  const grow = at(c, m.sprout, 1.2, SOFT);
  const tree = at(c, m.tree, 1.0, SOFT);
  const sway = Math.sin(now * 1.6) * 1.2;
  const watering = m.water !== undefined && now > m.water + 0.7 && now < m.tree;
  return (
    <>
      <Ink c={c} t={-0.5} d={0.8} path={`M-30 ${G} Q260 ${G - 16} 520 ${G + 4} T1110 ${G - 4}`} w={10} />
      {[[90, 640], [260, 720], [420, 650], [860, 660], [980, 760], [180, 820], [900, 850]].map(([x, y], i) => (
        <Ink key={i} c={c} t={0.1 + i * 0.05} d={0.2} path={`M${x} ${y} l34 8 M${x + 10} ${y + 22} l20 5`} w={5} opacity={0.45} />
      ))}

      {/* 해 */}
      <Ink c={c} t={m.wait} d={0.6} path="M880 150 A62 62 0 1 1 756 150 A62 62 0 1 1 880 150 Z" w={8} opacity={gone(c, m.tree, 0.4)} />
      {Array.from({ length: 8 }, (_, i) => {
        const a = (i * Math.PI) / 4 + now * 0.25;
        return <Ink key={i} c={c} t={plus(m.wait, 0.3)} d={0.3} path={`M${818 + 84 * Math.cos(a)} ${150 + 84 * Math.sin(a)} L${818 + 112 * Math.cos(a)} ${150 + 112 * Math.sin(a)}`} w={7} opacity={gone(c, m.tree, 0.4)} />;
      })}

      {/* 씨앗: 첫 프레임부터 크게 보이고 땅속으로 들어간다 */}
      <g transform={`translate(${X} ${lerp(250 + Math.sin(now * 3) * 10, G + 85, fall)}) rotate(${lerp(-18, 24, fall)}) scale(${lerp(2.6, 1, fall)})`}>
        <Ink c={c} t={m.seed} d={0.4} path="M0 -34 Q34 -4 0 36 Q-34 -4 0 -34 Z" w={5} fill={INK} />
      </g>
      <Ink c={c} t={plus(m.fall, 0.45)} d={0.3} path={`M${X - 46} ${G - 14} l-26 -26 M${X + 46} ${G - 14} l26 -26 M${X} ${G - 24} l0 -34`} w={7} opacity={gone(c, plus(m.fall, 0.8), 0.3)} />

      {/* 뿌리: 핵심어에 맞춰 붉은색 */}
      {[`M${X} ${G + 118} Q${X - 6} 760 ${X + 8} 850`, `M${X} ${G + 130} Q${X - 70} 730 ${X - 150} 760`, `M${X} ${G + 130} Q${X + 80} 720 ${X + 160} 780`, `M${X - 4} 760 Q${X - 60} 800 ${X - 90} 860`, `M${X + 4} 770 Q${X + 50} 800 ${X + 76} 860`].map((d, i) => (
        <Ink key={i} c={c} t={plus(m.root, i * 0.14)} d={0.7} path={d} w={i ? 8 : 11} color={RED} />
      ))}

      {/* 싹 → 나무 */}
      <g transform={`rotate(${sway * tree} ${X} ${G})`}>
        <Ink c={c} t={m.sprout} d={0.6} path={`M${X} ${G + 60} Q${X - 8} ${G - 40} ${X} ${lerp(G - 30, G - 130, grow)}`} w={lerp(9, 30, tree)} />
        <g opacity={gone(c, m.tree, 0.3)}>
          <Pop c={c} t={plus(m.sprout, 0.45)} x={X} y={G - 120}>
            <path d={`M${X} ${G - 126} q-70 -64 -112 -14 q48 42 112 14 q60 -72 116 -30 q-44 54 -116 30`} fill="#FBF8F2" stroke={INK} strokeWidth={8} strokeLinejoin="round" />
          </Pop>
        </g>
        <Ink c={c} t={m.tree} d={0.9} path={`M${X} 420 q-150 24 -190 -70 q-70 -90 30 -150 q20 -120 150 -110 q110 -50 170 50 q110 40 70 150 q-10 120 -130 116 q-50 34 -100 14 Z`} w={10} fill="#FBF8F2" />
        {FRUIT.map(([x, y], i) => (
          <Pop key={i} c={c} t={plus(m.fruit, i * 0.1)} x={X + x} y={y}>
            <circle cx={X + x} cy={y} r={27} fill={RED} stroke={INK} strokeWidth={6} />
          </Pop>
        ))}
      </g>

      {/* 기다리며 물을 주는 사람 */}
      <Person c={c} t0={m.water ?? 99} x={290} y={G - 4} s={1.15} near={now > (m.fruit ?? 99) ? [60, -300] : [104, -176]} far={now > (m.fruit ?? 99) ? [-60, -300] : [-30, -116]} hair="bob" />
      <g opacity={gone(c, m.tree, 0.4)}>
        <Ink c={c} t={plus(m.water, 0.3)} d={0.4} path="M400 330 l78 0 l-8 74 l-62 0 Z M478 350 l60 -30 M400 344 q-34 24 6 46" w={7} fill="#FBF8F2" />
        {watering ? [0, 1, 2, 3, 4].map((i) => {
          const q = (now * 1.5 + i / 5) % 1;
          return <path key={i} d={`M${546 + q * 70 + (i % 2) * 12} ${326 + q * q * 210} l5 18`} stroke={INK} strokeWidth={6} strokeLinecap="round" opacity={1 - q * 0.6} />;
        }) : null}
      </g>
    </>
  );
};
