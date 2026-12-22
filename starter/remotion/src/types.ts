export type Tok = { text: string; style: string; glue: boolean; ct: number[] }; // ct = 글자마다 말한 시각(초)
export type Line = { mult: number; toks: Tok[] };
export type Phrase = { start: number; end: number; lines: Line[] };
export type ShortData = {
  id: string;
  board: string;
  head: string;
  foot: string;
  fps: number;
  durationInFrames: number;
  phrases: Phrase[];
  motifs: { kind: string; t: number }[];
};
