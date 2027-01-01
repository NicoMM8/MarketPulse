// Cliente HTTP para la API REST de MarketPulse (/api/v1).
// En desarrollo las peticiones a /api pasan por el proxy de Vite hacia FastAPI.

import type {
  Article,
  ArticleListResponse,
  ArticleSentimentAnalysis,
  HealthResponse,
  RAGQueryRequest,
  RAGQueryResponse,
  ScraperRunRequest,
  ScraperRunResponse,
  SentimentLabel,
  SentimentMetricsResponse,
  SentimentTimelinePoint,
} from "../types/api";

const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }

  // 503: LM Studio apagado o sin responder
  get isLlmOffline(): boolean {
    return this.status === 503;
  }

  // 502: el modelo ha devuelto algo que no cumple el esquema JSON
  get isLlmBadResponse(): boolean {
    return this.status === 502;
  }

  // 0: no se ha podido llegar al backend
  get isNetworkError(): boolean {
    return this.status === 0;
  }
}

type QueryParams = Record<string, string | number | boolean | undefined | null>;

export type ArticleFilters = {
  skip?: number;
  limit?: number;
  source?: string;
  ticker?: string;
  date_from?: string;
  date_to?: string;
};

export type SentimentFilters = {
  ticker?: string;
  date_from?: string;
  date_to?: string;
};

export type AnalysesFilters = SentimentFilters & {
  skip?: number;
  limit?: number;
  label?: SentimentLabel;
};

function buildQuery(params?: QueryParams): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.append(key, String(value));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

async function readErrorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    // FastAPI devuelve {"detail": "..."} o una lista de errores de validación
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
      return body.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join(", ");
    }
  } catch {
    // respuesta sin JSON
  }
  return `Error ${response.status} en la petición`;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "No se puede conectar con el servidor de MarketPulse.");
  }

  if (!response.ok) {
    throw new ApiError(response.status, await readErrorMessage(response));
  }

  return (await response.json()) as T;
}

// --- Sistema ---

export function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/health");
}

// --- Noticias ---

export function getArticles(filters: ArticleFilters = {}): Promise<ArticleListResponse> {
  return request<ArticleListResponse>(`/articles${buildQuery(filters)}`);
}

export function getArticle(id: number): Promise<Article> {
  return request<Article>(`/articles/${id}`);
}

export function getTickers(): Promise<string[]> {
  return request<string[]>("/articles/tickers");
}

export function runScraper(payload: ScraperRunRequest = {}): Promise<ScraperRunResponse> {
  return request<ScraperRunResponse>("/scraper/run", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// --- Sentimiento ---

export function getMetrics(filters: SentimentFilters = {}): Promise<SentimentMetricsResponse> {
  return request<SentimentMetricsResponse>(`/sentiment/metrics${buildQuery(filters)}`);
}

export function getTimeline(filters: SentimentFilters = {}): Promise<SentimentTimelinePoint[]> {
  return request<SentimentTimelinePoint[]>(`/sentiment/timeline${buildQuery(filters)}`);
}

export function getAnalyses(filters: AnalysesFilters = {}): Promise<ArticleSentimentAnalysis[]> {
  return request<ArticleSentimentAnalysis[]>(`/sentiment/analyses${buildQuery(filters)}`);
}

export function analyzeArticle(id: number, force = false): Promise<ArticleSentimentAnalysis> {
  return request<ArticleSentimentAnalysis>(
    `/sentiment/analyze/${id}${buildQuery({ force: force || undefined })}`,
    { method: "POST" }
  );
}

export function analyzeLatest(
  limit = 5,
  source?: string,
  force = false
): Promise<ArticleSentimentAnalysis[]> {
  return request<ArticleSentimentAnalysis[]>(
    `/sentiment/analyze-latest${buildQuery({ limit, source, force: force || undefined })}`,
    { method: "POST" }
  );
}

// --- Consultas RAG ---

export function queryRag(payload: RAGQueryRequest): Promise<RAGQueryResponse> {
  return request<RAGQueryResponse>("/rag/query", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
