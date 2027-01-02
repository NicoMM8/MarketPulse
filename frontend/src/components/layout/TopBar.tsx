import type { ReactNode } from "react";
import { Menu } from "lucide-react";

interface TopBarProps {
  title: string;
  subtitle?: string;
  onOpenMenu: () => void;
  actions?: ReactNode;
}

export function TopBar({ title, subtitle, onOpenMenu, actions }: TopBarProps) {
  return (
    <header className="sticky top-0 z-30 flex min-h-14 shrink-0 items-center gap-3 border-b border-zinc-200 bg-white px-5 py-2.5 sm:px-8">
      <button
        type="button"
        onClick={onOpenMenu}
        aria-label="Abrir menú"
        className="-ml-1.5 rounded-md p-1.5 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-400 lg:hidden"
      >
        <Menu className="h-5 w-5" aria-hidden="true" />
      </button>
      <div className="min-w-0 leading-tight">
        <h1 className="text-sm font-semibold text-zinc-900">{title}</h1>
        {subtitle && <p className="text-xs text-zinc-500">{subtitle}</p>}
      </div>
      {actions && <div className="ml-auto flex items-center gap-3">{actions}</div>}
    </header>
  );
}
