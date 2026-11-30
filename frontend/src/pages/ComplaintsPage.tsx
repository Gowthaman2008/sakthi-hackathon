import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Plus, Search, Sparkles, X } from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch, getExportUrl } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';
import type { ComplaintItem } from '../types/api';

const CATEGORIES = [
  'Quality deviation',
  'Physical defect',
  'Packaging',
  'Contamination / foreign matter',
  'Infestation',
  'Sensory characteristics',
  'Weight / quantity',
  'Process defect',
  'Customer-specific concern',
];

export function ComplaintsPage() {
  const { workspace, filters } = useWorkspace();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [selected, setSelected] = useState<ComplaintItem | null>(null);
  const [showAdd, setShowAdd] = useState(false);

  // Add complaint form state
  const [form, setForm] = useState({
    complaint_date: '2025-11-01',
    customer_code: 'C003',
    product_code: 'P04',
    category: 'Packaging',
    complaint_text: '',
    severity: 'High' as 'Low' | 'Medium' | 'High',
    suspected_root_cause: 'Sealing variation',
  });
  const [classifyResult, setClassifyResult] = useState<{
    predicted_category: string;
    confidence: number;
    needs_review: boolean;
    top_3: { category: string; confidence: number }[];
  } | null>(null);

  const qs = new URLSearchParams({
    workspace_id: String(workspace?.id || 1),
    page: String(page),
    page_size: '20',
  });
  if (search) qs.set('search', search);
  if (categoryFilter) qs.set('category', categoryFilter);
  if (filters.product) qs.set('product', filters.product);
  if (filters.from) qs.set('from', filters.from);
  if (filters.to) qs.set('to', filters.to);

  const listQuery = useQuery({
    queryKey: ['complaints', workspace?.id, page, search, categoryFilter, filters],
    queryFn: () =>
      apiFetch<{ total: number; items: ComplaintItem[] }>(`/api/complaints?${qs.toString()}`),
    enabled: !!workspace,
  });

  const classifyMut = useMutation({
    mutationFn: (text: string) =>
      apiFetch<typeof classifyResult>('/api/classify', {
        method: 'POST',
        body: JSON.stringify({ workspace_id: workspace!.id, complaint_text: text }),
      }),
    onSuccess: (res) => {
      setClassifyResult(res);
      if (res?.predicted_category) {
        setForm((f) => ({ ...f, category: res.predicted_category }));
      }
    },
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch('/api/complaints', {
        method: 'POST',
        body: JSON.stringify({ workspace_id: workspace!.id, ...form }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['complaints'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      queryClient.invalidateQueries({ queryKey: ['pareto-overview'] });
      setShowAdd(false);
      setForm({ ...form, complaint_text: '' });
      setClassifyResult(null);
    },
  });

  const verifyMut = useMutation({
    mutationFn: ({ id, verified }: { id: number; verified: boolean }) =>
      apiFetch(`/api/complaints/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ root_cause_verified: verified }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['complaints'] });
      if (selected) setSelected({ ...selected, root_cause_verified: !selected.root_cause_verified });
    },
  });

  const items = listQuery.data?.items || [];
  const total = listQuery.data?.total || 0;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Complaints &amp; NLP Classification</h1>
          <p className="text-xs text-slate-500">
            Browse historical complaints, classify new reports with TF-IDF + LogisticRegression, and override categories.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {workspace && (
            <a
              href={getExportUrl(workspace.id, { from: filters.from, to: filters.to, product: filters.product })}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> Export CSV
            </a>
          )}
          <button
            type="button"
            onClick={() => setShowAdd(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-700"
          >
            <Plus className="h-3.5 w-3.5" /> Add Complaint
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-3 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search complaint ID, text, or suspected cause..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
        </div>
        <select
          value={categoryFilter}
          onChange={(e) => {
            setCategoryFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
        >
          <option value="">All Categories</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <span className="text-xs text-slate-500">Showing {items.length} of {total.toLocaleString()}</span>
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left border-collapse">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="py-2.5 px-3 font-semibold">ID</th>
                <th className="py-2.5 px-3 font-semibold">Date</th>
                <th className="py-2.5 px-3 font-semibold">Product</th>
                <th className="py-2.5 px-3 font-semibold">Customer</th>
                <th className="py-2.5 px-3 font-semibold">Category</th>
                <th className="py-2.5 px-3 font-semibold">Severity</th>
                <th className="py-2.5 px-3 font-semibold">Cause Status</th>
                <th className="py-2.5 px-3 font-semibold">Action Status</th>
              </tr>
            </thead>
            <tbody>
              {listQuery.isLoading ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-400">
                    Loading complaints...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-400">
                    No complaints match the current filters.
                  </td>
                </tr>
              ) : (
                items.map((c) => (
                  <tr
                    key={c.id}
                    onClick={() => setSelected(c)}
                    className="border-b border-slate-100 hover:bg-slate-50 cursor-pointer"
                  >
                    <td className="py-2.5 px-3 font-mono font-medium text-teal-800">{c.external_complaint_id}</td>
                    <td className="py-2.5 px-3 text-slate-600">{c.complaint_date}</td>
                    <td className="py-2.5 px-3 font-medium">{c.product_code}</td>
                    <td className="py-2.5 px-3 text-slate-600">{c.customer_code}</td>
                    <td className="py-2.5 px-3">{c.category}</td>
                    <td className="py-2.5 px-3">
                      <StatusBadge tone={c.severity === 'High' ? 'red' : c.severity === 'Medium' ? 'amber' : 'slate'}>
                        {c.severity}
                      </StatusBadge>
                    </td>
                    <td className="py-2.5 px-3">
                      <StatusBadge tone={c.root_cause_verified ? 'green' : 'amber'}>
                        {c.root_cause_verified ? 'Verified' : 'Suspected'}
                      </StatusBadge>
                    </td>
                    <td className="py-2.5 px-3">
                      <StatusBadge
                        tone={
                          c.action_effectiveness === 'Effective'
                            ? 'green'
                            : c.action_effectiveness === 'Ineffective'
                            ? 'red'
                            : 'slate'
                        }
                      >
                        {c.action_effectiveness}
                      </StatusBadge>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="px-4 py-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="px-3 py-1 rounded border border-slate-300 disabled:opacity-40"
          >
            Previous
          </button>
          <span>Page {page}</span>
          <button
            type="button"
            disabled={page * 20 >= total}
            onClick={() => setPage((p) => p + 1)}
            className="px-3 py-1 rounded border border-slate-300 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>

      {/* Add Complaint Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 max-w-lg w-full p-5 space-y-4 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900">Add &amp; Classify Complaint</h2>
              <button type="button" onClick={() => setShowAdd(false)} className="text-slate-400 hover:text-slate-700">
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Complaint Text</label>
                <textarea
                  rows={3}
                  value={form.complaint_text}
                  onChange={(e) => setForm({ ...form, complaint_text: e.target.value })}
                  placeholder="e.g., Seal integrity issue observed on pallet delivery; customer requested investigation."
                  className="w-full rounded-lg border border-slate-300 p-2 text-xs"
                />
                <div className="mt-1.5 flex items-center justify-between">
                  <button
                    type="button"
                    disabled={form.complaint_text.trim().length < 3 || classifyMut.isPending}
                    onClick={() => classifyMut.mutate(form.complaint_text)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-slate-800 text-white text-xs font-medium hover:bg-slate-900 disabled:opacity-50"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    {classifyMut.isPending ? 'Classifying...' : 'Auto-Classify Text (TF-IDF)'}
                  </button>
                  {classifyResult && (
                    <span className="text-[11px] text-slate-600">
                      Top: <strong>{classifyResult.predicted_category}</strong> ({(classifyResult.confidence * 100).toFixed(1)}%)
                      {classifyResult.needs_review && ' — Needs review'}
                    </span>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Category (Overrideable)</label>
                  <select
                    value={form.category}
                    onChange={(e) => setForm({ ...form, category: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 p-1.5 bg-white"
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Severity</label>
                  <select
                    value={form.severity}
                    onChange={(e) => setForm({ ...form, severity: e.target.value as 'Low' | 'Medium' | 'High' })}
                    className="w-full rounded-lg border border-slate-300 p-1.5 bg-white"
                  >
                    <option value="Low">Low</option>
                    <option value="Medium">Medium</option>
                    <option value="High">High</option>
                  </select>
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Product Code</label>
                  <input
                    value={form.product_code}
                    onChange={(e) => setForm({ ...form, product_code: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 p-1.5"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Customer Code</label>
                  <input
                    value={form.customer_code}
                    onChange={(e) => setForm({ ...form, customer_code: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 p-1.5"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Complaint Date</label>
                  <input
                    type="date"
                    value={form.complaint_date}
                    onChange={(e) => setForm({ ...form, complaint_date: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 p-1.5"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Suspected Root Cause</label>
                  <input
                    value={form.suspected_root_cause}
                    onChange={(e) => setForm({ ...form, suspected_root_cause: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 p-1.5"
                  />
                </div>
              </div>

              {createMut.isError && (
                <div className="text-rose-600 text-xs">{(createMut.error as Error).message}</div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAdd(false)}
                  className="px-3 py-1.5 rounded-lg border border-slate-300 text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={createMut.isPending || form.complaint_text.trim().length < 3}
                  onClick={() => createMut.mutate()}
                  className="px-4 py-1.5 rounded-lg bg-teal-600 text-white font-semibold hover:bg-teal-700 disabled:opacity-50"
                >
                  {createMut.isPending ? 'Saving...' : 'Save Complaint'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Detail Drawer */}
      {selected && (
        <div className="fixed inset-y-0 right-0 z-50 w-full max-w-md bg-white border-l border-slate-200 shadow-2xl p-5 overflow-y-auto space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">{selected.external_complaint_id}</h2>
            <button type="button" onClick={() => setSelected(null)} className="text-slate-400 hover:text-slate-700">
              <X className="h-5 w-5" />
            </button>
          </div>
          <div className="space-y-3 text-xs">
            <div className="flex flex-wrap gap-2">
              <StatusBadge tone="teal">{selected.category}</StatusBadge>
              <StatusBadge tone={selected.root_cause_verified ? 'green' : 'amber'}>
                {selected.root_cause_verified ? 'Root Cause Verified' : 'Suspected Hypothesis'}
              </StatusBadge>
            </div>
            <div>
              <div className="font-semibold text-slate-700">Report Text</div>
              <p className="mt-1 p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-slate-800">
                {selected.complaint_text}
              </p>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div><span className="text-slate-500">Product:</span> <strong>{selected.product_code}</strong></div>
              <div><span className="text-slate-500">Customer:</span> <strong>{selected.customer_code}</strong></div>
              <div><span className="text-slate-500">Batch:</span> <strong>{selected.external_batch_id || 'Unlinked'}</strong></div>
              <div><span className="text-slate-500">Line:</span> <strong>{selected.line_id || 'Unknown'}</strong></div>
            </div>
            <div>
              <div className="font-semibold text-slate-700">Suspected Root Cause</div>
              <p className="text-slate-800 mt-0.5">{selected.suspected_root_cause}</p>
            </div>
            <div>
              <div className="font-semibold text-slate-700">Corrective Action</div>
              <p className="text-slate-800 mt-0.5">{selected.corrective_action || 'None recorded'}</p>
            </div>
            <div className="pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => verifyMut.mutate({ id: selected.id, verified: !selected.root_cause_verified })}
                className="w-full py-2 rounded-lg border border-teal-600 text-teal-700 font-semibold hover:bg-teal-50"
              >
                {selected.root_cause_verified ? 'Mark as Suspected (Unverify)' : 'Verify Root Cause (QA Review)'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
