import { queryOptions } from "@tanstack/react-query";
import { normalizeSummary, safeUrl, type SummaryResult } from "./articles";
import { apiGet, apiPost } from "./client";
import type { Article } from "../types/news";

type SavedArticleRow = {
  url: string;
  title: string;
  source: string;
  category_name: string;
  saved_at: string;
  has_summary: boolean;
};

type ArchiveFilters = {
  q: string;
  source: string;
  category: string;
  sort: "newest" | "oldest";
  page: number;
};

type ArchivePage = {
  articles: SavedArticleRow[];
  all_count: number;
  total: number;
  page: number;
  total_pages: number;
  sources: { id: string; name: string }[];
  categories: string[];
};

type SummaryLanguage = SummaryResult["language"];

type SavedArticle = {
  url: string;
  title: string;
  source: string;
  source_id: string;
  category_name: string;
  content: string | null;
  summaries: Partial<Record<SummaryLanguage, SummaryResult>>;
};

export const archiveQueryKey = ["article-archive"];

export const archiveQuery = (filters: ArchiveFilters) => queryOptions({
  queryKey: [...archiveQueryKey, filters],
  queryFn: ({ signal }) => {
    const params = new URLSearchParams({
      page: String(filters.page),
      sort: filters.sort,
    });
    if (filters.q) params.set("q", filters.q);
    if (filters.source) params.set("source", filters.source);
    if (filters.category) params.set("category", filters.category);
    return apiGet<ArchivePage>(`/articles/saved?${params}`, signal);
  },
  staleTime: 0,
});

export const savedArticleQuery = (url: string) => queryOptions({
  queryKey: ["saved-article", url],
  queryFn: async ({ signal }) => {
    const article = await apiGet<SavedArticle>(`/articles/saved/article?${new URLSearchParams({ url })}`, signal);
    const { vi, en } = article.summaries;
    return { ...article, summaries: { vi: vi && normalizeSummary(vi), en: en && normalizeSummary(en) } };
  },
  enabled: Boolean(url),
  staleTime: 0,
});

export function scanArticles(source: string, category: string) {
  const params = new URLSearchParams({ source, category });
  return apiPost<{ scanned: number; saved: number; extracted: number }>(
    `/articles/saved/scan?${params}`, {}, undefined, "quét và lưu bài viết",
  );
}

export async function importCachedArticles(articles: Article[]) {
  const cached = articles.filter((article) => article.id.length <= 2048 && safeUrl(article.id));
  const batchSize = 25;
  let saved = 0;
  let skipped = articles.length - cached.length;
  for (let start = 0; start < cached.length; start += batchSize) {
    const result = await apiPost<{ saved: number; skipped: number }>("/articles/saved/import", {
      articles: cached.slice(start, start + batchSize).map((article) => ({
        url: article.id,
        title: article.title.slice(0, 1000),
        source: article.source?.slice(0, 100) ?? "",
        category: article.category?.slice(0, 100) ?? "",
        description: article.description?.slice(0, 10000) ?? "",
        image_url: article.image?.length <= 2048 ? safeUrl(article.image) || null : null,
        content: article.permittedContent?.slice(0, 500000) ?? null,
        published_at: article.date && article.time ? `${article.date}T${article.time}:00+07:00` : null,
      })),
    }, undefined, "nhập bài viết đã cào");
    saved += result.saved;
    skipped += result.skipped;
  }
  return { saved, skipped };
}

export async function summarizeSavedArticle(url: string, language: SummaryLanguage, signal: AbortSignal) {
  const result = await apiPost<SummaryResult>(
    `/articles/saved/summary?${new URLSearchParams({ url })}`, { language }, signal,
  );
  return normalizeSummary(result);
}
