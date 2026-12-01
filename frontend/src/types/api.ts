export interface Workspace {
  id: number;
  name: string;
  data_origin: 'SYNTHETIC' | 'REAL';
  created_at: string;
}

export interface DashboardKPIs {
  total_complaints: number;
  total_batches: number;
  matured_batches: number;
  positive_matured_batches: number;
  complaints_per_1000_matured: number | null;
  open_alerts: number;
  open_actions: number;
  ineffective_action_share: number | null;
  ineffective_action_count: number;
  reviewed_action_count: number;
}

export interface HeatmapCell {
  product: string;
  line: string;
  matured_batches: number;
  positive_batches: number;
  rate_per_1000: number | null;
  small_cohort: boolean;
}

export interface DashboardResponse {
  workspace_id: number;
  workspace_name: string;
  data_origin: 'SYNTHETIC' | 'REAL';
  environment?: 'cloud' | 'local';
  model_version: string;
  kpis: DashboardKPIs;
  heatmap: HeatmapCell[];
  category_distribution: { category: string; count: number }[];
  data_completeness: {
    matured_batch_pct: number;
    linked_complaint_pct: number;
    verified_root_cause_pct: number;
  };
}

export interface ParetoItem {
  label: string;
  count: number;
  share_pct: number;
  cumulative_pct: number;
}

export interface TrendPoint {
  month: string;
  complaint_count: number;
  matured_batches: number;
  positive_batches: number;
  rate_per_1000_matured: number | null;
}

export interface RootCausePattern {
  category: string;
  product: string;
  line: string;
  suspected_root_cause: string;
  support: number;
  cohort_matured_batches: number;
  rate_per_1000_matured: number | null;
  rate_diff_vs_baseline_per_1000: number | null;
  small_cohort: boolean;
  verified_count: number;
  pending_verification_count: number;
  effective_actions: number;
  ineffective_actions: number;
  action_effectiveness_pct: number | null;
  sample_complaints: {
    id: number;
    external_complaint_id: string;
    complaint_date: string;
    severity: string;
    root_cause_verified: boolean;
    corrective_action: string;
    action_effectiveness: string;
  }[];
}

export interface ComplaintItem {
  id: number;
  external_complaint_id: string;
  batch_id: number | null;
  external_batch_id: string | null;
  line_id: string | null;
  complaint_date: string;
  customer_code: string;
  product_code: string;
  category: string;
  complaint_text: string;
  severity: 'Low' | 'Medium' | 'High';
  suspected_root_cause: string;
  root_cause_verified: boolean;
  corrective_action: string;
  action_effectiveness: 'Effective' | 'Ineffective' | 'Pending';
  closed_date: string | null;
}

export interface PreDispatchFeatures {
  product_id: string;
  customer_id: string;
  line_id: string;
  supplier_id: string;
  shift: 'A' | 'B' | 'C';
  units_dispatched: number;
  temp_deviation_z: number;
  moisture_deviation_z: number;
  weight_deviation_pct: number;
  seal_defect_pct: number;
  storage_days: number;
  test_result: 'PASS' | 'REVIEW';
}

export interface PredictionResult {
  id?: number;
  probability: number;
  threshold: number;
  above_threshold: boolean;
  risk_band: string;
  model_version?: string;
  alert_id?: number | null;
  conditional_categories: {
    category: string;
    probability_given_complaint: number;
    joint_probability: number;
  }[];
  contributions: {
    feature: string;
    label: string;
    unit: string;
    contribution: number;
    direction: string;
  }[];
  recommendations: {
    trigger: string;
    type: string;
    recommendation: string;
    limitation: string;
  }[];
  disclaimer?: string;
}

export interface AlertItem {
  id: number;
  prediction_id: number | null;
  type: string;
  severity: string;
  title: string;
  message: string;
  state: 'open' | 'acknowledged' | 'resolved';
  created_at: string;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
  resolved_at: string | null;
}

export interface ActionItem {
  id: number;
  alert_id: number | null;
  complaint_id: number | null;
  owner: string;
  due_date: string | null;
  type: string;
  recommendation: string;
  evidence_json: Record<string, unknown>;
  status: 'pending' | 'qa_approved' | 'in_progress' | 'completed' | 'effectiveness_reviewed' | 'rejected';
  qa_decision: string | null;
  completed_at: string | null;
  effectiveness: 'Effective' | 'Ineffective' | null;
  effectiveness_checked_at: string | null;
  notes: string;
}

export interface ModelRunItem {
  id: number;
  algorithm: string;
  trained_at: string;
  feature_schema_version: string;
  data_hash: string;
  train_window: string;
  validation_window: string;
  test_window: string;
  threshold: number;
  status: 'active' | 'archived' | 'failed';
  metrics: {
    split: {
      train: number;
      validation: number;
      test: number;
      purged_boundary?: number;
      train_end: string;
      validation_end: string;
      test_dispatch: string;
    };
    threshold_selected_on_validation: number;
    test: {
      roc_auc: number | null;
      pr_auc_average_precision: number | null;
      positive_prevalence: number;
      brier: number;
      precision: number;
      recall: number;
      f1: number;
      confusion_matrix_tn_fp_fn_tp: [number, number, number, number];
    };
    limitation: string;
  };
}
