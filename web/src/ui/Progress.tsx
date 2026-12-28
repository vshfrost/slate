export function Progress({ label, value, className = "" }: { label: string; value: number; className?: string }) {
  const percent = Math.min(100, Math.max(0, Math.round(value)));
  return (
    <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}
      className={`h-2 w-full overflow-hidden rounded-full bg-secondary ${className}`}>
      <div className="h-full rounded-full bg-accent-light transition-[width] duration-300" style={{ width: `${String(percent)}%` }} />
    </div>
  );
}
