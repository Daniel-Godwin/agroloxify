import { z } from "zod";

import { PlotOut, SplitInput } from "@/lib/api-schemas";
import { forward } from "@/lib/save-plot";

interface Context {
  params: Promise<{ id: string }>;
}

async function sectionsPath({ params }: Context) {
  const { id } = await params;
  return `/api/v1/plots/${encodeURIComponent(id)}/sections`;
}

export async function POST(request: Request, context: Context) {
  return forward(request, "POST", await sectionsPath(context), {
    input: SplitInput,
    output: z.array(PlotOut),
  });
}

export async function DELETE(request: Request, context: Context) {
  return forward(request, "DELETE", await sectionsPath(context), {
    output: PlotOut,
  });
}
