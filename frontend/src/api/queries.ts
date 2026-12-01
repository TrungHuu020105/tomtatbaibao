import { QueryClient, queryOptions } from "@tanstack/react-query";
import { crawlArticles, getFeaturedArticles, getSource, getSources } from "./articles";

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

export const articlesQuery = (kind: "featured" | "explorer" | "digest", source: string, category: string, page: number, date: string) => queryOptions({
  queryKey: ["articles", kind, source, category, page, date],
  queryFn: async ({ client, signal }) => {
    if (kind !== "digest") {
      const feed = kind === "featured"
        ? await getFeaturedArticles(signal, date)
        : await crawlArticles({ page, limit: 6, source, category, date }, signal);
      return { ...feed, failedSources: [] };
    }

    const { sources } = await client.ensureQueryData(sourcesQuery(false));
    const results = await Promise.allSettled(sources.map(({ id }) => crawlArticles({ source: id, date }, signal)));
    const loaded = results.flatMap((result) => result.status === "fulfilled" ? [result.value] : []);
    if (!loaded.length && sources.length) throw new Error("Không thể tải bản tin ngày từ các nguồn báo.");
    const articles = loaded.flatMap((feed) => feed.articles).sort((a, b) =>
      (b.publishedAt ? Date.parse(b.publishedAt) : 0) - (a.publishedAt ? Date.parse(a.publishedAt) : 0),
    );
    const failedSources = sources.filter((_, index) => results[index].status === "rejected").map(({ name }) => name);
    return { articles, total: articles.length, totalPages: 1, hasNext: false, failedSources };
  },
});
