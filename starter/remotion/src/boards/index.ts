import type React from "react";
import type { Clock, M } from "../draw";
import { Seed } from "./Seed";

// 새 그림판을 만들면 여기에 한 줄 추가하고, 설정 파일의 "board"에 같은 이름을 적는다
export const BOARDS: Record<string, React.FC<{ c: Clock; m: M }>> = { Seed };
