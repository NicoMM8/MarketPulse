import {
  History,
  LayoutDashboard,
  MessageSquareText,
  Newspaper,
  type LucideIcon,
} from "lucide-react";

export type ViewId = "dashboard" | "news" | "rag" | "analyses";

export interface NavItem {
  id: ViewId;
  label: string;
  description: string;
  icon: LucideIcon;
}

export const NAV_ITEMS: NavItem[] = [
  {
    id: "dashboard",
    label: "Resumen",
    description: "Evolución del sentimiento y métricas de las noticias analizadas.",
    icon: LayoutDashboard,
  },
  {
    id: "news",
    label: "Noticias",
    description: "Noticias descargadas de Yahoo Finance e Investing.com.",
    icon: Newspaper,
  },
  {
    id: "rag",
    label: "Consulta RAG",
    description: "Preguntas en lenguaje natural sobre las noticias guardadas.",
    icon: MessageSquareText,
  },
  {
    id: "analyses",
    label: "Historial",
    description: "Análisis de sentimiento guardados en la base de datos.",
    icon: History,
  },
];

export function isViewId(value: string): value is ViewId {
  return NAV_ITEMS.some((item) => item.id === value);
}
