import { apiGet, apiPost } from "./client";
import type { Article } from "../types/news";
import { getVietnamToday } from "../utils/date";

export type SummaryResult = {
  summary: string;
  language: "vi" | "en";
  final_summary?: string | null;
  verification_status?: "VERIFIED" | "USABLE_WITH_CAUTION" | "FALLBACK" | "REVIEW_REQUIRED" | null;
  notice?: string | null;
  model_version?: string | null;
  evidence?: string | null;
  claims?: Record<string, unknown>[] | null;
  edits?: Record<string, unknown>[] | null;
};

export async function summarizeWithComparison(content: string, title: string, signal: AbortSignal, language: "vi" | "en") {
  const result = await apiPost<SummaryResult>("/articles/summarize", {
    content: content.trim().slice(0, 60000),
    title: title.slice(0, 1000),
    language,
  }, signal);
  return normalizeSummary(result);
}

export function normalizeSummary(result: SummaryResult): SummaryResult {
  const summary = result.final_summary?.trim() || result.summary?.trim() || "";
  if (result.verification_status === "REVIEW_REQUIRED") {
    return result.language === "vi" && summary
      ? { ...result, summary }
      : { ...result, summary: "", final_summary: "" };
  }
  if (!summary) {
    throw new Error("API chưa trả về bản tóm tắt. Vui lòng thử lại.");
  }
  return { ...result, summary };
}

export type NewsSource = {
  id: string;
  name: string;
  default_category: string;
  categories: { id: string; name: string }[];
};
export type ArticleRecord = {
  title: string;
  url: string;
  description?: string;
  image_url?: string | null;
  content: string | null;
  published_at?: string | null;
  category_name?: string;
  source: string;
};
type CrawlResponse = {
  total: number;
  total_pages: number;
  has_next: boolean;
  category_name: string;
  articles: ArticleRecord[];
};
export function safeUrl(value: string | null): string {
  if (!value) return "";
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : "";
  } catch { return ""; }
}
type CrawlOptions = { page?: number; limit?: number; source?: string; category?: string; date?: string };

export function getSources(signal: AbortSignal) {
  return apiGet<{ sources: NewsSource[] }>("/sources", signal);
}

export function getSource(id: string, signal: AbortSignal) {
  return apiGet<NewsSource>(`/sources/${encodeURIComponent(id)}`, signal);
}

export function getFeaturedArticles(signal: AbortSignal, date?: string) {
  return crawlArticles({ page: 1, limit: 5, source: "vnexpress", category: "tin-noi-bat", date }, signal);
}

export async function crawlArticles({ page = 1, limit = 6, source, category, date }: CrawlOptions, signal: AbortSignal) {
  const params = new URLSearchParams({ limit: String(limit), page: String(page) });
  if (date) params.set("date", date);
  if (source) params.set("source", source);
  if (category) params.set("category", category);
  const result = await apiGet<CrawlResponse>(`/articles/crawl?${params}`, signal);
  if (!Array.isArray(result.articles)) throw new Error("Dữ liệu bài viết không hợp lệ.");
  const articles = result.articles.map((item) => toArticle(item, result.category_name));
  return { articles, total: result.total, totalPages: result.total_pages, hasNext: result.has_next };
}

export function toArticle(item: ArticleRecord, category = ""): Article {
  const description = new DOMParser().parseFromString(item.description ?? "", "text/html");
  const date = item.published_at ? new Date(item.published_at) : null;
  const validDate = date && Number.isFinite(date.getTime()) ? date : null;
  return {
    id: item.url,
    title: item.title,
    category: item.category_name ?? category,
    source: item.source,
    sourceUrl: safeUrl(item.url),
    description: description.body.textContent?.trim() ?? "",
    image: safeUrl(item.image_url ?? null)
      || safeUrl(description.querySelector("img")?.getAttribute("src") ?? null),
    permittedContent: item.content ?? undefined,
    date: validDate ? getVietnamToday(validDate) : "",
    time: validDate ? validDate.toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit" }) : "",
    publishedAt: validDate ? item.published_at ?? undefined : undefined,
    short: "",
    summary: "",
  };
}
