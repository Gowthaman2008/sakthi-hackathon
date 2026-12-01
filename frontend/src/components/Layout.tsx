import { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertOctagon,
  BarChart3,
  CheckSquare,
  Cpu,
  FileSpreadsheet,
  FileText,
  GitBranch,
  Menu,
  RefreshCw,
  ShieldCheck,
  Upload,
  X,
} from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch } from '../lib/api';
import type { DashboardResponse } from '../types/api';
import { SyntheticBanner } from './SyntheticBanner';
import { StatusBadge } from './StatusBadge';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: BarChart3 },
  { to: '/complaints', label: 'Complaints', icon: FileText },
  { to: '/root-cause', label: 'Root Cause', icon: GitBranch },
  { to: '/predictor', label: 'Risk Predictor', icon: Activity },
  { to: '/alerts', label: 'Alerts', icon: AlertOctagon },
  { to: '/actions', label: 'Corrective Actions', icon: CheckSquare },
  { to: '/import', label: 'Data Import', icon: Upload },
  { to: '/model-lab', label: 'Model Lab', icon: Cpu },
  { to: '/reports', label: 'Reports', icon: FileSpreadsheet },
];

export function Layout() {
  const { workspaces, workspace, setWorkspaceId, filters, setFilters, isError: wsError, error: wsErrObj, refetchWorkspaces } = useWorkspace();
  const [mobileOpen, setMobileOpen] = useState(false);
  const queryClient = useQueryClient();

  const { data: dashMeta, isError: metaError } = useQuery({
    queryKey: ['dashboard-meta', workspace?.id],
    queryFn: () => apiFetch<DashboardResponse>(`/api/dashboard?workspace_id=${workspace!.id}`),
    enabled: !!workspace,
  });

  const handleRefresh = () => {
    queryClient.invalidateQueries();
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <div className="no-print sticky top-0 z-30">
        <SyntheticBanner dataOrigin={workspace?.data_origin} />
        <header className="bg-white border-b border-slate-200 px-4 py-3">
          <div className="max-w-[1600px] mx-auto flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen(!mobileOpen)}
                aria-label="Toggle navigation"
                className="lg:hidden p-2 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-100"
              >
                {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
              </button>
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-lg bg-teal-600 text-white flex items-center justify-center shadow-sm">
                  <ShieldCheck className="h-5 w-5" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-slate-900 tracking-tight">ZeroDefect AI</span>
                    <StatusBadge tone={workspace?.data_origin === 'REAL' ? 'teal' : 'amber'}>
                      {workspace?.data_origin || 'SYNTHETIC'}
                    </StatusBadge>
                  </div>
                  <p className="text-[11px] text-slate-500 font-medium">Predict. Prevent. Protect. • ABT-CPD Prototype</p>
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <label className="sr-only" htmlFor="ws-select">
                Workspace
              </label>
              <select
                id="ws-select"
                value={workspace?.id ?? ''}
                onChange={(e) => setWorkspaceId(Number(e.target.value))}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
              >
                {workspaces.map((ws) => (
                  <option key={ws.id} value={ws.id}>
                    {ws.name}
                  </option>
                ))}
              </select>

              <span className="hidden sm:inline-flex items-center px-2.5 py-1.5 rounded-lg bg-slate-100 text-slate-700 font-medium">
                Model: {wsError || metaError ? 'unavailable' : dashMeta?.model_version || 'loading...'}
              </span>

              <div className="hidden xl:flex items-center gap-1.5">
                <input
                  type="date"
                  aria-label="From date"
                  value={filters.from}
                  onChange={(e) => setFilters((f) => ({ ...f, from: e.target.value }))}
                  className="rounded-lg border border-slate-300 px-2 py-1 text-xs"
                />
                <span className="text-slate-400">–</span>
                <input
                  type="date"
                  aria-label="To date"
                  value={filters.to}
                  onChange={(e) => setFilters((f) => ({ ...f, to: e.target.value }))}
                  className="rounded-lg border border-slate-300 px-2 py-1 text-xs"
                />
                <select
                  aria-label="Filter product"
                  value={filters.product}
                  onChange={(e) => setFilters((f) => ({ ...f, product: e.target.value }))}
                  className="rounded-lg border border-slate-300 px-2 py-1 text-xs bg-white"
                >
                  <option value="">All Products</option>
                  {['P01', 'P02', 'P03', 'P04', 'P05', 'P06'].map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Filter line"
                  value={filters.line}
                  onChange={(e) => setFilters((f) => ({ ...f, line: e.target.value }))}
                  className="rounded-lg border border-slate-300 px-2 py-1 text-xs bg-white"
                >
                  <option value="">All Lines</option>
                  {['L01', 'L02', 'L03', 'L04'].map((l) => (
                    <option key={l} value={l}>
                      {l}
                    </option>
                  ))}
                </select>
                {(filters.from || filters.to || filters.product || filters.line) && (
                  <button
                    type="button"
                    onClick={() => setFilters({ from: '', to: '', product: '', line: '' })}
                    className="px-2 py-1 text-xs text-slate-600 hover:text-slate-900 underline"
                  >
                    Clear
                  </button>
                )}
              </div>

              <button
                type="button"
                onClick={handleRefresh}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-teal-500"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
            </div>
          </div>
        </header>
      </div>

      <div className="flex-1 flex max-w-[1600px] w-full mx-auto">
        <aside
          className={`no-print ${
            mobileOpen ? 'block fixed inset-y-0 left-0 z-40 w-64 bg-white shadow-xl pt-4' : 'hidden'
          } lg:block lg:w-60 lg:shrink-0 bg-white border-r border-slate-200 p-3`}
        >
          <div className="lg:hidden flex justify-end px-2 pb-2">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="p-1.5 rounded-md text-slate-500 hover:bg-slate-100"
              aria-label="Close navigation"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
          <nav aria-label="Primary navigation" className="space-y-1">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-teal-50 text-teal-800 border border-teal-200'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>

          <div className="mt-6 p-3 rounded-lg bg-slate-50 border border-slate-200 text-[11px] text-slate-600 space-y-1">
            <div className="font-semibold text-slate-800">
              {dashMeta?.environment === 'cloud' ? 'Cloud Demo Mode' : 'Local Demo Mode'}
            </div>
            <p>Single-user QA prototype. No external LLM telemetry. All predictions require QA review.</p>
          </div>
        </aside>

        <main className="flex-1 min-w-0 p-4 md:p-6">
          {wsError && (
            <div className="mb-4 p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-900 text-xs flex flex-wrap items-center justify-between gap-3">
              <div>
                <strong className="font-semibold">Backend API Unavailable:</strong>{' '}
                {wsErrObj?.message || 'Unable to connect to /api/workspaces. Check server logs and DATABASE_URL.'}
              </div>
              <button
                type="button"
                onClick={() => {
                  refetchWorkspaces();
                  queryClient.invalidateQueries();
                }}
                className="px-3 py-1.5 rounded-lg bg-rose-700 text-white font-semibold hover:bg-rose-800"
              >
                Retry Connection
              </button>
            </div>
          )}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
