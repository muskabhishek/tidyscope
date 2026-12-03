import type {
  Analysis,
  ChatAnswer,
  Dashboard,
  Filter,
  FilterOption,
  ModelState,
  PairExplanation,
  Rows,
  Sample,
  SessionSummary,
  SuggestedQuestion,
} from "./types";

const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, init);
  } catch {
    throw new ApiError(0, "Can't reach the server. Is the backend running?");
  }
  if (!res.ok) {
    let message = res.statusText;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const json = (body: unknown): RequestInit => ({
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  samples: () => request<Sample[]>("/api/samples"),
  limits: () => request<{ max_upload_mb: number }>("/api/limits"),
  startSample: (id: string) =>
    request<SessionSummary>(`/api/samples/${encodeURIComponent(id)}/sessions`, { method: "POST" }),
  session: (id: string) => request<SessionSummary>(`/api/sessions/${id}`),
  analysis: (id: string) => request<Analysis>(`/api/sessions/${id}/analysis`),
  toggleStep: (id: string, opId: string, enabled: boolean) =>
    request<Analysis>(`/api/sessions/${id}/plan/${opId}`, { method: "PATCH", ...json({ enabled }) }),
  setTarget: (id: string, choice: { auto: true } | { column: string | null }) =>
    request<Analysis>(`/api/sessions/${id}/target`, { method: "PUT", ...json(choice) }),
  relationship: (id: string, a: string, b: string) =>
    request<PairExplanation>(`/api/sessions/${id}/relationship?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`),
  ask: (id: string, question: string, filters: Filter[] = []) =>
    request<ChatAnswer>(`/api/sessions/${id}/chat`, { method: "POST", ...json({ question, filters }) }),
  filterOptions: (id: string) => request<FilterOption[]>(`/api/sessions/${id}/filters`),
  explore: (id: string, filters: Filter[]) =>
    request<Dashboard>(`/api/sessions/${id}/explore`, { method: "POST", ...json({ filters }) }),
  chatSuggestions: (id: string) => request<string[]>(`/api/sessions/${id}/chat/suggestions`),
  questions: (id: string) => request<SuggestedQuestion[]>(`/api/sessions/${id}/questions`),
  models: (id: string) => request<ModelState>(`/api/sessions/${id}/models`),
  trainModels: (id: string) => request<ModelState>(`/api/sessions/${id}/models`, { method: "POST" }),
  reportUrl: (id: string, mode: string, download: boolean) =>
    `${BASE}/api/sessions/${id}/export/report?mode=${mode}&download=${download}`,
  notebookUrl: (id: string, mode: string) => `${BASE}/api/sessions/${id}/export/notebook?mode=${mode}`,
  deckUrl: (id: string, mode: string) => `${BASE}/api/sessions/${id}/export/deck?mode=${mode}`,
  modelCodeUrl: (id: string) => `${BASE}/api/sessions/${id}/models/code`,
  resetPlan: (id: string) => request<Analysis>(`/api/sessions/${id}/plan/reset`, { method: "POST" }),
  rows: (id: string, stage: "raw" | "clean", offset: number, limit: number, filters: Filter[] = []) =>
    request<Rows>(
      `/api/sessions/${id}/rows?stage=${stage}&offset=${offset}&limit=${limit}` +
        (filters.length ? `&filters=${encodeURIComponent(JSON.stringify(filters))}` : ""),
    ),
  remove: (id: string) => request<void>(`/api/sessions/${id}`, { method: "DELETE" }),

  eventsUrl: (id: string) => `${BASE}/api/sessions/${id}/events`,
  codeUrl: (id: string) => `${BASE}/api/sessions/${id}/code?download=true`,
  downloadUrl: (id: string, format: "csv" | "xlsx") => `${BASE}/api/sessions/${id}/download?format=${format}`,
};

/** Upload with progress reporting (fetch can't report upload progress, XHR can). */
export function uploadFile(file: File, onProgress: (fraction: number) => void): Promise<SessionSummary> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file);
    xhr.open("POST", `${BASE}/api/sessions`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      let body: { detail?: string } & Partial<SessionSummary> = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* ignore */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as SessionSummary);
      else reject(new ApiError(xhr.status, body.detail ?? `Upload failed (${xhr.status}).`));
    };
    xhr.onerror = () => reject(new ApiError(0, "Can't reach the server. Is the backend running?"));
    xhr.send(form);
  });
}
