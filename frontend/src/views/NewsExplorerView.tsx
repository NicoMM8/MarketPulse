import { Newspaper } from "lucide-react";
import { EmptyState } from "../components/shared/EmptyState";

export function NewsExplorerView() {
  return (
    <EmptyState
      icon={Newspaper}
      title="Aún no se muestran noticias"
      message="Desde aquí se podrán consultar las noticias descargadas, lanzar el scraper y analizar artículos."
    />
  );
}
