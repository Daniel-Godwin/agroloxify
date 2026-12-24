"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PlotDrawMap } from "@/components/dashboard/plot-draw-map";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { PlotOut } from "@/lib/api-schemas";
import {
  areaHectares,
  type Corner,
  parseCoordinates,
  sidesCross,
} from "@/lib/geo";

interface Props {
  /** A corner of a plot the farm already has, to open the map nearby. */
  start?: Corner | null;
  /** The plot to change. Leave out to add a new one. */
  plot?: PlotOut;
}

export function PlotForm({ start = null, plot }: Props) {
  const router = useRouter();
  const [corners, setCorners] = useState<Corner[]>(
    // GeoJSON repeats the first corner at the end.
    () => (plot?.boundary.coordinates[0].slice(0, -1) ?? []) as Corner[],
  );
  const [target, setTarget] = useState<Corner | null>(null);
  const [place, setPlace] = useState("");
  const [placeError, setPlaceError] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);
  const [name, setName] = useState(plot?.name ?? "");
  const [crop, setCrop] = useState(plot?.crop ?? "");
  const [approximate, setApproximate] = useState(
    plot?.boundary_is_approximate ?? false,
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [signedOut, setSignedOut] = useState(false);

  const crossing = sidesCross(corners);
  const complete = corners.length >= 3 && !crossing;

  const addCorner = (corner: Corner) => setCorners((all) => [...all, corner]);

  function withPlace(action: (corner: Corner) => void) {
    const corner = parseCoordinates(place);
    if (!corner) {
      setPlaceError(
        "Enter latitude, then longitude, like 9.0765, 7.3986. Short Google Maps links don't work here.",
      );
      return;
    }
    setPlaceError(null);
    setTarget(corner);
    action(corner);
  }

  function goToMyLocation() {
    setPlaceError(null);
    if (!navigator.geolocation) {
      setPlaceError("This browser can't share your location.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocating(false);
        setPlace(`${coords.latitude.toFixed(6)}, ${coords.longitude.toFixed(6)}`);
        setTarget([coords.longitude, coords.latitude]);
      },
      () => {
        setLocating(false);
        setPlaceError(
          "Your location isn't available. Check that location is allowed for this site.",
        );
      },
      { enableHighAccuracy: true, timeout: 20_000 },
    );
  }

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSignedOut(false);
    setSubmitting(true);

    try {
      const response = await fetch(plot ? `/api/plots/${plot.id}` : "/api/plots", {
        method: plot ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          crop: crop.trim() || null,
          boundary: { type: "Polygon", coordinates: [[...corners, corners[0]]] },
          boundary_is_approximate: approximate,
        }),
      });
      if (response.status === 401) {
        setSignedOut(true);
        return;
      }
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        setError(payload.message ?? "Could not save the plot.");
        return;
      }
      router.push("/dashboard");
      router.refresh();
    } catch {
      setError("Could not reach the server. Check your connection.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
      <div className="min-w-0 space-y-4">
        <div className="space-y-2">
          <Label htmlFor="place">Find your land</Label>
          <Input
            id="place"
            value={place}
            onChange={(e) => setPlace(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") withPlace(() => {});
            }}
            placeholder="9.0765, 7.3986"
            aria-describedby="place-hint"
          />
          <p id="place-hint" className="text-sm text-slate-600">
            The map below shows roads but not fields. To see your land, open
            Google Maps in satellite view. Press and hold on each corner (or
            right-click on a computer), copy the two numbers and add them here.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={!place.trim()}
              onClick={() => withPlace(() => {})}
            >
              Show on map
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={!place.trim()}
              onClick={() =>
                withPlace((corner) => {
                  addCorner(corner);
                  setPlace("");
                })
              }
            >
              Add as a corner
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={locating}
              onClick={goToMyLocation}
            >
              {locating ? "Finding you..." : "Use my location"}
            </Button>
          </div>
          {placeError && (
            <p className="text-sm text-red-600" role="alert">
              {placeError}
            </p>
          )}
        </div>

        <PlotDrawMap
          corners={corners}
          onAdd={addCorner}
          onMove={(index, corner) =>
            setCorners((all) => all.map((c, i) => (i === index ? corner : c)))
          }
          start={start}
          target={target}
        />
      </div>

      <form onSubmit={onSubmit} className="space-y-5">
        <div className="space-y-2" aria-live="polite">
          <h2 className="font-medium">Mark the corners</h2>
          <p className="text-sm text-slate-600">
            Tap each corner on the map, going around the edge of the plot in
            order. Drag a corner to adjust it.
            {plot && " To mark the whole plot again, choose Clear all first."}
          </p>
          {crossing ? (
            <p className="text-sm text-red-600">
              The sides of this outline cross. Drag the corners, or clear them and go
              around the edge in order.
            </p>
          ) : (
            <p>
              {complete ? (
                <>
                  <span className="text-2xl font-semibold">
                    {areaHectares(corners).toFixed(2)}
                  </span>{" "}
                  hectares, {corners.length} corners
                </>
              ) : (
                `${corners.length} of at least 3 corners marked`
              )}
            </p>
          )}
          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={corners.length === 0}
              onClick={() => setCorners((all) => all.slice(0, -1))}
            >
              Remove last corner
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={corners.length === 0}
              onClick={() => setCorners([])}
            >
              Clear all
            </Button>
          </div>
        </div>

        <div className="space-y-2">
          <Label htmlFor="name">Plot name</Label>
          <Input
            id="name"
            value={name}
            maxLength={120}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Main plot"
            required
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="crop">Crop (optional)</Label>
          <Input
            id="crop"
            value={crop}
            maxLength={80}
            onChange={(e) => setCrop(e.target.value)}
            placeholder="e.g. rice"
          />
        </div>

        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={approximate}
            onChange={(e) => setApproximate(e.target.checked)}
          />
          I&apos;m not sure of the exact corners. Show this outline as
          approximate.
        </label>

        {error && (
          <p className="text-sm text-red-600" role="alert">
            {error}
          </p>
        )}
        {signedOut && (
          <p className="text-sm text-red-600" role="alert">
            Your sign-in has expired.{" "}
            <a href="/login" target="_blank" className="font-medium underline">
              Sign in again in a new tab
            </a>
            , then come back and save. Your corners are still here.
          </p>
        )}

        <div className="flex gap-2">
          <Button type="submit" disabled={submitting || !complete || !name.trim()}>
            {submitting ? "Saving..." : plot ? "Save changes" : "Save plot"}
          </Button>
          <Button asChild variant="outline">
            <Link href="/dashboard">Cancel</Link>
          </Button>
        </div>
      </form>
    </div>
  );
}
