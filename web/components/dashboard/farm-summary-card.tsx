import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { FarmOut } from "@/lib/api-schemas";

interface Props {
  farm: FarmOut;
  hasPlots: boolean;
}

export function FarmSummaryCard({ farm, hasPlots }: Props) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{farm.name}</CardTitle>
        <CardDescription>
          {farm.region ? `${farm.region}, ` : ""}
          {farm.country} · {farm.timezone}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-slate-500">Farm ID</dt>
            <dd className="font-mono text-xs">{farm.id}</dd>
          </div>
          <div>
            <dt className="text-slate-500">Created</dt>
            <dd>{new Date(farm.created_at).toLocaleString()}</dd>
          </div>
        </dl>
        <p className="mt-6 text-sm text-slate-500">
          {hasPlots
            ? "Activity and expenses will appear here as you add them."
            : "Plots, activity, expenses, and satellite observations will appear here as you add them."}
        </p>
      </CardContent>
    </Card>
  );
}
