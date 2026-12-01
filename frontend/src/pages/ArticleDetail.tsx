import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "react-router-dom";
import { savedArticleQuery } from "../api/archive";
import { toArticle } from "../api/articles";
import { articlesQuery } from "../api/queries";
import { useNews } from "../context/NewsContext";
import ArticleSummaryPreview from "../components/ArticleSummaryPreview";
import NotFound from "./NotFound";
import { ArticleDetailSkeleton } from "../components/Skeleton";
import type { Article } from "../types/news";

function normalizeHeading(text: string) {
  return text.normalize().replace(/\s+/g, " ").trim();
}

function getArticleUrl(pathname: string) {
  // Decode the original segment once so escaped slashes in the article URL survive routing.
  try {
    return decodeURIComponent(pathname.split("/")[2] ?? "");
  } catch {
    return "";
  }
}

export default function ArticleDetail() {
  const { pathname, state } = useLocation();
  const articleId = getArticleUrl(pathname);
  const { articleCache, date } = useNews();
  const [failedImage, setFailedImage] = useState<string>();
  const saved = useQuery(savedArticleQuery(articleId));
  const cachedArticle = articleCache.find((article) => article.id === articleId);
  const feed = useQuery({
    ...articlesQuery("explorer", "", "", 1, date),
    enabled: Boolean(articleId) && !cachedArticle && !saved.data && !saved.isPending,
  });
  const fallback = cachedArticle ?? feed.data?.articles.find((article) => article.id === articleId);
  const stored = saved.data ? toArticle(saved.data) : undefined;
  const article: Article | undefined = stored ? {
    ...stored,
    title: stored.title || fallback?.title || "Bài viết chưa có tiêu đề",
    permittedContent: stored.permittedContent?.trim() ? stored.permittedContent : fallback?.permittedContent,
    description: stored.description || fallback?.description,
    image: stored.image || fallback?.image || "",
    date: stored.date || fallback?.date || "",
    time: stored.time || fallback?.time || "",
    publishedAt: stored.publishedAt ?? fallback?.publishedAt,
  } : fallback;

  if (!articleId) return <NotFound />;
  if (!article) {
    if (saved.isPending || feed.isPending) return <ArticleDetailSkeleton />;
    const failed = saved.isError ? saved : feed.isError ? feed : null;
    if (failed) return <div role="alert" className="my-6 rounded-lg bg-red-50 p-4 text-red-800">
      {failed.error?.message} <button type="button" className="ml-3 underline" onClick={() => void failed.refetch()}>Thử lại</button>
    </div>;
    return <NotFound />;
  }

  const paragraphs =
    article.permittedContent
      ?.split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean) ?? [];

  const firstParagraph = paragraphs[0];

  if (
    firstParagraph &&
    normalizeHeading(firstParagraph) === normalizeHeading(article.title)
  ) {
    paragraphs.shift();
  }

  const canPreview = paragraphs.length > 0 || Boolean(
    article.description?.trim() || saved.data?.summaries.vi || saved.data?.summaries.en,
  );
  const showImage = article.image && article.image !== failedImage;

  return (
    <div className="mx-auto w-full max-w-[1800px] px-4 pb-12 pt-6 sm:px-6 sm:pt-10">
      {/* Quay lại trang khám phá */}
      <Link
        to={state?.fromArchive ? "/articles" : "/explorer"}
        className="inline-flex min-h-9 items-center gap-2 text-[13px] font-semibold text-[#177c69] hover:underline hover:underline-offset-4"
      >
        <span aria-hidden="true">←</span>
        {state?.fromArchive ? "Bài viết đã lưu" : "Khám phá tin tức"}
      </Link>

      {/* Tiêu đề bài báo */}
      <header className="mx-auto mt-5 w-full max-w-[900px] sm:mt-8">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-[13px] leading-5 text-[#566e63]">
          {article.category && (
            <span className="font-semibold text-[#177c69]">
              {article.category}
            </span>
          )}

          {article.source && <span>{article.source}</span>}

          {article.date && (
            <time dateTime={article.date}>
              {article.date.split("-").reverse().join("/")}
            </time>
          )}
        </div>

        <h1
          id="article-title"
          className="mt-3 text-[clamp(28px,4.2vw,44px)] font-bold leading-[1.22] tracking-[-0.035em] [overflow-wrap:anywhere]"
        >
          {article.title}
        </h1>
      </header>

      {/* Ảnh bài báo */}
      {showImage && (
        <figure className="mx-auto mt-6 w-full max-w-[900px] sm:mt-8">
          <img
            className="mx-auto block h-auto max-h-[min(580px,75svh)] w-auto max-w-full rounded-xl object-contain"
            src={article.image}
            alt="Ảnh minh họa"
            onError={() => setFailedImage(article.image)}
          />
        </figure>
      )}

      {/* Bố cục nội dung và tóm tắt AI */}
      <div
        className={`
          mx-auto mt-8 grid w-full
          grid-cols-1 items-start gap-y-6
          sm:mt-10
          ${canPreview ? "xl:grid-cols-[minmax(0,1fr)_minmax(0,4fr)_minmax(0,1fr)] xl:gap-x-5" : ""}
        `}
      >
        {/* Tóm tắt AI bên phải */}
        {canPreview && (
          <aside
            aria-label="Tóm tắt bài viết"
            className="
              order-first mx-auto w-full min-w-0 max-w-[1060px]
              xl:sticky xl:top-24 xl:col-start-3 xl:row-start-1
              xl:order-none xl:mx-0 xl:w-[380px] xl:max-w-none xl:justify-self-start
              xl:max-h-[calc(100dvh-120px)] xl:overflow-y-auto [scrollbar-width:thin]
            "
          >
            <ArticleSummaryPreview key={article.id} variant="sidebar" title={article.title} url={articleId} article={article} />
          </aside>
        )}

        {/* Nội dung chính bài báo */}
        <article
          aria-labelledby="article-title"
          className={`
            mx-auto w-full min-w-0 max-w-[1060px]
            ${canPreview ? "xl:col-start-2 xl:row-start-1" : ""}
          `}
        >
          <section aria-labelledby="article-content-heading">
            {/* Tiêu đề nội dung */}
            <h2
              id="article-content-heading"
              className="
                border-b border-[#dce7e1]
                pb-3 text-[20px] font-semibold
                leading-snug sm:text-[22px]
              "
            >
              Nội dung bài viết
            </h2>

            {/* Nội dung căn đều hai bên */}
            <div
              className="
                mt-5 space-y-5
                text-justify
                text-[16px] sm:text-[17px]
                leading-[1.85]
                text-[#33453f]
                [overflow-wrap:anywhere]
              "
            >
              {paragraphs.length > 0 ? (
                paragraphs.map((paragraph, index) => (
                  <p key={index}>{paragraph}</p>
                ))
              ) : (
                <p className="text-[#566e63]">
                  Chưa lấy được nội dung bài viết.
                </p>
              )}
            </div>

            {/* Nút đọc bài báo gốc */}
            {article.sourceUrl && (
              <a
                className="
                  mt-8 inline-flex min-h-10
                  items-center gap-2 rounded-lg
                  bg-[#177c69] px-4 py-2.5
                  text-[13px] font-semibold text-white
                  transition-colors hover:bg-[#126653]
                "
                href={article.sourceUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                Đọc bài gốc
                <span aria-hidden="true">↗</span>
              </a>
            )}
          </section>
        </article>
      </div>
    </div>
  );
}
