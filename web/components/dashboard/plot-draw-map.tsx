"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import type { GeoJSONSource, Map as MapLibreMap, Marker } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import type { Corner } from "@/lib/geo";

// Same free OpenStreetMap-based tiles as the dashboard map.
const STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";
const NIGERIA: [number, number, number, number] = [2.6, 4.2, 14.7, 13.9];

interface Props {
  corners: Corner[];
  /** Leave out if tapping the map should do nothing. */
  onAdd?: (corner: Corner) => void;
  onMove: (index: number, corner: Corner) => void;
  /** Where to look first if no corners are marked yet; else all of Nigeria. */
  start: Corner | null;
  /** Set to a new array to move the map there. */
  target: Corner | null;
  /** Outlines to show underneath, such as the plot that is being divided. */
  areas?: Corner[][];
  label?: string;
}

const NO_AREAS: Corner[][] = [];

function outline(corners: Corner[]) {
  const closed = corners.length > 2 ? [...corners, corners[0]] : corners;
  return {
    type: "Feature" as const,
    properties: {},
    geometry:
      corners.length > 2
        ? { type: "Polygon" as const, coordinates: [closed] }
        : { type: "LineString" as const, coordinates: closed },
  };
}

export function PlotDrawMap({
  corners,
  onAdd,
  onMove,
  start,
  target,
  areas = NO_AREAS,
  label = "Map for marking the corners of your plot",
}: Props) {
  const container = useRef<HTMLDivElement>(null);
  const markers = useRef<Marker[]>([]);
  const latest = useRef({ onAdd, onMove, start, corners });
  const [ready, setReady] = useState<{
    map: MapLibreMap;
    lib: typeof import("maplibre-gl");
  } | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    latest.current = { onAdd, onMove, start, corners };
  });

  useEffect(() => {
    let cancelled = false;
    let map: MapLibreMap | undefined;

    // Loaded on demand: the library needs a browser and is large.
    import("maplibre-gl")
      .then((lib) => {
        if (cancelled || !container.current) return;

        // The bundler moves the library's files, so it can't find its own worker.
        lib.setWorkerUrl(
          new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).href,
        );

        const { start, corners } = latest.current;
        const marked = new lib.LngLatBounds();
        corners.forEach((corner) => marked.extend(corner));
        const created = new lib.Map({
          container: container.current,
          style: STYLE_URL,
          ...(corners.length > 0
            ? { bounds: marked, fitBoundsOptions: { padding: 70, maxZoom: 18 } }
            : start
              ? { center: start, zoom: 15 }
              : { bounds: NIGERIA }),
        });
        map = created;
        created.addControl(new lib.NavigationControl({ showCompass: false }));
        created.addControl(new lib.ScaleControl(), "top-left");
        created.on("click", (event) =>
          latest.current.onAdd?.([event.lngLat.lng, event.lngLat.lat]),
        );
        created.on("error", (event) => console.warn("Map error", event.error));
        setReady({ map: created, lib });
      })
      .catch(() => {
        if (!cancelled) setFailed(true); // for example, no WebGL
      });

    return () => {
      cancelled = true;
      markers.current = [];
      map?.remove();
      setReady(null);
    };
  }, []);

  useEffect(() => {
    if (ready && target) ready.map.flyTo({ center: target, zoom: 16 });
  }, [ready, target]);

  useEffect(() => {
    if (!ready) return;
    const { map, lib } = ready;

    // One numbered, draggable pin per corner.
    markers.current.splice(corners.length).forEach((marker) => marker.remove());
    corners.forEach((corner, index) => {
      if (markers.current[index]) {
        markers.current[index].setLngLat(corner);
        return;
      }
      const pin = document.createElement("div");
      pin.className =
        "flex size-7 cursor-grab items-center justify-center rounded-full border-2 border-white bg-green-700 text-xs font-semibold text-white shadow";
      pin.textContent = String(index + 1);
      // A tap on a pin must not also add a corner underneath it.
      pin.addEventListener("click", (event) => event.stopPropagation());
      const marker = new lib.Marker({ element: pin, draggable: true })
        .setLngLat(corner)
        .addTo(map);
      marker.on("dragend", () => {
        const { lng, lat } = marker.getLngLat();
        latest.current.onMove(index, [lng, lat]);
      });
      markers.current[index] = marker;
    });

    const areasData = {
      type: "FeatureCollection" as const,
      features: areas.map(outline),
    };
    const draw = () => {
      map.getSource<GeoJSONSource>("areas")?.setData(areasData);
      const source = map.getSource<GeoJSONSource>("plot");
      if (source) {
        source.setData(outline(corners));
        return;
      }
      map.addSource("areas", { type: "geojson", data: areasData });
      map.addLayer({
        id: "areas-fill",
        type: "fill",
        source: "areas",
        paint: { "fill-color": "#008a17", "fill-opacity": 0.15 },
      });
      map.addLayer({
        id: "areas-outline",
        type: "line",
        source: "areas",
        paint: { "line-color": "#008a17", "line-width": 2.5 },
      });
      map.addSource("plot", { type: "geojson", data: outline(corners) });
      map.addLayer({
        id: "plot-fill",
        type: "fill",
        source: "plot",
        filter: ["==", ["geometry-type"], "Polygon"],
        paint: { "fill-color": "#008a17", "fill-opacity": 0.2 },
      });
      map.addLayer({
        id: "plot-outline",
        type: "line",
        source: "plot",
        paint: { "line-color": "#008a17", "line-width": 2.5 },
      });
    };
    if (map.getSource("plot") || map.isStyleLoaded()) {
      draw();
      return;
    }
    map.once("style.load", draw);
    return () => {
      map.off("style.load", draw);
    };
  }, [ready, corners, areas]);

  if (failed) {
    return (
      <p className="flex h-40 items-center justify-center rounded-md border bg-slate-50 p-4 text-sm text-slate-600">
        The map could not be loaded in this browser. You can still add corners by
        pasting their coordinates.
      </p>
    );
  }
  return (
    <div
      ref={container}
      role="region"
      aria-label={label}
      className="h-[55vh] min-h-80 overflow-hidden rounded-md border"
    />
  );
}
