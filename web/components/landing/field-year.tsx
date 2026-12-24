"use client";

// The top of the landing page: one example field through a year of satellite
// readings. It plays once, then the visitor can move through it.

import { useEffect, useRef, useState } from "react";

import { FieldLandscape } from "@/components/landing/field-landscape";
import { Button } from "@/components/ui/button";
import { CUT_INDEX, READINGS } from "@/lib/example-field";

const STEP_MS = 420;
const LAST = READINGS.length - 1;

const MONTHS = [
  { name: "Jan", day: 1 },
  { name: "Apr", day: 91 },
  { name: "Jul", day: 182 },
  { name: "Oct", day: 274 },
];

// Positions on the chart, in percent of its width and height.
const left = (day: number) => (day / 350) * 100;
const top = (greenness: number) => 100 - greenness * 100;

const LINE = READINGS.map(
  (r, i) => `${i === 0 ? "M" : "L"}${left(r.day)} ${top(r.greenness)}`,
).join(" ");

export function FieldYear() {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const chart = useRef<HTMLDivElement>(null);
  const reading = READINGS[index];

  useEffect(() => {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timer = setTimeout(
      () => (still ? setIndex(CUT_INDEX) : setPlaying(true)),
      still ? 0 : 600,
    );
    return () => clearTimeout(timer);
  }, []);

  // Stops at the cut, the moment an owner far away would want to know about.
  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => {
      setIndex(index + 1);
      if (index + 1 >= CUT_INDEX) setPlaying(false);
    }, STEP_MS);
    return () => clearTimeout(timer);
  }, [playing, index]);

  function moveTo(next: number) {
    setPlaying(false);
    setIndex(Math.min(LAST, Math.max(0, next)));
  }

  function onPointer(event: React.PointerEvent) {
    const box = chart.current?.getBoundingClientRect();
    if (!box) return;
    const target = ((event.clientX - box.left) / box.width) * 100;
    let nearest = 0;
    READINGS.forEach((r, i) => {
      if (
        Math.abs(left(r.day) - target) <
        Math.abs(left(READINGS[nearest].day) - target)
      ) {
        nearest = i;
      }
    });
    moveTo(nearest);
  }

  function onKeyDown(event: React.KeyboardEvent) {
    const next = {
      ArrowLeft: index - 1,
      ArrowDown: index - 1,
      ArrowRight: index + 1,
      ArrowUp: index + 1,
      Home: 0,
      End: LAST,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    moveTo(next);
  }

  function onReplay() {
    if (playing) {
      setPlaying(false);
      return;
    }
    setIndex(0);
    setPlaying(true);
  }

  return (
    <figure>
      <FieldLandscape
        reading={reading}
        className="h-[clamp(16rem,34vh,27rem)] w-full"
      />

      <div className="border-b bg-white">
        <div className="mx-auto grid max-w-6xl gap-x-12 gap-y-6 px-5 py-6 sm:px-8 md:grid-cols-[17rem_1fr] md:items-center">
          <div>
            <p className="font-display text-2xl font-semibold">{reading.date}</p>
            <p className="mt-1 min-h-12 text-pretty text-stone-700">
              {reading.summary}
            </p>
            <Button
              variant="outline"
              onClick={onReplay}
              className="mt-3 h-10 px-4"
            >
              {playing ? "Pause" : "Play the year"}
            </Button>
          </div>

          <div>
            <div className="mb-2 flex flex-wrap justify-between gap-x-4 text-sm text-stone-600">
              <span>How green the field is</span>
              <span>Drag along the line to move through the year</span>
            </div>
            <div
              ref={chart}
              role="slider"
              tabIndex={0}
              aria-label="Date of the satellite reading"
              aria-valuemin={0}
              aria-valuemax={LAST}
              aria-valuenow={index}
              aria-valuetext={`${reading.date}. ${reading.summary}`}
              onKeyDown={onKeyDown}
              onPointerDown={(event) => {
                event.currentTarget.setPointerCapture(event.pointerId);
                onPointer(event);
              }}
              onPointerMove={(event) => {
                if (event.buttons > 0) onPointer(event);
              }}
              className="relative h-32 cursor-ew-resize touch-pan-y rounded-sm select-none focus-visible:outline-3 focus-visible:outline-offset-4 focus-visible:outline-ring"
            >
              <span
                className="absolute inset-y-0 bg-cut/35"
                style={{
                  left: `${left(READINGS[CUT_INDEX - 1].day)}%`,
                  width: `${left(READINGS[CUT_INDEX].day) - left(READINGS[CUT_INDEX - 1].day)}%`,
                }}
              />
              <svg
                aria-hidden
                viewBox="0 0 100 100"
                preserveAspectRatio="none"
                className="absolute inset-0 size-full overflow-visible"
              >
                <path
                  d="M0 100H100"
                  className="stroke-stone-300"
                  vectorEffect="non-scaling-stroke"
                />
                <path
                  d={LINE}
                  fill="none"
                  className="stroke-primary"
                  strokeWidth={2.5}
                  strokeLinejoin="round"
                  vectorEffect="non-scaling-stroke"
                />
              </svg>
              <span
                className="absolute inset-y-0 w-px bg-foreground"
                style={{ left: `${left(reading.day)}%` }}
              />
              <span
                className="absolute size-5 -translate-1/2 rounded-full border-3 border-white bg-foreground shadow-sm"
                style={{
                  left: `${left(reading.day)}%`,
                  top: `${top(reading.greenness)}%`,
                }}
              />
            </div>
            <div aria-hidden className="relative mt-2 h-5 text-sm text-stone-600">
              {MONTHS.map(({ name, day }) => (
                <span
                  key={name}
                  className="absolute"
                  style={{ left: `${left(day)}%` }}
                >
                  {name}
                </span>
              ))}
            </div>
          </div>
        </div>
        <figcaption className="mx-auto max-w-6xl px-5 pb-6 text-sm text-stone-600 sm:px-8">
          This is a made-up rice field, not a real customer&apos;s. Each square is
          10 metres of ground, the detail the satellite sees.
        </figcaption>
      </div>
    </figure>
  );
}
