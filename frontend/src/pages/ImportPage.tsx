import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Download, FileWarning, Upload } from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch, getImportErrorsUrl } from '../lib/api';

interface PreviewResponse {
  import_id: number;
  filename: string;
  status: string;
  headers: string[];
  counts: { dataset_type: string; total_rows: number; valid_rows: number; error_rows: number };
  errors_preview: { row_number: number; errors: string }[];
}

export function ImportPage() {
  const { workspace } = useWorkspace();
  const queryClient = useQueryClient();
  const [datasetType, setDatasetType] = useState<'batches' | 'complaints'>('batches');
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [commitMsg, setCommitMsg] = useState('');

  const historyQuery = useQuery({
    queryKey: ['imports', workspace?.id],
    queryFn: () =>
      apiFetch<
        { id: number; filename: string; status: string; counts: Record<string, number>; created_at: string }[]
      >(`/api/imports?workspace_id=${workspace!.id}`),
    enabled: !!workspace,
  });

  const previewMut = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append('workspace_id', String(workspace!.id));
      fd.append('dataset_type', datasetType);
      fd.append('file', file!);
      return apiFetch<PreviewResponse>('/api/imports/preview', { method: 'POST', body: fd });
    },
    onSuccess: (res) => {
      setPreview(res);
      setCommitMsg('');
      queryClient.invalidateQueries({ queryKey: ['imports'] });
    },
  });

  const commitMut = useMutation({
    mutationFn: (importId: number) =>
      apiFetch<{ import_id: number; status: string; counts: Record<string, number> }>(
        `/api/imports/${importId}/commit`,
        { method: 'POST' }
      ),
    onSuccess: (res) => {
      setCommitMsg(`Committed ${res.counts.inserted_rows || 0} valid rows into workspace.`);
      queryClient.invalidateQueries({ queryKey: ['imports'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      queryClient.invalidateQueries({ queryKey: ['complaints'] });
    },
  });

  const downloadSample = (type: 'batches' | 'complaints') => {
    const csv =
      type === 'batches'
        ? 'batch_id,product_id,customer_id,line_id,supplier_id,shift,dispatch_date,units_dispatched,temp_deviation_z,moisture_deviation_z,weight_deviation_pct,seal_defect_pct,storage_days,test_result\nSAMPLE-B-01,P01,C001,L01,S01,A,2026-11-25,1000,0.1,0.2,0.3,0.2,5,PASS\n'
        : 'complaint_id,batch_id,complaint_date,customer_id,product_id,category,complaint_text,severity,suspected_root_cause\nSAMPLE-C-01,,2026-11-28,C001,P01,Packaging,Seal integrity issue observed.,Medium,Sealing variation\n';
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `sample_${type}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Data Import (CSV / XLSX)</h1>
          <p className="text-xs text-slate-500">
            Preview, row-level validation, error CSV download, and transactional commit. Separate synthetic and real workspaces.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <button
            type="button"
            onClick={() => downloadSample('batches')}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" /> Sample Batches CSV
          </button>
          <button
            type="button"
            onClick={() => downloadSample('complaints')}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" /> Sample Complaints CSV
          </button>
        </div>
      </div>

      {/* Upload & Preview Box */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          <div>
            <label className="block font-medium text-slate-700 mb-1">Dataset Type</label>
            <select
              value={datasetType}
              onChange={(e) => setDatasetType(e.target.value as 'batches' | 'complaints')}
              className="rounded-lg border border-slate-300 px-3 py-1.5 bg-white"
            >
              <option value="batches">Batches (Pre-dispatch + optional outcomes)</option>
              <option value="complaints">Complaints</option>
            </select>
          </div>
          <div className="flex-1 min-w-[240px]">
            <label className="block font-medium text-slate-700 mb-1">Upload CSV or XLSX</label>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-slate-100 file:text-slate-700 hover:file:bg-slate-200"
            />
          </div>
          <div className="pt-5">
            <button
              type="button"
              disabled={!file || !workspace || previewMut.isPending}
              onClick={() => previewMut.mutate()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 text-white font-semibold hover:bg-teal-700 disabled:opacity-50"
            >
              <Upload className="h-3.5 w-3.5" />
              {previewMut.isPending ? 'Validating...' : 'Validate & Preview'}
            </button>
          </div>
        </div>

        {previewMut.isError && (
          <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800">
            {(previewMut.error as Error).message}
          </div>
        )}

        {preview && (
          <div className="border-t border-slate-200 pt-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex gap-4">
                <span>Total Rows: <strong>{preview.counts.total_rows}</strong></span>
                <span className="text-emerald-700">Valid: <strong>{preview.counts.valid_rows}</strong></span>
                <span className="text-rose-700">Errors: <strong>{preview.counts.error_rows}</strong></span>
              </div>
              <div className="flex gap-2">
                {preview.counts.error_rows > 0 && (
                  <a
                    href={getImportErrorsUrl(preview.import_id)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-rose-300 text-rose-700 hover:bg-rose-50"
                  >
                    <FileWarning className="h-3.5 w-3.5" /> Download Error CSV
                  </a>
                )}
                <button
                  type="button"
                  disabled={preview.counts.valid_rows === 0 || commitMut.isPending}
                  onClick={() => commitMut.mutate(preview.import_id)}
                  className="px-4 py-1.5 rounded-lg bg-slate-900 text-white font-semibold hover:bg-slate-800 disabled:opacity-50"
                >
                  {commitMut.isPending ? 'Committing...' : `Commit ${preview.counts.valid_rows} Valid Rows`}
                </button>
              </div>
            </div>

            {commitMsg && (
              <div className="flex items-center gap-1.5 text-emerald-700 font-medium">
                <CheckCircle2 className="h-4 w-4" /> {commitMsg}
              </div>
            )}

            {preview.errors_preview.length > 0 && (
              <div className="bg-rose-50 border border-rose-200 rounded-lg p-3 space-y-1 max-h-48 overflow-y-auto">
                <div className="font-semibold text-rose-900">Row Validation Errors (first 25):</div>
                {preview.errors_preview.map((e, idx) => (
                  <div key={idx} className="text-rose-800">
                    Row {e.row_number}: {e.errors}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Import History */}
      <div className="bg-white rounded-xl border border-slate-200 p-5">
        <h2 className="text-sm font-bold text-slate-900 mb-3">Import Audit History</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left border-collapse">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="py-2 px-3">ID</th>
                <th className="py-2 px-3">Filename</th>
                <th className="py-2 px-3">Status</th>
                <th className="py-2 px-3">Counts</th>
                <th className="py-2 px-3">Timestamp</th>
              </tr>
            </thead>
            <tbody>
              {(historyQuery.data || []).map((j) => (
                <tr key={j.id} className="border-b border-slate-100">
                  <td className="py-2 px-3 font-mono">#{j.id}</td>
                  <td className="py-2 px-3 font-medium">{j.filename}</td>
                  <td className="py-2 px-3">{j.status}</td>
                  <td className="py-2 px-3 font-mono text-[11px]">{JSON.stringify(j.counts)}</td>
                  <td className="py-2 px-3 text-slate-500">{new Date(j.created_at).toLocaleString()}</td>
                </tr>
              ))}
              {historyQuery.data?.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-400">
                    No manual imports yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
