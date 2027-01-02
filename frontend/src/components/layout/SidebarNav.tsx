import { X } from "lucide-react";
import { NAV_ITEMS, type ViewId } from "./navigation";

interface SidebarNavProps {
  activeView: ViewId;
  onNavigate: (view: ViewId) => void;
  onClose?: () => void;
}

export function SidebarNav({ activeView, onNavigate, onClose }: SidebarNavProps) {
  return (
    <>
      <div className="flex h-14 shrink-0 items-center justify-between gap-2 border-b border-zinc-200 px-4">
        <div className="flex items-baseline gap-2">
          <span className="text-sm font-semibold tracking-tight text-zinc-900">MarketPulse</span>
          <span className="font-mono text-[11px] text-zinc-400">v0.2</span>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar menú"
            className="rounded-md p-1 text-zinc-500 hover:bg-zinc-200/60 hover:text-zinc-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-400"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </div>

      <nav aria-label="Navegación principal" className="flex-1 overflow-y-auto px-2.5 py-3">
        <ul className="space-y-0.5">
          {NAV_ITEMS.map((item) => {
            const active = item.id === activeView;
            const Icon = item.icon;
            return (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => onNavigate(item.id)}
                  aria-current={active ? "page" : undefined}
                  className={`flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-400 ${
                    active
                      ? "bg-zinc-200/75 font-medium text-zinc-950"
                      : "text-zinc-600 hover:bg-zinc-200/45 hover:text-zinc-900"
                  }`}
                >
                  <Icon
                    className={`h-4 w-4 shrink-0 ${active ? "text-zinc-900" : "text-zinc-400"}`}
                    aria-hidden="true"
                  />
                  {item.label}
                </button>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="shrink-0 border-t border-zinc-200 px-4 py-3 text-xs text-zinc-400">
        TFG - Universidad de Burgos
      </div>
    </>
  );
}
