export function StatusBadge({
  tone,
  children,
}: {
  tone: 'green' | 'amber' | 'red' | 'slate' | 'teal';
  children: React.ReactNode;
}) {
  const styles = {
    green: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    amber: 'bg-amber-50 text-amber-800 border-amber-200',
    red: 'bg-rose-50 text-rose-800 border-rose-200',
    slate: 'bg-slate-100 text-slate-700 border-slate-200',
    teal: 'bg-teal-50 text-teal-800 border-teal-200',
  }[tone];

  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium border ${styles}`}>
      {children}
    </span>
  );
}
