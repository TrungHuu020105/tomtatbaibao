import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useNews } from "../context/NewsContext";
import SummaryToggle from "../components/SummaryToggle";
import ArticleSummary from "../components/ArticleSummary";
import NotFound from "./NotFound";
import { ArticleDetailSkeleton } from "../components/Skeleton";
export default function ArticleDetail() {
  const { articleId } = useParams();
  const { articleCache, articles, loading, error } = useNews();
  const article =
    articles.find((a) => a.id === articleId) ??
    articleCache.find((a) => a.id === articleId);
  const [mode, setMode] = useState<"short" | "summary">("summary");
  if (!article && loading) return <ArticleDetailSkeleton />;
  if (!article && error) return null;
  if (!article) return <NotFound />;
  return (
    <article className="pt-[32px] [&>div:first-of-type]:mt-[32px]  [&>h1]:text-[38px] [&>h1]:leading-[1.5] max-[760px]:[&>h1]:text-[27px]">
      <Link to="/explorer">← Khám phá tin tức</Link>
      <div className="flex items-center gap-[9px] text-[10px] font-semibold tracking-[1.8px] text-[#668179] max-[760px]:text-[8px]">
        {article.category} · {article.source} · {article.date}
      </div>
      <h1 className="mt-[15px] mb-[13px] text-[43px] leading-[1.35] font-[650] tracking-[-1.8px] [&_span]:text-[#218770]">
        {article.title}
      </h1>
      {article.image && (
        <img
          className="mt-[15px] mb-[30px] h-[360px] w-full rounded-[14px] object-cover max-[760px]:h-[230px]"
          src={article.image}
          alt="Ảnh minh họa"
        />
      )}
      <div className="grid grid-cols-2 gap-[35px] [&_section>p]:my-[20px] [&_section>p]:leading-[2] [&_h2]:text-[22px] [&_section:nth-child(2)>h2]:mt-0 [&_section>div[aria-label]]:my-[15px] max-[1000px]:gap-[20px] max-[760px]:grid-cols-1 max-[760px]:[&_div[aria-label]]:flex-wrap">
        <section>
          <h2>Nội dung bài viết</h2>
          <p className="whitespace-pre-line text-justify">
            {article.permittedContent ??
              "Chưa lấy được nội dung bài viết. Vui lòng đọc tại trang gốc."}
          </p>
          {article.sourceUrl ? (
            <a
              className="mt-[22px] rounded-[7px] bg-[#177c69] px-[20px] py-[12px] text-white inline-block"
              href={article.sourceUrl}
              target="_blank"
              rel="noopener noreferrer"
            >
              Đọc bài gốc ↗
            </a>
          ) : (
            <p className="text-[12px] text-[#839487]">
              Chưa có đường dẫn bài gốc.
            </p>
          )}
        </section>
        <section className="rounded-[12px] border border-[#dfeae2] bg-[#edf5ef] p-[22px] [&_h2]:mt-[20px] [&_h2]:mb-[9px] [&_h2]:text-[23px] [&_h2]:font-[550] [&_h2]:tracking-[-.8px] max-[760px]:col-span-full">
          <h2>✦ AI Summary</h2>
          <SummaryToggle
            mode={mode}
            onChange={(m) => {
              setMode(m);
            }}
          />
          <div className="mt-5 text-[14px] leading-8 text-[#435b4b]">
            <ArticleSummary article={article} mode={mode} autoLoad evaluation />
          </div>
        </section>
      </div>
    </article>
  );
}
