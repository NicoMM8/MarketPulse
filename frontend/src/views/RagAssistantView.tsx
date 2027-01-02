import { MessageSquareText } from "lucide-react";
import { EmptyState } from "../components/shared/EmptyState";

export function RagAssistantView() {
  return (
    <EmptyState
      icon={MessageSquareText}
      title="Consulta RAG en preparación"
      message="Aquí se podrán hacer preguntas sobre un valor y consultar el sentimiento calculado a partir de las noticias guardadas."
    />
  );
}
