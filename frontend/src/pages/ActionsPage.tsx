import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckSquare, Plus, X } from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';
import type { ActionItem } from '../types/api';

const STATUS_TONE: Record<ActionItem['status'], 'amber' | 'teal' | 'green' | 'red' | 'slate'> = {
  pending: 'amber',
  qa_approved: 'teal',
  in_progress: 'teal',
  completed: 'green',
  effectiveness_reviewed: 'green',
  rejected: 'red',
};

export function ActionsPage() {
  const { workspace } = useWorkspace();
  const queryClient = useQueryClient();
  const [showNew, setShowNew] = useState(false);
  const [newForm, setNewForm] = useState({
    owner: 'QA Engineer',
    due_date: new Date(Date.now() + 7 * 86400_000).toISOString().slice(0, 10),
    type: 'Preventive QA Check',
    recommendation: '',
  });
  const [rejectModal, setRejectModal] = useState<{ id: number; notes: string } | null>(null);
  const [reviewModal, setReviewModal] = useState<{
    id: number;
    effectiveness: 'Effective' | 'Ineffective';
    notes: string;
  } | null>(null);

  const actionsQuery = useQuery({
    queryKey: ['actions', workspace?.id],
    queryFn: () => apiFetch<{ items: ActionItem[] }>(`/api/actions?workspace_id=${workspace!.id}`),
    enabled: !!workspace,
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch('/api/actions', {
        method: 'POST',
        body: JSON.stringify({ workspace_id: workspace!.id, ...newForm }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['actions'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      setShowNew(false);
      setNewForm({ ...newForm, recommendation: '' });
    },
  });

  const patchMut = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) =>
      apiFetch(`/api/actions/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['actions'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      setRejectModal(null);
    },
  });

  const reviewMut = useMutation({
    mutationFn: ({ id, effectiveness, notes }: { id: number; effectiveness: string; notes: string }) =>
      apiFetch(`/api/actions/${id}/review-effectiveness`, {
        method: 'POST',
        body: JSON.stringify({ effectiveness, notes }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['actions'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      setReviewModal(null);
    },
  });

  const items = actionsQuery.data?.items || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Corrective &amp; Preventive Actions (CAPA)</h1>
          <p className="text-xs text-slate-500">
            Workflow: Pending → QA Approved → In Progress → Completed → Effectiveness Reviewed. No automatic release or effectiveness claims.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowNew(true)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700"
        >
          <Plus className="h-3.5 w-3.5" /> New QA Action
        </button>
      </div>

      {items.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-500">
          <CheckSquare className="h-7 w-7 text-slate-400 mx-auto mb-2" />
          No corrective actions yet. Create one from Risk Predictor or using the button above.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((a) => (
            <div key={a.id} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1 max-w-2xl">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-slate-500">#{a.id}</span>
                    <StatusBadge tone={STATUS_TONE[a.status]}>{a.status.replace('_', ' ').toUpperCase()}</StatusBadge>
                    {a.effectiveness && (
                      <StatusBadge tone={a.effectiveness === 'Effective' ? 'green' : 'red'}>
                        {a.effectiveness}
                      </StatusBadge>
                    )}
                    <span className="text-sm font-bold text-slate-900">{a.type}</span>
                  </div>
                  <p className="text-xs text-slate-700">{a.recommendation}</p>
                  <div className="text-[11px] text-slate-500">
                    Owner: <strong>{a.owner}</strong>
                    {a.due_date && ` • Due: ${a.due_date}`}
                    {a.alert_id && ` • Linked Alert #${a.alert_id}`}
                  </div>
                  {a.notes && <div className="text-[11px] text-slate-600 bg-slate-50 p-2 rounded">Notes: {a.notes}</div>}
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  {a.status === 'pending' && (
                    <>
                      <button
                        type="button"
                        onClick={() => patchMut.mutate({ id: a.id, body: { status: 'qa_approved', qa_decision: 'approved' } })}
                        className="px-3 py-1.5 rounded-lg bg-teal-600 text-white font-semibold hover:bg-teal-700"
                      >
                        QA Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => setRejectModal({ id: a.id, notes: '' })}
                        className="px-3 py-1.5 rounded-lg border border-rose-300 text-rose-700 font-medium hover:bg-rose-50"
                      >
                        Reject
                      </button>
                    </>
                  )}
                  {a.status === 'qa_approved' && (
                    <button
                      type="button"
                      onClick={() => patchMut.mutate({ id: a.id, body: { status: 'in_progress' } })}
                      className="px-3 py-1.5 rounded-lg bg-slate-800 text-white font-semibold hover:bg-slate-900"
                    >
                      Start Work
                    </button>
                  )}
                  {(a.status === 'qa_approved' || a.status === 'in_progress') && (
                    <button
                      type="button"
                      onClick={() => patchMut.mutate({ id: a.id, body: { status: 'completed' } })}
                      className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-semibold hover:bg-emerald-700"
                    >
                      Mark Completed
                    </button>
                  )}
                  {a.status === 'completed' && (
                    <button
                      type="button"
                      onClick={() => setReviewModal({ id: a.id, effectiveness: 'Effective', notes: '' })}
                      className="px-3 py-1.5 rounded-lg bg-teal-700 text-white font-semibold hover:bg-teal-800"
                    >
                      Review Effectiveness
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* New Action Modal */}
      {showNew && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 max-w-md w-full p-5 space-y-4 shadow-xl text-xs">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900">Create QA Action</h2>
              <button type="button" onClick={() => setShowNew(false)}><X className="h-5 w-5 text-slate-400" /></button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Owner</label>
                <input
                  value={newForm.owner}
                  onChange={(e) => setNewForm({ ...newForm, owner: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 p-1.5"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Due Date</label>
                <input
                  type="date"
                  value={newForm.due_date}
                  onChange={(e) => setNewForm({ ...newForm, due_date: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 p-1.5"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Action Type</label>
                <input
                  value={newForm.type}
                  onChange={(e) => setNewForm({ ...newForm, type: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 p-1.5"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Recommendation / Check</label>
                <textarea
                  rows={3}
                  value={newForm.recommendation}
                  onChange={(e) => setNewForm({ ...newForm, recommendation: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 p-2"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setShowNew(false)} className="px-3 py-1.5 rounded border border-slate-300">Cancel</button>
                <button
                  type="button"
                  disabled={newForm.recommendation.trim().length < 3 || createMut.isPending}
                  onClick={() => createMut.mutate()}
                  className="px-4 py-1.5 rounded bg-teal-600 text-white font-semibold disabled:opacity-50"
                >
                  Create
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Reject Modal */}
      {rejectModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 max-w-md w-full p-5 space-y-3 text-xs">
            <h2 className="text-base font-bold text-slate-900">Reject QA Action (Reason Required)</h2>
            <textarea
              rows={3}
              placeholder="Enter QA reason for rejection..."
              value={rejectModal.notes}
              onChange={(e) => setRejectModal({ ...rejectModal, notes: e.target.value })}
              className="w-full rounded-lg border border-slate-300 p-2"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setRejectModal(null)} className="px-3 py-1.5 rounded border border-slate-300">Cancel</button>
              <button
                type="button"
                disabled={!rejectModal.notes.trim()}
                onClick={() =>
                  patchMut.mutate({
                    id: rejectModal.id,
                    body: { status: 'rejected', qa_decision: 'rejected', notes: rejectModal.notes },
                  })
                }
                className="px-4 py-1.5 rounded bg-rose-600 text-white font-semibold disabled:opacity-50"
              >
                Confirm Reject
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Effectiveness Review Modal */}
      {reviewModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 max-w-md w-full p-5 space-y-3 text-xs">
            <h2 className="text-base font-bold text-slate-900">Record CAPA Effectiveness Follow-Up</h2>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Verified Outcome</label>
              <select
                value={reviewModal.effectiveness}
                onChange={(e) =>
                  setReviewModal({ ...reviewModal, effectiveness: e.target.value as 'Effective' | 'Ineffective' })
                }
                className="w-full rounded-lg border border-slate-300 p-1.5 bg-white"
              >
                <option value="Effective">Effective</option>
                <option value="Ineffective">Ineffective</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Review Notes</label>
              <textarea
                rows={3}
                value={reviewModal.notes}
                onChange={(e) => setReviewModal({ ...reviewModal, notes: e.target.value })}
                placeholder="Document follow-up check results..."
                className="w-full rounded-lg border border-slate-300 p-2"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setReviewModal(null)} className="px-3 py-1.5 rounded border border-slate-300">Cancel</button>
              <button
                type="button"
                disabled={reviewMut.isPending}
                onClick={() => reviewMut.mutate(reviewModal)}
                className="px-4 py-1.5 rounded bg-teal-600 text-white font-semibold"
              >
                Save Review
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
