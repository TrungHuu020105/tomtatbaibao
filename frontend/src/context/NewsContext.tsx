import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation, useSearchParams } from "react-router-dom";
import type { Article } from "../types/news";
import { readStorage, writeStorage } from "../utils/storage";
import { articlesQuery, sourcesQuery } from "../api/queries";
import { getVietnamToday, resolveNewsDate } from "../utils/date";

const emptyArticles: Article[] = [];

function useNewsState() {
  const { pathname } = useLocation();
  const [params, setParams] = useSearchParams();
  const client = useQueryClient();
  const isHome = pathname === "/";
  const isExplorer = pathname === "/explorer";
  const hasFeed = isHome || isExplorer || /^\/digest\/?$/.test(pathname);
  const feedKind = isHome ? "featured" : isExplorer ? "explorer" : "digest";
  const date = resolveNewsDate(params.get("date"), isHome || isExplorer ? "" : getVietnamToday());
  const source = isExplorer ? params.get("source") || "" : "";
  const category = isExplorer ? params.get("topic") || "" : "";
  const requestedPage = Number(params.get("page") ?? 1);
  const page = isExplorer && Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;
  const [articleCache, setArticleCache] = useState<Article[]>(() => readStorage<Article[]>(
    "hybrinews-api-articles", [], (x): x is Article[] => Array.isArray(x) && x.every(
      (a) => a && typeof a.id === "string" && typeof a.title === "string" && a.short === "" && a.summary === "",
    ),
  ));
  const sourceQuery = useQuery({ ...sourcesQuery(isHome), enabled: hasFeed });
  const feedQuery = useQuery({
    ...articlesQuery(feedKind, source, category, page, date),
    enabled: hasFeed,
    // Only retain the previous page when navigating within the same feed.
    placeholderData: (previous, previousQuery) => {
      const key = previousQuery?.queryKey;
      return key?.[1] === feedKind && key[2] === source && key[3] === category && key[5] === date
        ? previous : undefined;
    },
  });
  const articles = feedQuery.data?.articles ?? emptyArticles;

  useEffect(() => {
    if (!articles.length || feedQuery.isPlaceholderData) return;
    setArticleCache((previous) => {
      const ids = new Set(articles.map((article) => article.id));
      return [...articles, ...previous.filter((article) => !ids.has(article.id))];
    });
  }, [articles, feedQuery.isPlaceholderData]);

  useEffect(() => {
    if (!isExplorer || feedQuery.isPlaceholderData || !feedQuery.data?.hasNext) return;
    void client.prefetchQuery(articlesQuery("explorer", source, category, page + 1, date));
  }, [client, isExplorer, source, category, page, date, feedQuery.data, feedQuery.isPlaceholderData]);

  const [storageError, setStorageError] = useState(false);
  useEffect(() => {
    setStorageError(!writeStorage("hybrinews-api-articles", articleCache));
  }, [articleCache]);

  const setPage = (nextPage: number) => {
    setParams((previous) => {
      const next = new URLSearchParams(previous);
      if (nextPage <= 1) next.delete("page");
      else next.set("page", String(nextPage));
      return next;
    });
  };

  return {
    articles, articleCache, source, category, page, setPage, date,
    sources: sourceQuery.data?.sources ?? [],
    sourcesLoading: sourceQuery.isPending,
    sourcesError: sourceQuery.error ? "Không thể tải danh sách nguồn và loại tin." : "",
    total: feedQuery.data?.total ?? 0,
    totalPages: feedQuery.data?.totalPages ?? 0,
    hasNext: feedQuery.data?.hasNext ?? false,
    failedSources: feedQuery.data?.failedSources ?? [],
    loading: feedQuery.isPending,
    fetching: feedQuery.isFetching,
    isPlaceholderData: feedQuery.isPlaceholderData,
    error: hasFeed ? feedQuery.error?.message ?? "" : "",
    retry: () => {
      void feedQuery.refetch();
      if (sourceQuery.isError) void sourceQuery.refetch();
    },
    storageError,
  };
}
const NewsContext = createContext<ReturnType<typeof useNewsState> | null>(null);
export function NewsProvider({ children }: { children: ReactNode }) {
  const value = useNewsState();
  return <NewsContext.Provider value={value}>{children}</NewsContext.Provider>;
}
export function useNews() {
  const value = useContext(NewsContext);
  if (!value) throw new Error("NewsProvider is required");
  return value;
}
