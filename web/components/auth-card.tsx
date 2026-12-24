import { FieldLandscape } from "@/components/landing/field-landscape";
import { Logo } from "@/components/logo";
import { GREENEST_INDEX, READINGS } from "@/lib/example-field";

/** The page around every account form: the form, beside a field from above. */
export function AuthCard({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-svh flex-col lg:grid lg:grid-cols-[minmax(30rem,1fr)_1.15fr]">
      <FieldLandscape
        reading={READINGS[GREENEST_INDEX]}
        crop={{ left: 60, top: 0, width: 120, height: 56 }}
        className="h-28 shrink-0 sm:h-40 lg:order-last lg:h-auto"
      />
      <main className="flex flex-1 flex-col px-5 py-6 sm:px-8 lg:px-12 lg:py-8">
        <Logo />
        <div className="mx-auto w-full max-w-sm py-8 lg:my-auto">
          <h1 className="font-display text-4xl leading-[1.08] font-semibold tracking-tight text-balance">
            {title}
          </h1>
          <p className="mt-2 leading-relaxed text-pretty text-stone-700">
            {description}
          </p>
          <div className="mt-7 space-y-5">{children}</div>
        </div>
      </main>
    </div>
  );
}
