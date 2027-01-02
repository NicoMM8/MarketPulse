import { LayoutDashboard } from "lucide-react";
import { EmptyState } from "../components/shared/EmptyState";

export function DashboardView() {
  return (
    <EmptyState
      icon={LayoutDashboard}
      title="Todavía no hay métricas que mostrar"
      message="Aquí aparecerán los indicadores de sentimiento y la gráfica de evolución diaria."
    />
  );
}
