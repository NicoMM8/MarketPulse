import { Activity } from "lucide-react";

function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex items-center justify-center p-6">
      <div className="max-w-md w-full bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
        <div className="flex items-center gap-3 mb-2">
          <div className="p-2 rounded-lg bg-blue-50 text-blue-600">
            <Activity className="w-5 h-5" />
          </div>
          <h1 className="text-xl font-semibold">MarketPulse</h1>
        </div>
        <p className="text-sm text-slate-500">
          Panel de inteligencia financiera y análisis de sentimiento en construcción.
        </p>
      </div>
    </div>
  );
}

export default App;
