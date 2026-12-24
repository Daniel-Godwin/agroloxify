import Link from "next/link";

import { cn } from "@/lib/utils";

/** The name with its mark: a field in two parts. Links to the front page. */
export function Logo({ className }: { className?: string }) {
  return (
    <Link
      href="/"
      className={cn(
        "inline-flex w-fit items-center gap-2.5 rounded-sm font-display text-2xl font-semibold tracking-tight focus-visible:outline-3 focus-visible:outline-offset-4 focus-visible:outline-ring",
        className,
      )}
    >
      <svg aria-hidden viewBox="0 0 32 32" className="size-7">
        <path d="M4 7 27 4 6 25Z" fill="#7fb04f" />
        <path d="M27 4 29 26 6 29V25Z" fill="#1a5a36" />
      </svg>
      Agroloxify
    </Link>
  );
}
