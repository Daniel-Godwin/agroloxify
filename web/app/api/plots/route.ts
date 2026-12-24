import { savePlot } from "@/lib/save-plot";

export async function POST(request: Request) {
  return savePlot(request, "POST", "/api/v1/plots");
}
