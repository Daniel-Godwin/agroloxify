import { savePlot } from "@/lib/save-plot";

export async function PATCH(
  request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;
  return savePlot(request, "PATCH", `/api/v1/plots/${encodeURIComponent(id)}`);
}
