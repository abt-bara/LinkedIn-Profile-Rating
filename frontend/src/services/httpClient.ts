export type AnalysisRecord = {
  id: string;
  user_id: string;
  created_at: string;
  completeness: number;
  content_quality: number;
  keyword_and_role_relevance: number;
  career_trajectory: number;
  skills_depth: number;
  social_proof: number;
  network: number;
  activity: number;
  analysis_result?: unknown;
};

export const COLOR_MAP = {
  c1: "#0A66C2",
  c2: "#004182",
  c3: "#2867B2",
  c4: "#378FE9",
  c5: "#155A9C",
  c6: "#0B5394",
  c7: "#5A9BD5",
  c8: "#1D70B7",
} as const;

export class HttpError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "HttpError";
    this.status = status;
  }
}

export interface ApiClient {
  get(path: string): Promise<unknown>;
  post(path: string, body: unknown): Promise<unknown>;
}

type RequestOptions = {
  includeCredentials?: boolean;
  responseType?: "auto" | "text";
};

async function readResponse(
  response: Response,
  responseType: "auto" | "text",
): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  if (responseType === "text") return text;

  try {
    return JSON.parse(text) as unknown;
  } catch {
    return text;
  }
}

function getErrorMessage(body: unknown, fallback: string): string {
  if (typeof body === "string" && body.trim()) return body;

  if (typeof body === "object" && body !== null && "message" in body) {
    const message = body.message;
    if (typeof message === "string" && message.trim()) return message;
  }

  return fallback;
}

function fallbackMessage(status: number): string {
  if (status === 401) return "Authentication required.";
  if (status === 403) return "You don't have permission to do this.";
  return `Request failed (${status}).`;
}

export class HttpClient implements ApiClient {
  private readonly basePath: string;

  constructor(basePath = "/api") {
    this.basePath = basePath;
  }

  // This client never navigates. It throws HttpError and lets the
  // auth layer (AuthContext / route guard) decide what to do.
  async request(
    path: string,
    init: RequestInit = {},
    options: RequestOptions = {},
  ): Promise<unknown> {
    const { includeCredentials = true, responseType = "auto" } = options;

    const headers = new Headers(init.headers);
    const body = init.body;

    if (typeof body !== "undefined") {
      if (body instanceof FormData) {
        // The browser must set the multipart boundary itself.
        headers.delete("Content-Type");
      } else if (!headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
      }
    }

    const response = await fetch(`${this.basePath}${path}`, {
      ...init,
      headers,
      credentials: includeCredentials ? "include" : "omit",
    });

    // /me followed a redirect to the login page: the session is gone.
    if (
      path === "/me" &&
      response.redirected &&
      response.url &&
      new URL(response.url).pathname === "/auth"
    ) {
      throw new HttpError(fallbackMessage(401), 401);
    }

    // One read, one error path.
    const parsed = await readResponse(
      response,
      responseType === "text" && response.ok ? "text" : "auto",
    );

    if (!response.ok) {
      throw new HttpError(
        getErrorMessage(parsed, fallbackMessage(response.status)),
        response.status,
      );
    }

    return parsed;
  }

  async get(path: string): Promise<unknown> {
    return this.request(path);
  }

  async post(path: string, body: unknown): Promise<unknown> {
    return this.request(path, {
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body),
    });
  }
}

export const httpClient = new HttpClient();

export async function getMe(): Promise<unknown> {
  return httpClient.get("/me");
}

export async function sign(payload: Record<string, unknown>): Promise<unknown> {
  return httpClient.request(
    "/sign",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    { includeCredentials: false },
  );
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseAnalysisHistory(value: unknown): AnalysisRecord[] {
  if (!Array.isArray(value)) {
    throw new Error(
      "The analysis history service returned an invalid response.",
    );
  }

  return value.map((entry) => {
    if (!isRecord(entry)) {
      throw new Error(
        "The analysis history service returned an invalid response.",
      );
    }

    const id = String(entry.id);
    const user_id = String(entry.user_id);
    const created_at = String(entry.created_at);
    const readScore = (
      field: Exclude<
        keyof AnalysisRecord,
        "id" | "user_id" | "created_at" | "analysis_result"
      >,
    ) => {
      const score = entry[field];
      if (
        typeof score !== "number" ||
        !Number.isFinite(score) ||
        score < 0 ||
        score > 100
      ) {
        throw new Error(
          "The analysis history service returned invalid scores.",
        );
      }
      return score;
    };

    return {
      id,
      user_id,
      created_at,
      completeness: readScore("completeness"),
      content_quality: readScore("content_quality"),
      keyword_and_role_relevance: readScore("keyword_and_role_relevance"),
      career_trajectory: readScore("career_trajectory"),
      skills_depth: readScore("skills_depth"),
      social_proof: readScore("social_proof"),
      network: readScore("network"),
      activity: readScore("activity"),
      analysis_result: entry.analysis_result,
    };
  });
}

export type AnalysisObjective = {
  position_type: "PFE" | "Internship" | "Part-time" | "Summer" | "Full-time";
  domain: "AI" | "Data" | "Web" | "Network" | "Cybersecurity" | "DevOps";
  level: "Licence 1" | "Licence 2" | "Licence 3" | "Master 1" | "Master 2" | "Doctorat";
  timeline?: string;
};

export type AnalysisProgressCallback = (
  status: "queued" | "processing",
  queuePosition?: number,
) => void;

type AsyncJobResponse = {
  jobId: string;
  status: "queued" | "processing" | "done" | "error";
  queuePosition?: number;
  result?: string;
  error?: string;
};

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

export async function analyze(
  file: File,
  objective?: AnalysisObjective,
  onProgress?: AnalysisProgressCallback,
): Promise<string> {
  const formData = new FormData();
  formData.append("file", file);

  // Send objective fields so the AI server can tailor the evaluation
  formData.append("position_type", objective?.position_type ?? "PFE");
  formData.append("domain",        objective?.domain        ?? "AI");
  formData.append("level",         objective?.level         ?? "Licence 3");
  formData.append("timeline",      objective?.timeline      ?? "2025");

  const startRes = (await httpClient.request("/analyze-async", {
    method: "POST",
    body: formData,
  })) as AsyncJobResponse;

  if (!startRes || typeof startRes.jobId !== "string") {
    throw new Error("The analysis service did not return a job ID.");
  }

  onProgress?.("queued", startRes.queuePosition);

  // Poll every 2.5s for up to 15 minutes (safe through Cloudflare's 100s HTTP cap)
  const maxAttempts = 360;
  for (let i = 0; i < maxAttempts; i++) {
    await delay(2500);
    const statusRes = (await httpClient.get(
      `/analyze-status/${encodeURIComponent(startRes.jobId)}`,
    )) as AsyncJobResponse;

    if (statusRes.status === "done") {
      if (typeof statusRes.result !== "string" || !statusRes.result.trim()) {
        throw new Error("The analysis service returned an empty text response.");
      }
      return statusRes.result;
    }

    if (statusRes.status === "error") {
      throw new Error(statusRes.error || "Analysis failed.");
    }

    onProgress?.(
      statusRes.status === "processing" ? "processing" : "queued",
      statusRes.queuePosition,
    );
  }

  throw new Error("Analysis timed out waiting in queue.");
}

export async function getAnalyses(limit = 10): Promise<AnalysisRecord[]> {
  if (!Number.isInteger(limit) || limit < 1 || limit > 10) {
    throw new Error("Analysis history limit must be between 1 and 10.");
  }

  const query = new URLSearchParams({ limit: String(limit) });
  return parseAnalysisHistory(await httpClient.get(`/analyses?${query}`));
}
