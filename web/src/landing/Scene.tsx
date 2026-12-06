import { lazy, Suspense, useEffect, useState } from "react";
import type { GraphState } from "../three/state";
import { webglAvailable } from "../lib/motion";

// three.js is loaded only when a 3D scene is on the page.
const Constellation = lazy(() => import("../three/Constellation"));

type Props = {
  state: GraphState;
  label: string;
  className?: string;
  interactive?: boolean;
  compact?: boolean;
  labels?: boolean;
  shiftX?: number;
  onReady?: () => void;
};

/** A 3D constellation with a quiet fallback while it loads, or when WebGL is missing. */
export function Scene({ onReady, className, ...props }: Props) {
  const [gl] = useState(webglAvailable);
  if (!gl) return <StaticGraph className={className} label={props.label} />;
  return (
    <Suspense fallback={<StaticGraph className={className} label={props.label} faint />}>
      <Ready onReady={onReady} />
      <Constellation className={className} {...props} />
    </Suspense>
  );
}

function Ready({ onReady }: { onReady?: () => void }) {
  useEffect(() => {
    onReady?.();
  }, [onReady]);
  return null;
}

/** An SVG stand-in: a few nodes and lines in the palette. */
function StaticGraph({ className, label, faint }: { className?: string; label: string; faint?: boolean }) {
  const pts = [
    [120, 90], [210, 60], [300, 120], [180, 170], [260, 220], [90, 210], [340, 200], [220, 300], [130, 280], [320, 290],
  ];
  const e = [[0, 1], [1, 2], [0, 3], [3, 4], [3, 5], [2, 6], [4, 6], [4, 7], [5, 8], [7, 9], [6, 9], [7, 8]];
  return (
    <div className={className} role="img" aria-label={label}>
      <svg viewBox="0 0 420 380" width="100%" height="100%" style={{ opacity: faint ? 0.35 : 1 }}>
        {e.map(([a, b], i) => (
          <line key={i} x1={pts[a][0]} y1={pts[a][1]} x2={pts[b][0]} y2={pts[b][1]} stroke="#b69b72" strokeOpacity="0.35" />
        ))}
        {pts.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={i === 3 ? 9 : 5} fill={i === 3 ? "#d9bd8c" : "#ece6da"} />
        ))}
      </svg>
    </div>
  );
}
