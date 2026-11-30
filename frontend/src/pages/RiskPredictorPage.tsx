import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Activity, AlertTriangle, ArrowLeftRight, CheckCircle2, Play } from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';
import type { PreDispatchFeatures, PredictionResult } from '../types/api';

const DEFAULT_FEATURES: PreDispatchFeatures = {
  product_id: 'P04',
  customer_id: 'C003',
  line_id: 'L03',
  supplier_id: 'S02',
  shift: 'C',
  units_dispatched: 1200,
  temp_deviation_z: 0.2,
  moisture_deviation_z: 0.2,
  weight_deviation_pct: 0.4,
  seal_defect_pct: 0.3,
  storage_days: 4,
  test_result: 'PASS',
};

export function RiskPredictorPage() {
  const { workspace } = useWorkspace();
  const queryClient = useQueryClient();
  const [features, setFeatures] = useState<PreDispatchFeatures>(DEFAULT_FEATURES);
  const [prediction, setPrediction] = useState<PredictionResult | null>(null);
  const [compareResult, setCompareResult] = useState<{
    baseline: PredictionResult;
    scenario: PredictionResult;
    delta_probability: number;
  } | null>(null);
  const [actionOwner, setActionOwner] = useState('QA Lead');
  const [actionCreatedMsg, setActionCreatedMsg] = useState('');

  const scenariosQuery = useQuery({
    queryKey: ['demo-scenarios'],
    queryFn: () =>
      apiFetch<{ baseline: PreDispatchFeatures; elevated_risk: PreDispatchFeatures }>('/api/demo-scenarios'),
  });

  const predictMut = useMutation({
    mutationFn: (payload: PreDispatchFeatures) =>
      apiFetch<PredictionResult>('/api/predictions', {
        method: 'POST',
        body: JSON.stringify({
          workspace_id: workspace!.id,
          features: payload,
          create_alert_if_elevated: true,
        }),
      }),
    onSuccess: (res) => {
      setPrediction(res);
      setActionCreatedMsg('');
      queryClient.invalidateQueries({ queryKey: ['alerts'] });
      queryClient.invalidateQueries({ queryKey: ['alerts-overview'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const compareMut = useMutation({
    mutationFn: () =>
      apiFetch<{ baseline: PredictionResult; scenario: PredictionResult; delta_probability: number }>(
        '/api/predictions/compare',
        {
          method: 'POST',
          body: JSON.stringify({
            workspace_id: workspace!.id,
            baseline: scenariosQuery.data!.baseline,
            scenario: features,
          }),
        }
      ),
    onSuccess: (res) => setCompareResult(res),
  });

  const createActionMut = useMutation({
    mutationFn: (rec: { type: string; recommendation: string }) =>
      apiFetch('/api/actions', {
        method: 'POST',
        body: JSON.stringify({
          workspace_id: workspace!.id,
          alert_id: prediction?.alert_id || null,
          owner: actionOwner,
          due_date: new Date(Date.now() + 3 * 86400_000).toISOString().slice(0, 10),
          type: rec.type,
          recommendation: rec.recommendation,
          evidence_json: { probability: prediction?.probability, features },
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['actions'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      setActionCreatedMsg('Preventive QA action created in Corrective Actions queue.');
    },
  });

  const loadPreset = (key: 'baseline' | 'elevated_risk') => {
    if (scenariosQuery.data) {
      setFeatures(scenariosQuery.data[key]);
      setCompareResult(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Pre-Dispatch Risk Predictor</h1>
          <p className="text-xs text-slate-500">
            Uses ONLY 12 pre-dispatch measurements available before shipment. Estimates 30-day complaint risk and conditional categories.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={!scenariosQuery.data}
            onClick={() => loadPreset('baseline')}
            className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Load Baseline
          </button>
          <button
            type="button"
            disabled={!scenariosQuery.data}
            onClick={() => loadPreset('elevated_risk')}
            className="px-3 py-1.5 rounded-lg border border-amber-300 bg-amber-50 text-xs font-semibold text-amber-900 hover:bg-amber-100"
          >
            Load Elevated Risk
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Form (12 named pre-dispatch features) */}
        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-5 space-y-4">
          <h2 className="text-sm font-bold text-slate-900">12 Pre-Dispatch Batch Features</h2>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <label className="block font-medium text-slate-700 mb-1">Product ID</label>
              <select
                value={features.product_id}
                onChange={(e) => setFeatures({ ...features, product_id: e.target.value })}
                className="w-full rounded-lg border border-slate-300 p-1.5 bg-white"
              >
                {['P01', 'P02', 'P03', 'P04', 'P05', 'P06'].map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Customer Code</label>
              <input
                value={features.customer_id}
                onChange={(e) => setFeatures({ ...features, customer_id: e.target.value })}
                className="w-full rounded-lg border border-slate-300 p-1.5"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Line ID</label>
              <select
                value={features.line_id}
                onChange={(e) => setFeatures({ ...features, line_id: e.target.value })}
                className="w-full rounded-lg border border-slate-300 p-1.5 bg-white"
              >
                {['L01', 'L02', 'L03', 'L04'].map((l) => (
                  <option key={l} value={l}>{l}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Supplier ID</label>
              <select
                value={features.supplier_id}
                onChange={(e) => setFeatures({ ...features, supplier_id: e.target.value })}
                className="w-full rounded-lg border border-slate-300 p-1.5 bg-white"
              >
                {['S01', 'S02', 'S03', 'S04', 'S05', 'S06', 'S07', 'S08'].map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Shift</label>
              <select
                value={features.shift}
                onChange={(e) => setFeatures({ ...features, shift: e.target.value as 'A' | 'B' | 'C' })}
                className="w-full rounded-lg border border-slate-300 p-1.5 bg-white"
              >
                <option value="A">A</option>
                <option value="B">B</option>
                <option value="C">C</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Pre-Dispatch QA Test</label>
              <select
                value={features.test_result}
                onChange={(e) => setFeatures({ ...features, test_result: e.target.value as 'PASS' | 'REVIEW' })}
                className="w-full rounded-lg border border-slate-300 p-1.5 bg-white"
              >
                <option value="PASS">PASS</option>
                <option value="REVIEW">REVIEW</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Units Dispatched</label>
              <input
                type="number"
                min={1}
                value={features.units_dispatched}
                onChange={(e) => setFeatures({ ...features, units_dispatched: Number(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 p-1.5"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Storage Days</label>
              <input
                type="number"
                min={0}
                value={features.storage_days}
                onChange={(e) => setFeatures({ ...features, storage_days: Number(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 p-1.5"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Temp Deviation (z)</label>
              <input
                type="number"
                step="0.1"
                value={features.temp_deviation_z}
                onChange={(e) => setFeatures({ ...features, temp_deviation_z: Number(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 p-1.5"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Moisture Deviation (z)</label>
              <input
                type="number"
                step="0.1"
                value={features.moisture_deviation_z}
                onChange={(e) => setFeatures({ ...features, moisture_deviation_z: Number(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 p-1.5"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Weight Deviation (%)</label>
              <input
                type="number"
                min={0}
                step="0.1"
                value={features.weight_deviation_pct}
                onChange={(e) => setFeatures({ ...features, weight_deviation_pct: Number(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 p-1.5"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Seal Defect (%)</label>
              <input
                type="number"
                min={0}
                step="0.1"
                value={features.seal_defect_pct}
                onChange={(e) => setFeatures({ ...features, seal_defect_pct: Number(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 p-1.5"
              />
            </div>
          </div>

          {predictMut.isError && (
            <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs">
              {(predictMut.error as Error).message}
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-2">
            <button
              type="button"
              disabled={!workspace || predictMut.isPending}
              onClick={() => predictMut.mutate(features)}
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-teal-600 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {predictMut.isPending ? 'Scoring...' : 'Predict 30d Risk'}
            </button>
            <button
              type="button"
              disabled={!workspace || !scenariosQuery.data || compareMut.isPending}
              onClick={() => compareMut.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeftRight className="h-3.5 w-3.5" /> What-If vs Baseline
            </button>
          </div>
        </div>

        {/* Results & Drivers */}
        <div className="lg:col-span-7 space-y-5">
          {!prediction ? (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-500">
              <Activity className="h-8 w-8 text-teal-600 mx-auto mb-2" />
              Load a scenario or enter pre-dispatch measurements, then click <strong>Predict 30d Risk</strong> to run genuine model inference.
            </div>
          ) : (
            <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
                <div>
                  <div className="text-xs text-slate-500">Estimated 30-Day Complaint Risk</div>
                  <div className="text-3xl font-bold text-slate-900">
                    {(prediction.probability * 100).toFixed(2)}%
                  </div>
                  <div className="text-[11px] text-slate-500">
                    Stored threshold: {(prediction.threshold * 100).toFixed(1)}% • {prediction.model_version}
                  </div>
                </div>
                <div className="text-right space-y-1">
                  <StatusBadge tone={prediction.above_threshold ? 'red' : 'green'}>
                    {prediction.above_threshold ? 'ABOVE THRESHOLD (QA REVIEW)' : 'BELOW THRESHOLD'}
                  </StatusBadge>
                  {prediction.alert_id && (
                    <div className="text-[11px] text-rose-700 font-medium">
                      Alert #{prediction.alert_id} raised automatically
                    </div>
                  )}
                </div>
              </div>

              {/* Top Signed Drivers */}
              <div>
                <h3 className="text-xs font-bold text-slate-800 mb-2">
                  Top Feature Associations (Signed Log-Odds, Non-Causal)
                </h3>
                <div className="space-y-1.5">
                  {prediction.contributions.slice(0, 5).map((c) => (
                    <div key={c.feature} className="flex items-center justify-between text-xs bg-slate-50 rounded-lg px-3 py-1.5">
                      <span className="text-slate-700">{c.label}</span>
                      <span className={`font-mono font-semibold ${c.contribution >= 0 ? 'text-rose-700' : 'text-teal-700'}`}>
                        {c.contribution >= 0 ? `+${c.contribution.toFixed(3)}` : c.contribution.toFixed(3)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Conditional Categories */}
              <div>
                <h3 className="text-xs font-bold text-slate-800 mb-2">
                  Likely Categories GIVEN a Complaint Occurs (Conditional)
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                  {prediction.conditional_categories.map((cc) => (
                    <div key={cc.category} className="p-2.5 rounded-lg border border-slate-200 text-xs">
                      <div className="font-semibold text-slate-900">{cc.category}</div>
                      <div className="text-teal-700 font-bold mt-0.5">
                        {(cc.probability_given_complaint * 100).toFixed(1)}% | complaint
                      </div>
                      <div className="text-[10px] text-slate-500">
                        Joint: {(cc.joint_probability * 100).toFixed(2)}%
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Deterministic QA Recommendations */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <h3 className="text-xs font-bold text-slate-800">Proposed Preventive QA Checks (Requires QA Approval)</h3>
                  <input
                    value={actionOwner}
                    onChange={(e) => setActionOwner(e.target.value)}
                    aria-label="Action owner"
                    placeholder="Owner"
                    className="rounded border border-slate-300 px-2 py-0.5 text-xs w-32"
                  />
                </div>
                <div className="space-y-2">
                  {prediction.recommendations.map((rec, i) => (
                    <div key={i} className="p-3 rounded-lg border border-slate-200 bg-slate-50 text-xs flex flex-wrap items-center justify-between gap-2">
                      <div className="space-y-0.5 max-w-md">
                        <div className="font-semibold text-slate-900">{rec.type}</div>
                        <div className="text-slate-700">{rec.recommendation}</div>
                        <div className="text-[10px] text-slate-500">{rec.trigger} • {rec.limitation}</div>
                      </div>
                      <button
                        type="button"
                        disabled={createActionMut.isPending}
                        onClick={() => createActionMut.mutate(rec)}
                        className="px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
                      >
                        Create QA Action
                      </button>
                    </div>
                  ))}
                </div>
                {actionCreatedMsg && (
                  <div className="mt-2 flex items-center gap-1.5 text-xs text-emerald-700 font-medium">
                    <CheckCircle2 className="h-4 w-4" /> {actionCreatedMsg}
                  </div>
                )}
              </div>

              <div className="flex items-start gap-2 p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-[11px]">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{prediction.disclaimer}</span>
              </div>
            </div>
          )}

          {compareResult && (
            <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-2 text-xs">
              <h3 className="text-sm font-bold text-slate-900">What-If Comparison vs Baseline Scenario</h3>
              <div className="grid grid-cols-3 gap-3 text-center pt-1">
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="text-slate-500">Baseline</div>
                  <div className="text-lg font-bold text-slate-900">{(compareResult.baseline.probability * 100).toFixed(2)}%</div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="text-slate-500">Current Scenario</div>
                  <div className="text-lg font-bold text-slate-900">{(compareResult.scenario.probability * 100).toFixed(2)}%</div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="text-slate-500">Simulated Delta</div>
                  <div className={`text-lg font-bold ${compareResult.delta_probability >= 0 ? 'text-rose-700' : 'text-teal-700'}`}>
                    {compareResult.delta_probability >= 0 ? '+' : ''}
                    {(compareResult.delta_probability * 100).toFixed(2)}%
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
