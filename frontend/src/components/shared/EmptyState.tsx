import type { LucideIcon } from "lucide-react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  message: string;
}

export function EmptyState({ icon: Icon, title, message }: EmptyStateProps) {
  return (
    <section className="max-w-xl rounded-md border border-zinc-200 bg-zinc-50/70 px-4 py-3.5">
      <div className="flex items-start gap-3">
        <Icon className="mt-0.5 h-4 w-4 shrink-0 text-zinc-400" aria-hidden="true" />
        <div>
          <h2 className="text-sm font-medium text-zinc-900">{title}</h2>
          <p className="mt-0.5 text-sm text-zinc-600">{message}</p>
        </div>
      </div>
    </section>
  );
}
