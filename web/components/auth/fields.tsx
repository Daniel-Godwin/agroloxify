"use client";

import { useState } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type InputProps = Omit<React.ComponentProps<typeof Input>, "id"> & {
  id: string;
  label: string;
};

// Tall enough for a thumb, and 16px text so iPhones do not zoom in on focus.
const INPUT_SIZE = "h-12 px-3.5 text-base md:text-base";

export function TextField({ id, label, ...props }: InputProps) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id} className="text-base">
        {label}
      </Label>
      <Input id={id} className={INPUT_SIZE} {...props} />
    </div>
  );
}

export function PasswordField({
  id,
  label,
  hint,
  ...props
}: Omit<InputProps, "type"> & { hint?: string }) {
  const [shown, setShown] = useState(false);
  const hintId = `${id}-hint`;

  return (
    <div className="space-y-2">
      <Label htmlFor={id} className="text-base">
        {label}
      </Label>
      <div className="relative">
        <Input
          id={id}
          type={shown ? "text" : "password"}
          aria-describedby={hint ? hintId : undefined}
          className={`${INPUT_SIZE} pr-20`}
          {...props}
        />
        <button
          type="button"
          aria-label={shown ? "Hide password" : "Show password"}
          aria-controls={id}
          onClick={() => setShown(!shown)}
          className="absolute inset-y-0 right-0 rounded-lg px-4 text-sm font-medium text-primary focus-visible:outline-3 focus-visible:outline-ring"
        >
          {shown ? "Hide" : "Show"}
        </button>
      </div>
      {hint && (
        <p id={hintId} className="text-sm text-stone-600">
          {hint}
        </p>
      )}
    </div>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p
      role="alert"
      className="rounded-lg bg-red-50 px-3.5 py-3 text-red-800"
    >
      {message}
    </p>
  );
}

/** The free API server sleeps when unused, so the first request can be slow. */
export function SlowServerNote({ submitting }: { submitting: boolean }) {
  if (!submitting) return null;
  return (
    <p className="text-center text-sm text-stone-600" role="status">
      This can take up to a minute.
    </p>
  );
}
