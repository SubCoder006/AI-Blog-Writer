export type JobView = {
  id: string;
  status: "queued" | "running" | "done" | "failed";
  stage: string;
  error: string | null;
  title: string;
  words: number;
  pages: number;
  editor_approved: boolean | null;
  approved: boolean;
  created: string;
  ahead: number;
};

export type JobRequest = {
  topic: string;
  sections: number;
  words_per_section: number;
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/${path}`, { ...init, cache: "no-store" });
  } catch {
    throw new ApiError(0, "Network error. Check your connection.");
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      /* keep the generic message */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export async function checkHealth(): Promise<boolean> {
  try {
    const res = await fetch("/api/health", { cache: "no-store" });
    return res.ok;
  } catch {
    return false;
  }
}

export function createJob(body: JobRequest): Promise<JobView> {
  return request<JobView>("jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function getJob(id: string): Promise<JobView> {
  return request<JobView>(`jobs/${id}`);
}

export function approveJob(id: string): Promise<JobView> {
  return request<JobView>(`jobs/${id}/approve`, { method: "POST" });
}

export async function getMarkdown(id: string): Promise<string> {
  let res: Response;
  try {
    res = await fetch(`/api/jobs/${id}/markdown`, { cache: "no-store" });
  } catch {
    throw new ApiError(0, "Network error. Check your connection.");
  }
  if (!res.ok) throw new ApiError(res.status, `Request failed (${res.status})`);
  return res.text();
}

export function pdfUrl(id: string, download = false): string {
  return `/api/jobs/${id}/pdf${download ? "?download=true" : ""}`;
}