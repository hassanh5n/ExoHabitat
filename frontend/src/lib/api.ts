import type {
  ActionRequest,
  ActionResponse,
  AgentRequest,
  AgentResponse,
  CompileRequest,
  EvalReport,
  ExoplanetSearchHit,
  HealthResponse,
  MissionState,
  ScoutPlan,
  ScoutRequest,
  SessionRequest,
  WorldConfig,
  WorldSummary,
} from '@/types/contracts'
import { env } from './env'

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    detail: string,
  ) {
    super(detail)
  }
}

async function request<T>(path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(20000)
  const response = await fetch(env.apiUrl + '/api/' + path, {
    signal: signal ? AbortSignal.any([timeout, signal]) : timeout,
    ...(body && {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  })
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw new ApiError(
      response.status,
      problem?.code ?? 'HTTP_ERROR',
      problem?.detail ?? response.statusText,
    )
  }
  return response.json()
}

export const api = {
  health: () => request<HealthResponse>('health'),
  curated: () => request<WorldSummary[]>('worlds/curated'),
  search: (q: string, signal?: AbortSignal) =>
    request<ExoplanetSearchHit[]>('worlds/search?' + new URLSearchParams({ q }), undefined, signal),
  compile: (body: CompileRequest, signal?: AbortSignal) =>
    request<WorldConfig>('worlds/compile', body, signal),
  session: (body: SessionRequest, signal?: AbortSignal) =>
    request<MissionState>('mission/session', body, signal),
  action: (body: ActionRequest, signal?: AbortSignal) =>
    request<ActionResponse | AgentResponse>('mission/action', body, signal),
  command: (body: AgentRequest, signal?: AbortSignal) =>
    request<ActionResponse | AgentResponse>('agent/command', body, signal),
  scout: (body: ScoutRequest, signal?: AbortSignal) => request<ScoutPlan>('scout/analyze', body, signal),
  report: () => request<EvalReport>('evals/report'),
}
