import { AlertTriangle } from 'lucide-react';

export function SyntheticBanner({ dataOrigin }: { dataOrigin?: 'SYNTHETIC' | 'REAL' }) {
  if (dataOrigin === 'REAL') {
    return (
      <div className="bg-teal-50 border-b border-teal-200 px-4 py-2 text-xs text-teal-900 flex items-center justify-between">
        <span className="font-semibold">REAL PILOT WORKSPACE — Authenticated plant records required for production decisions.</span>
        <span className="text-teal-700">Separate from synthetic demo data</span>
      </div>
    );
  }

  return (
    <div
      role="status"
      aria-label="Synthetic demo data notice"
      className="bg-amber-50 border-b border-amber-300 px-4 py-2 text-xs text-amber-950 flex flex-wrap items-center justify-between gap-2"
    >
      <div className="flex items-center gap-2">
        <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" />
        <span>
          <strong className="font-semibold">SYNTHETIC DEMO DATA:</strong> Simulated ABT-CPD prototype records (9,500
          batches, 1,877 complaints, 2007–2025). No actual company data or industrial validation.
        </span>
      </div>
      <span className="font-medium text-amber-800">QA review required for all decisions</span>
    </div>
  );
}
