import Link from "next/link";
import { redirect } from "next/navigation";

import { type Crop, FieldLandscape } from "@/components/landing/field-landscape";
import { FieldYear } from "@/components/landing/field-year";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { GREENEST_INDEX, READINGS } from "@/lib/example-field";
import { getAccessToken, signInPath } from "@/lib/session";

const STEPS: {
  title: string;
  text: string;
  crop: Crop;
  marks: "none" | "corners" | "outline";
  reading: number;
}[] = [
  {
    title: "Create your account",
    text: "Sign up with your name and email, then tell us what your farm is called and where it is.",
    crop: { left: 78, top: 0, width: 84, height: 56 },
    marks: "none",
    reading: 8,
  },
  {
    title: "Mark your field",
    text: "Tap its corners on a map, or paste them from Google Maps. Someone at the farm can send you the points from their phone.",
    crop: { left: 93, top: 9, width: 57, height: 38 },
    marks: "corners",
    reading: 8,
  },
  {
    title: "See how it is doing",
    text: "Overnight we read the past year of images, so you start with a history. After that we look for new images every night.",
    crop: { left: 93, top: 9, width: 57, height: 38 },
    marks: "outline",
    reading: GREENEST_INDEX,
  },
];

const CAN_TELL = [
  "How green your crop is, and whether that is rising or falling.",
  "When a field changed suddenly, as it does when a crop is cut.",
  "Whether one part of a field is growing differently from the rest.",
];

const CANNOT_TELL = [
  "What is growing. Weeds and rice can look equally green from space.",
  "Why a field changed. Harvest, clearing, ploughing and flooding can look alike.",
  "Who was there. For that you still need someone you trust.",
];

const QUESTIONS = [
  {
    question: "Does anything need to be installed at the farm?",
    answer:
      "No. The images come from satellites that already pass over your land. You only need to know where the field is.",
  },
  {
    question: "How often will I see something new?",
    answer:
      "Usually every few days to two weeks. Clouds can hide a field from the camera, so greenness readings come less often in the rainy season. We also use radar, which sees through cloud, to look for sudden changes.",
  },
  {
    question: "Who can see my farm?",
    answer:
      "Your fields and readings are only shown to people signed in to your farm's account.",
  },
  {
    question: "Where does it work?",
    answer: "Agroloxify is set up for farms in Nigeria for now. You can use it from any country.",
  },
];

export default async function Home() {
  // Owners who are signed in, or can be without a password, skip this page.
  if (await getAccessToken()) redirect("/dashboard");
  const next = await signInPath("/dashboard");
  if (next !== "/login") redirect(next);

  return (
    <>
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-5 py-4 sm:px-8">
        <Logo />
        <nav className="flex items-center gap-2">
          <Button asChild variant="ghost" className="h-11 px-4 text-base">
            <Link href="/login">Sign in</Link>
          </Button>
          <Button
            asChild
            className="hidden h-11 px-4 text-base sm:inline-flex"
          >
            <Link href="/signup">Create account</Link>
          </Button>
        </nav>
      </header>

      <main>
        <section className="mx-auto grid max-w-6xl gap-x-12 gap-y-5 px-5 pt-6 pb-9 sm:px-8 md:grid-cols-[1.35fr_1fr] md:items-end md:pt-10 md:pb-12">
          <h1 className="font-display text-[clamp(2.6rem,6.2vw,4.75rem)] leading-[0.98] font-semibold tracking-[-0.025em] text-balance">
            See how your farm is doing, wherever you live
          </h1>
          <div>
            <p className="text-lg leading-relaxed text-pretty text-stone-700">
              Mark your field on a map. Agroloxify reads satellite images of it
              and shows you how green the crop is, how that is changing, and when
              it may have been cut.
            </p>
            <Button asChild className="mt-5 h-12 w-full px-6 text-base sm:w-auto">
              <Link href="/signup">Create account</Link>
            </Button>
          </div>
        </section>

        <FieldYear />

        <section className="mx-auto max-w-6xl px-5 py-16 sm:px-8 md:py-24">
          <h2 className="max-w-2xl font-display text-4xl leading-[1.08] font-semibold tracking-tight text-balance md:text-5xl">
            Three steps, and nobody has to visit the farm
          </h2>
          <ol className="mt-10 grid gap-x-8 gap-y-12 md:grid-cols-3">
            {STEPS.map(({ title, text, crop, marks, reading }, i) => (
              <li key={title}>
                <FieldLandscape
                  reading={READINGS[reading]}
                  crop={crop}
                  marks={marks}
                  className="aspect-3/2"
                />
                <h3 className="mt-5 font-display text-2xl font-semibold">
                  {i + 1}. {title}
                </h3>
                <p className="mt-2 leading-relaxed text-pretty text-stone-700">
                  {text}
                </p>
              </li>
            ))}
          </ol>
        </section>

        <section className="bg-canopy text-white">
          <div className="mx-auto max-w-6xl px-5 py-16 sm:px-8 md:py-24">
            <h2 className="max-w-3xl font-display text-4xl leading-[1.08] font-semibold tracking-tight text-balance md:text-5xl">
              What a satellite can tell you, and what it can&apos;t
            </h2>
            <div className="mt-10 grid gap-x-16 gap-y-12 md:grid-cols-2">
              <TellList title="It can tell you" items={CAN_TELL} />
              <TellList title="It can't tell you" items={CANNOT_TELL} />
            </div>
          </div>
        </section>

        <section className="mx-auto grid max-w-6xl gap-x-16 gap-y-8 px-5 py-16 sm:px-8 md:grid-cols-[1fr_1.6fr] md:py-24">
          <h2 className="font-display text-4xl leading-[1.08] font-semibold tracking-tight md:text-5xl">
            Questions
          </h2>
          <dl className="space-y-8">
            {QUESTIONS.map(({ question, answer }) => (
              <div key={question}>
                <dt className="text-lg font-semibold">{question}</dt>
                <dd className="mt-1.5 max-w-[65ch] leading-relaxed text-pretty text-stone-700">
                  {answer}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="bg-mist">
          <div className="mx-auto flex max-w-6xl flex-col items-start gap-6 px-5 py-14 sm:px-8 md:flex-row md:items-center md:justify-between md:py-16">
            <h2 className="font-display text-3xl leading-[1.08] font-semibold tracking-tight text-balance md:text-4xl">
              Take a look at your own field
            </h2>
            <Button asChild className="h-12 w-full px-6 text-base sm:w-auto">
              <Link href="/signup">Create account</Link>
            </Button>
          </div>
        </section>
      </main>

      <footer className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-5 py-10 text-sm text-stone-600 sm:px-8 md:flex-row md:items-center md:justify-between">
        <Logo className="text-xl text-foreground" />
        <p className="max-w-[60ch] text-pretty">
          Farm readings contain modified Copernicus Sentinel data, from the
          European Union&apos;s Sentinel-1 and Sentinel-2 satellites.
        </p>
      </footer>
    </>
  );
}

function TellList({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <h3 className="text-xl font-semibold">{title}</h3>
      <ul className="mt-4 divide-y divide-white/20 border-y border-white/20">
        {items.map((item) => (
          <li key={item} className="py-4 text-lg leading-snug text-pretty">
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}
