import { queryOptions } from "@tanstack/react-query";
import { normalizeSummary, safeUrl, type ArticleRecord, type SummaryResult } from "./articles";
import { ApiError, apiGet, apiPost } from "./client";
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

export type SummaryLanguage = SummaryResult["language"];

export type SavedArticle = ArticleRecord & {
  source_id: string;
  category_name: string;
  summary_language?: SummaryLanguage | null;
  summaries: Partial<Record<SummaryLanguage, SummaryResult>>;
};

export const archiveQueryKey = ["article-archive"];
export const savedArticleQueryKey = ["saved-article"];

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
    return apiGet<ArchivePage>(`/articles/saved?${params}`, signal, "tải kho bài viết");
  },
  staleTime: 0,
});

export const savedArticleQuery = (url: string) => queryOptions({
  queryKey: [...savedArticleQueryKey, url],
  queryFn: async ({ signal }): Promise<SavedArticle | null> => {
    try {
      const article = await apiGet<SavedArticle>(`/articles/saved/article?${new URLSearchParams({ url })}`, signal, "tải bài viết đã lưu");
      const summaries: SavedArticle["summaries"] = {};
      for (const language of ["vi", "en"] as const) {
        const result = article.summaries?.[language];
        if (result && (result.verification_status === "REVIEW_REQUIRED" || result.final_summary?.trim() || result.summary?.trim())) {
          summaries[language] = normalizeSummary(result);
        }
      }
      return { ...article, summaries };
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  },
  enabled: Boolean(url),
  staleTime: (query) => query.state.data ? 30_000 : 0,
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
        published_at: article.publishedAt ?? (article.date && article.time ? `${article.date}T${article.time}:00+07:00` : null),
      })),
    }, undefined, "nhập bài viết đã cào");
    saved += result.saved;
    skipped += result.skipped;
  }
  return { saved, skipped };
}

export async function summarizeSavedArticle(url: string, language: SummaryLanguage) {
  const result = await apiPost<SummaryResult>(
    `/articles/saved/summary?${new URLSearchParams({ url })}`, { language }, undefined, "tạo và lưu tóm tắt",
  );
  return normalizeSummary(result);
}
