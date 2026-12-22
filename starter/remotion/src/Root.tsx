import React from "react";
import { Composition } from "remotion";
import demo from "../../examples/demo.json";
import { Motion, type Props } from "./Motion";

// 편마다 새로 등록하지 않는다. pipeline.py가 work/<편>.json을 --props로 넘긴다.
export const RemotionRoot: React.FC = () => (
  <Composition
    id="Short"
    component={Motion}
    fps={30}
    width={1080}
    height={1920}
    durationInFrames={300}
    defaultProps={demo as Props}
    calculateMetadata={({ props }) => ({ durationInFrames: props.data.durationInFrames })}
  />
);
