import { useEffect, useState, type ReactNode } from "react";
import { NAV_ITEMS, type ViewId } from "./navigation";
import { SidebarNav } from "./SidebarNav";
import { TopBar } from "./TopBar";

interface AppLayoutProps {
  activeView: ViewId;
  onNavigate: (view: ViewId) => void;
  children: ReactNode;
}

export function AppLayout({ activeView, onNavigate, children }: AppLayoutProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const current = NAV_ITEMS.find((item) => item.id === activeView) ?? NAV_ITEMS[0];

  // cerrar menu movil con Escape
  useEffect(() => {
    if (!menuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [menuOpen]);

  const handleNavigate = (view: ViewId) => {
    onNavigate(view);
    setMenuOpen(false);
  };

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[216px_1fr]">
      <aside className="hidden border-r border-zinc-200 bg-zinc-50 lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col">
        <SidebarNav activeView={activeView} onNavigate={handleNavigate} />
      </aside>

      {menuOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="absolute inset-0 bg-zinc-900/30"
            onClick={() => setMenuOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative flex h-full w-60 flex-col border-r border-zinc-200 bg-zinc-50 shadow-lg">
            <SidebarNav
              activeView={activeView}
              onNavigate={handleNavigate}
              onClose={() => setMenuOpen(false)}
            />
          </aside>
        </div>
      )}

      <div className="flex min-h-screen min-w-0 flex-col">
        <TopBar
          title={current.label}
          subtitle={current.description}
          onOpenMenu={() => setMenuOpen(true)}
        />
        <main className="flex-1 bg-white px-5 py-6 sm:px-8">{children}</main>
      </div>
    </div>
  );
}
