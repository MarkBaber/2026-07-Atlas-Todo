// Hand-written view types for the payloads the SPA consumes. The wire contract is
// contracts/openapi.yaml (see api-types.ts, generated); these mirror contracts/schemas/*.json.
export type Health = 'up' | 'down' | 'error';

export interface AppWork {
  open_mrs: { iid: number; title: string; web_url: string; source_branch: string; pipeline_status: string | null; task_id: string | null }[];
  tasks: { todo: number; doing: number; review: number; blocked: number; done: number };
  next: { id: string; title: string }[];
}

export interface AppInfo {
  name: string;
  title: string;
  description: string;
  synopsis?: string;
  features?: string[];
  tags?: string[];
  image_url?: string | null;
  docs_url?: string | null;
  url: string;
  public_url: string | null;
  health: Health;
  deployed: { sha: string | null; previous: string | null; at: string | null };
  main: { sha: string | null; behind: number | null; pipeline_id: number | null; pipeline_status: string | null };
  history: { at: string; action?: string; sha: string | null; result?: string }[];
  work?: AppWork | null;
}

export interface Project { id: number; name: string; slug: string; status: 'active' | 'paused' | 'done'; progress_override?: number | null }
export interface Task { id: number; project_id: number; title: string; body?: string | null; status: string; priority: string }
export interface TokenStatus { window_usage: number; budget: number; remaining: number; reset_eta: string | null; burn_rate?: number }
export interface Gamification { total_xp: number; level: number; current_streak: number; longest_streak: number; last_active_date?: string | null }
export interface Achievement { id: number; key: string; unlocked_at: string; event_id: number }
export interface Clarification { id: string; question: string; options?: string[] | null }
export interface ClaudeRun {
  id: number;
  task_id: number;
  status: 'queued' | 'running' | 'awaiting_input' | 'done' | 'failed';
  prompt_context?: unknown;
  result?: { summary?: string; clarifications?: Clarification[]; error?: { message?: string } } | null;
  error?: string | null;
  questions?: Clarification[];
}
export interface Prefs {
  scan_roots: string[];
  token_budget: number;
  gamification_enabled: boolean;
  notifications: Record<string, boolean>;
}
export interface JobView { status: string; log?: string; web_url?: string | null }
