"use client";

import { useEffect, useRef } from "react";

import {
  COLUMNS,
  type ExampleReading,
  FIELD_CORNERS,
  paintLandscape,
  ROWS,
} from "@/lib/example-field";
import { cn } from "@/lib/utils";

export interface Crop {
  left: number;
  top: number;
  width: number;
  height: number;
}

const WHOLE: Crop = { left: 0, top: 0, width: COLUMNS, height: ROWS };

interface Props {
  reading: ExampleReading;
  /** Which squares to show. Defaults to the whole landscape. */
  crop?: Crop;
  marks?: "none" | "corners" | "outline";
  className?: string;
}

/** The example landscape from above. Decorative: say what it shows in text. */
export function FieldLandscape({
  reading,
  crop = WHOLE,
  marks = "outline",
  className,
}: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { left, top, width, height } = crop;

  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (context) paintLandscape(context, reading, left, top);
  }, [reading, left, top]);

  const points = FIELD_CORNERS.map((corner) => corner.join(",")).join(" ");

  return (
    <div
      aria-hidden
      className={cn("relative overflow-hidden bg-[#a3a56a]", className)}
    >
      <canvas
        ref={canvas}
        width={width}
        height={height}
        className="absolute inset-0 size-full object-cover [image-rendering:pixelated]"
      />
      {/* Same shape and same cropping as the canvas, so the two line up. */}
      {marks !== "none" && (
        <svg
          viewBox={`${left} ${top} ${width} ${height}`}
          preserveAspectRatio="xMidYMid slice"
          className="absolute inset-0 size-full"
        >
          <polygon
            points={points}
            fill="none"
            stroke="#fff"
            strokeWidth={marks === "outline" ? 3 : 2}
            strokeDasharray={marks === "outline" ? undefined : "5 5"}
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
          />
          {marks === "corners" &&
            FIELD_CORNERS.map(([x, y]) => (
              <circle
                key={`${x},${y}`}
                cx={x}
                cy={y}
                r={1.3}
                fill="#fff"
                stroke="#123b2a"
                strokeWidth={0.5}
              />
            ))}
        </svg>
      )}
    </div>
  );
}
