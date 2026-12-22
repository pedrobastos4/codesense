export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info'
export type Confidence = 'high' | 'medium' | 'low'
export type Category =
  | 'security'
  | 'architecture'
  | 'complexity'
  | 'duplication'
  | 'bad_practice'
  | 'lint'
  | 'size'
  | 'unused'
  | 'naming'
  | 'organization'

export interface User {
  id: string
  name: string
  email: string
  created_at: string
}

export interface LanguageShare {
  name: string
  files: number
  sloc: number
  share: number
  is_code: boolean
}

export interface AnalysisSummary {
  id: string
  repository_id: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  stage: string
  progress: number
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  commit_sha: string | null
  branch: string | null
  score: number | null
  grade: string | null
  file_count: number
  dir_count: number
  size_bytes: number
  loc: number
  sloc: number
  issue_count: number
  new_issue_count: number | null
  resolved_issue_count: number | null
  languages: LanguageShare[]
  severity: Partial<Record<Severity, number>>
  category_scores: Record<string, number | null>
}

export interface CategoryScore {
  key: string
  label: string
  weight: number
  score: number | null
  measure: string
  lost_points: number
}

export interface DebtSource {
  kind: 'rule' | 'file'
  key: string
  label: string
  count: number
  share: number
}

export interface AnalysisDetail extends AnalysisSummary {
  engine_version: string | null
  frameworks: { name: string; evidence: string }[]
  config_files: string[]
  external_dependencies: {
    ecosystem: string
    name: string
    spec: string
    dev: boolean
    import_count: number
  }[]
  metrics: {
    analyzed_files: number
    test_files: number
    function_count: number
    avg_complexity: number | null
    max_complexity: number | null
    avg_function_length: number | null
    complexity_distribution: { range: string; count: number }[]
    duplicated_lines: number
    duplication_ratio: number | null
    maintainability_index: number | null
    comment_ratio: number | null
    dependency_count: number
    cycle_count: number
    hub_count: number
  }
  quality: {
    overall: number | null
    grade: string | null
    categories: CategoryScore[]
    debt_by_rule: DebtSource[]
    debt_by_file: DebtSource[]
  } | null
  cycles: string[][]
  tools: { name: string; version: string; status: string; detail: string; findings: number }[]
  limitations: string[]
}

export interface Repository {
  id: string
  name: string
  source_type: 'github' | 'upload' | 'local'
  source_url: string | null
  branch: string | null
  created_at: string
  latest: AnalysisSummary | null
  current: AnalysisSummary | null
}

export interface Issue {
  id: number
  tool: string
  rule_id: string
  category: Category
  severity: Severity
  confidence: Confidence
  path: string
  start_line: number | null
  end_line: number | null
  title: string
  message: string
  recommendation: string
  evidence: string
  cwe: string | null
  in_test: boolean
  is_new: boolean
  also_detected_by: string[]
}

export interface IssuePage {
  items: Issue[]
  total: number
  page: number
  page_size: number
  facets: {
    severity: Record<string, number>
    category: Record<string, number>
    confidence: Record<string, number>
  }
}

export interface FileInfo {
  path: string
  language: string
  size_bytes: number
  loc: number
  sloc: number
  is_test: boolean
  analyzed: boolean
  function_count: number
  max_complexity: number
  avg_complexity: number
  maintainability_index: number | null
  duplicated_lines: number
  fan_in: number
  fan_out: number
  instability: number | null
  in_cycle: boolean
  is_hub: boolean
  issue_count: number
  worst_severity: Severity | null
}

export interface FunctionInfo {
  path: string
  name: string
  start_line: number
  end_line: number
  length: number
  complexity: number
  parameters: number
  nesting: number
}

export interface DependencyEdge {
  source: string
  target: string
  line: number
  statement: string
  type_only: boolean
  deferred: boolean
}

export interface Architecture {
  modules: FileInfo[]
  edges: DependencyEdge[]
  cycles: string[][]
}

export interface Recommendation {
  id: number
  priority: number
  title: string
  explanation: string
  consequence: string
  recommendation: string
  example: string
  confidence: Confidence
  issue: Issue
  related_issue_ids: number[]
}

export interface Review {
  id: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  provider: string
  model: string
  summary: string
  error: string | null
  issues_sent: number
  discarded: number
  created_at: string
  finished_at: string | null
  recommendations: Recommendation[]
}

export interface ReviewState {
  ai_available: boolean
  review: Review | null
}

export interface Conversation {
  id: string
  repository_id: string
  title: string
  created_at: string
  updated_at: string
}

export interface Citation {
  id: string
  kind: 'code' | 'graph' | 'metrics'
  label: string
  content: string
  path: string | null
  start_line: number | null
  end_line: number | null
  symbol: string
}

export interface Message {
  id: number
  role: 'user' | 'assistant'
  content: string
  kind: 'answer' | 'insufficient' | 'retrieval'
  citations: Citation[]
  model: string | null
  created_at: string
}

export interface Dashboard {
  repositories: Repository[]
  average_score: number | null
  severity: Partial<Record<Severity, number>>
  critical_issues: (Issue & { repository_id: string; repository_name: string })[]
  recent_analyses: AnalysisSummary[]
  activities: {
    id: number
    kind: string
    message: string
    repository_id: string | null
    created_at: string
  }[]
}

export interface Settings {
  ai_provider: 'default' | 'none' | 'anthropic' | 'openai_compatible'
  ai_model: string
  ai_base_url: string
  has_api_key: boolean
  embedding_provider: 'local' | 'openai_compatible'
  embedding_model: string
  hide_info: boolean
  ai_available: boolean
  active_model: string | null
  installation_provider: string
  usage: { reviews: number; chat_answers: number; input_tokens: number; output_tokens: number }
}

export interface Meta {
  version: string
  engine_version: string
  registration_enabled: boolean
  local_import_enabled: boolean
  max_upload_bytes: number
  score_categories: { key: string; label: string; weight: number; decay: number; measure: string }[]
}
