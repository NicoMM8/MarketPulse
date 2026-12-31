export type SentimentLabel = "positivo" | "negativo" | "neutral";

export interface HealthResponse {
  status: string;
  version: string;
  database: string;
  lm_studio: "online" | "offline";
  articles_count: number;
  analyses_count: number;
}

export interface Article {
  id: number;
  title: string;
  content: string;
  url: string;
  source: string;
  published_at: string;
  author: string | null;
  tickers: string[];
  content_hash: string;
  created_at: string;
}

export interface ArticleListResponse {
  items: Article[];
  total: number;
  skip: number;
  limit: number;
}

export interface SentimentResult {
  label: SentimentLabel;
  score: number;
  confidence: number;
  reasoning: string;
  affected_tickers: string[];
}

export interface ArticleSentimentAnalysis {
  article_id: number | null;
  article_title: string;
  article_url: string | null;
  sentiment: SentimentResult;
  model_name: string;
  analyzed_at: string;
}

export interface SentimentDistribution {
  positivo: number;
  negativo: number;
  neutral: number;
}

export interface SentimentMetricsResponse {
  total_analyzed: number;
  avg_score: number;
  avg_confidence: number;
  distribution: SentimentDistribution;
}

export interface SentimentTimelinePoint {
  date: string;
  count: number;
  avg_score: number;
  positivo: number;
  negativo: number;
  neutral: number;
}

export interface RAGQueryRequest {
  query: string;
  ticker?: string;
  source?: string;
  date_from?: string;
  date_to?: string;
  max_articles?: number;
}

export interface RAGQueryResponse {
  query: string;
  ticker: string | null;
  articles_used: number;
  summary: string;
  aggregate_sentiment: SentimentResult;
  model_name: string;
  analyzed_at: string;
}

export interface ScraperRunRequest {
  source?: string;
  limit?: number;
}

export interface ScraperRunResponse {
  total_scraped: number;
  new_inserted: number;
  duplicates_skipped: number;
  duration_seconds: number;
  by_source: Record<string, number>;
  tickers_detected: string[];
}
