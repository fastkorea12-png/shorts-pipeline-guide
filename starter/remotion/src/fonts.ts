import { loadFont } from "@remotion/fonts";
import { staticFile } from "remotion";

export const FONT = "Pretendard";

for (const [name, weight] of [["Bold", "700"], ["ExtraBold", "800"], ["Black", "900"]]) {
  loadFont({ family: FONT, url: staticFile(`fonts/Pretendard-${name}.woff2`), weight });
}
