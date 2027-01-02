import { useEffect, useState } from "react";
import { AppLayout } from "./components/layout/AppLayout";
import { isViewId, type ViewId } from "./components/layout/navigation";
import { AnalysesHistoryView } from "./views/AnalysesHistoryView";
import { DashboardView } from "./views/DashboardView";
import { NewsExplorerView } from "./views/NewsExplorerView";
import { RagAssistantView } from "./views/RagAssistantView";

// guardo la vista en el hash (#/news, #/rag...) para no perderla al recargar
function getInitialView(): ViewId {
  const hash = window.location.hash.replace("#/", "");
  return isViewId(hash) ? hash : "dashboard";
}

function renderView(view: ViewId) {
  switch (view) {
    case "news":
      return <NewsExplorerView />;
    case "rag":
      return <RagAssistantView />;
    case "analyses":
      return <AnalysesHistoryView />;
    default:
      return <DashboardView />;
  }
}

function App() {
  const [activeView, setActiveView] = useState<ViewId>(getInitialView);

  useEffect(() => {
    const onHashChange = () => setActiveView(getInitialView());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const handleNavigate = (view: ViewId) => {
    setActiveView(view);
    window.location.hash = `#/${view}`;
  };

  return (
    <AppLayout activeView={activeView} onNavigate={handleNavigate}>
      {renderView(activeView)}
    </AppLayout>
  );
}

export default App;
