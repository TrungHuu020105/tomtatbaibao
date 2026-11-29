import { QueryClient, queryOptions } from "@tanstack/react-query";
import { crawlArticles, getFeaturedArticles, getSource, getSources, summarizeArticle } from "./articles";
import type { Article } from "../types/news";

export const summaryQuery = (article: Article) => queryOptions({
  queryKey: ["article-summary", article.id, article.permittedContent ?? "", article.title],
  queryFn: ({ signal }) => summarizeArticle(article.permittedContent ?? "", article.title, signal),
  staleTime: Infinity,
  retry: false,
});

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60 * 1000,
      gcTime: 30 * 60 * 1000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export const sourcesQuery = (home: boolean) => queryOptions({
  queryKey: ["sources", home ? "vnexpress" : "all"],
  queryFn: ({ signal }) => home
    ? getSource("vnexpress", signal).then((source) => ({ sources: [source] }))
    : getSources(signal),
  staleTime: 60 * 60 * 1000,
});

export const articlesQuery = (home: boolean, source: string, category: string, page: number, date: string) => queryOptions({
  queryKey: ["articles", home ? "featured" : "explorer", source, category, page, date],
  queryFn: ({ signal }) => home
    ? getFeaturedArticles(signal, date)
    : crawlArticles({ page, limit: 6, source, category, date }, signal),
});
