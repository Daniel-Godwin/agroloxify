"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import type { StyleSpecification } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import type { PlotOut } from "@/lib/api-schemas";

// OpenFreeMap: free OpenStreetMap-based tiles, no key needed.
const STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";

// Shown if that service is down, so the plot outline still appears.
const BLANK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [
    { id: "background", type: "background", paint: { "background-color": "#f1f5f9" } },
  ],
};

interface Props {
  name: string;
  boundary: PlotOut["boundary"];
  approximate: boolean;
  sections?: { label: string; boundary: PlotOut["boundary"] }[];
}

const NO_SECTIONS: NonNullable<Props["sections"]> = [];

export function PlotMap({
  name,
  boundary,
  approximate,
  sections = NO_SECTIONS,
}: Props) {
  const container = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let remove: (() => void) | undefined;

    // Loaded on demand: the library needs a browser and is large.
    import("maplibre-gl")
      .then((maplibregl) => {
        if (cancelled || !container.current) return;

        // The bundler moves the library's files, so it can't find its own worker.
        maplibregl.setWorkerUrl(
          new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).href,
        );

        const corners = boundary.coordinates[0] as [number, number][];
        const bounds = new maplibregl.LngLatBounds(corners[0], corners[0]);
        corners.forEach((corner) => bounds.extend(corner));

        const map = new maplibregl.Map({
          container: container.current,
          style: STYLE_URL,
          bounds,
          fitBoundsOptions: { padding: 70 },
          cooperativeGestures: true, // page scrolling must not zoom the map
        });
        remove = () => map.remove();
        map.addControl(new maplibregl.NavigationControl({ showCompass: false }));
        map.addControl(new maplibregl.ScaleControl(), "top-left");

        for (const { label, boundary } of sections) {
          const ring = boundary.coordinates[0].slice(0, -1);
          const middle = (axis: 0 | 1) =>
            ring.reduce((sum, corner) => sum + corner[axis], 0) / ring.length;
          const element = document.createElement("span");
          element.textContent = label;
          element.className =
            "rounded bg-white/85 px-1.5 py-0.5 text-xs font-medium text-slate-900";
          new maplibregl.Marker({ element })
            .setLngLat([middle(0), middle(1)])
            .addTo(map);
        }

        let styled = false;
        map.on("error", (event) => {
          console.warn("Map error", event.error);
          if (!styled) map.setStyle(BLANK_STYLE);
        });
        map.on("style.load", () => {
          styled = true;
          map.addSource("plot", {
            type: "geojson",
            data: { type: "Feature", properties: {}, geometry: boundary },
          });
          map.addLayer({
            id: "plot-fill",
            type: "fill",
            source: "plot",
            paint: { "fill-color": "#008a17", "fill-opacity": 0.15 },
          });
          map.addLayer({
            id: "plot-outline",
            type: "line",
            source: "plot",
            paint: {
              "line-color": "#008a17",
              "line-width": 2.5,
              ...(approximate ? { "line-dasharray": [2, 1.5] } : {}),
            },
          });
          map.addSource("sections", {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: sections.map(({ boundary }) => ({
                type: "Feature",
                properties: {},
                geometry: boundary,
              })),
            },
          });
          map.addLayer({
            id: "section-outlines",
            type: "line",
            source: "sections",
            paint: { "line-color": "#008a17", "line-width": 1.5 },
          });
        });
      })
      .catch(() => {
        if (!cancelled) setFailed(true); // for example, no WebGL
      });

    return () => {
      cancelled = true;
      remove?.();
    };
  }, [boundary, approximate, sections]);

  if (failed) {
    return (
      <p className="flex h-80 items-center justify-center rounded-md border bg-slate-50 text-sm text-slate-500">
        The map could not be loaded in this browser.
      </p>
    );
  }
  return (
    <div
      ref={container}
      role="region"
      aria-label={`Map of ${name}`}
      className="h-80 overflow-hidden rounded-md border"
    />
  );
}
