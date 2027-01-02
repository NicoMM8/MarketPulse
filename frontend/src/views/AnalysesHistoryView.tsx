import { History } from "lucide-react";
import { EmptyState } from "../components/shared/EmptyState";

export function AnalysesHistoryView() {
  return (
    <EmptyState
      icon={History}
      title="Sin análisis para mostrar"
      message="Aquí se listarán los análisis guardados, con filtros por etiqueta, ticker y fechas."
    />
  );
}
