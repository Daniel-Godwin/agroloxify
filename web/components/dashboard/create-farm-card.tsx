"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function CreateFarmCard() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [region, setRegion] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      const response = await fetch("/api/farms", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          country: "NG",
          region: region || null,
          timezone: "Africa/Lagos",
        }),
      });

      if (!response.ok) {
        const payload = await response
          .json()
          .catch(() => ({ message: "Could not create farm." }));
        setError(payload.message ?? "Could not create farm.");
        return;
      }

      // Reissue the token so the JWT reflects the new farm binding.
      await fetch("/api/auth/reissue", { method: "POST" });
      router.refresh();
    } catch {
      setError("Could not reach the server.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Create your farm</CardTitle>
        <CardDescription>
          Set up the farm you want to monitor. You can add plots and workers
          once this is created.
        </CardDescription>
      </CardHeader>

      <form onSubmit={onSubmit}>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="name">Farm name</Label>
            <Input
              id="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Godwin Family Farm"
              required
              disabled={submitting}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="region">Region (state)</Label>
            <Input
              id="region"
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              placeholder="e.g. Adamawa"
              disabled={submitting}
            />
          </div>

          <p className="text-xs text-slate-500">
            Country and timezone default to Nigeria / Africa/Lagos. You can
            change these later.
          </p>

          {error && (
            <p className="text-sm text-red-600" role="alert">
              {error}
            </p>
          )}
        </CardContent>

        <CardFooter>
          <Button
            type="submit"
            className="w-full"
            disabled={submitting || !name}
          >
            {submitting ? "Creating..." : "Create farm"}
          </Button>
        </CardFooter>
      </form>
    </Card>
  );
}
