import { type ReactNode, type ButtonHTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2, AlertTriangle, Inbox } from "lucide-react";
import { cn } from "../lib/utils";

const button = cva(
  "inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition-colors disabled:opacity-50 disabled:pointer-events-none",
  {
    variants: {
      variant: {
        primary: "bg-pit-red text-white hover:bg-red-600",
        ghost: "bg-pit-raised text-white border border-pit-line hover:border-pit-red",
      },
    },
    defaultVariants: { variant: "primary" },
  },
);
export function Button({ className, variant, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button>) {
  return <button className={cn(button({ variant }), className)} {...p} />;
}

export function Card({ title, right, children, className }: { title?: string; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("rounded-lg border border-pit-line bg-pit-panel p-4", className)}>
      {(title || right) && (
        <header className="mb-3 flex items-center justify-between gap-2">
          {title && <h3 className="text-xs font-semibold uppercase tracking-widest text-pit-mute">{title}</h3>}
          {right}
        </header>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="rounded-lg border border-pit-line bg-pit-panel p-4">
      <div className="text-xs uppercase tracking-widest text-pit-mute">{label}</div>
      <div className="mono mt-1 text-2xl font-semibold">{value}</div>
      {sub && <div className="mt-1 text-xs text-pit-mute">{sub}</div>}
    </div>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "red" | "amber" | "green" }) {
  const t = { neutral: "border-pit-line text-pit-mute", red: "border-pit-red text-pit-red", amber: "border-amber-500 text-amber-400", green: "border-emerald-500 text-emerald-400" }[tone];
  return <span className={cn("inline-block rounded border px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide", t)}>{children}</span>;
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 p-6 text-sm text-pit-mute">
      <Loader2 className="h-4 w-4 animate-spin" /> {label}…
    </div>
  );
}
export function ErrorState({ error }: { error: unknown }) {
  return (
    <div role="alert" className="flex items-start gap-2 rounded-lg border border-pit-red/60 bg-pit-red/10 p-4 text-sm">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-pit-red" />
      <span>{error instanceof Error ? error.message : String(error)}</span>
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-center gap-2 rounded-lg border border-dashed border-pit-line p-6 text-sm text-pit-mute">
      <Inbox className="h-4 w-4" /> {children}
    </div>
  );
}

export function PageHeader({ title, sub, right }: { title: string; sub?: string; right?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {sub && <p className="mt-1 max-w-3xl text-sm text-pit-mute">{sub}</p>}
      </div>
      {right}
    </div>
  );
}

export function Select({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: { value: string; label: string }[] }) {
  return (
    <label className="flex flex-col gap-1 text-xs uppercase tracking-widest text-pit-mute">
      {label}
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} className="normal-case tracking-normal">
        {options.map((o) => (
          <option key={o.value} value={o.value}>{o.label}</option>
        ))}
      </select>
    </label>
  );
}

/** Wrap a query result: spinner, error, or children(data). */
export function Async<T>({ q, children }: { q: { isLoading: boolean; error: unknown; data: T | undefined }; children: (d: T) => ReactNode }) {
  if (q.isLoading) return <Spinner />;
  if (q.error) return <ErrorState error={q.error} />;
  if (q.data === undefined) return <Empty>No data.</Empty>;
  return <>{children(q.data)}</>;
}
