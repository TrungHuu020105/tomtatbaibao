import { Link } from "react-router-dom";
import type { Article, SummaryMode } from "../types/news";
import Icon from "./Icon";
import ArticleSummary from "./ArticleSummary";
export default function ArticleCard({
  article: a,
  featured = false,
  mode,
}: {
  article: Article;
  featured?: boolean;
  mode?: SummaryMode;
}) {
  const selectedMode = mode ?? "summary";
  return (
    <article
      className={
        featured
          ? "overflow-hidden rounded-[12px] border border-[#e4eae6] bg-white transition-shadow duration-200 hover:shadow-[0_6px_24px_#20392b0b] max-[760px]:col-span-full col-span-full grid grid-cols-[46%_54%] max-[1000px]:block"
          : "overflow-hidden rounded-[12px] border border-[#e4eae6] bg-white transition-shadow duration-200 hover:shadow-[0_6px_24px_#20392b0b] max-[760px]:col-span-full"
      }
    >
      <Link
        className={
          featured
            ? "group relative block h-full min-h-[330px] w-full overflow-hidden bg-[#dae4de] p-0 min-[1500px]:min-h-[350px] max-[1000px]:h-[230px] max-[1000px]:min-h-0 max-[760px]:h-[260px]"
            : "group relative block h-[180px] w-full overflow-hidden bg-[#dae4de] p-0 max-[1000px]:h-[150px] max-[760px]:h-[190px]"
        }
        to={`/articles/${encodeURIComponent(a.id)}`}
      >
        {a.image && (
          <img
            className={`h-full w-full object-cover transition-transform duration-[400ms] group-hover:scale-[1.035] ${featured ? "object-[45%_center]" : ""}`}
            loading="lazy"
            src={a.image}
            alt={`Ảnh minh họa ${a.category}`}
          />
        )}
        {featured && (
          <span className="absolute top-[18px] left-[17px] rounded-[4px] bg-[#ffffffec] px-[10px] py-[8px] text-[8px] font-semibold tracking-[1px] text-[#347b64]">
            ✦ TIÊU ĐIỂM
          </span>
        )}
      </Link>
      <div className="flex flex-col p-[22px] max-[1000px]:p-[17px] max-[760px]:p-[20px]">
        <div className="flex items-center justify-between gap-[6px] text-[9px] text-[#8b958f] max-[1320px]:flex-wrap">
          <span className="text-[9px] font-semibold text-[#2b8b73]">
            {a.category}
          </span>
          <span>
            {a.source} · {a.time}
          </span>
        </div>
        <Link
          className="mt-[13px] mb-[17px] p-0 text-left"
          to={`/articles/${encodeURIComponent(a.id)}`}
        >
          <h3
            className={
              featured
                ? "line-clamp-3 text-[23px] leading-[1.45] font-semibold tracking-[-.55px] max-[1320px]:text-[21px] max-[1000px]:text-[17px] max-[760px]:text-[23px]"
                : "line-clamp-3 text-[19px] leading-[1.55] font-semibold tracking-[-.55px] max-[1000px]:text-[17px] max-[760px]:text-[18px]"
            }
          >
            {a.title}
          </h3>
        </Link>
        {a.description && (
          <p className="mb-4 shrink-0 [overflow-wrap:anywhere] text-[13px] leading-6 text-[#6d7b72]">
            {a.description}
          </p>
        )}
        <div className="flex-1 rounded-[7px] bg-[#f5f8f5] px-[14px] py-[13px] [&_p]:text-[11px] [&_p]:leading-[1.95] [&_p]:text-[#6d7b72]">
          <div className="mb-[8px] flex items-center gap-[5px] text-[8px] font-[550] tracking-[.6px] text-[#488472] [&_span]:ml-auto [&_span]:text-[7px] [&_span]:tracking-[.3px] [&_span]:text-[#99a99f]">
            <Icon name="spark" size={14} />
            {selectedMode === "short" ? "SIÊU TÓM TẮT" : "TÓM TẮT"}
          </div>
          <ArticleSummary article={a} mode={selectedMode} compact />
        </div>
        <div className="flex items-center justify-between pt-[17px] [&_a]:text-[11px] [&_a]:text-[#43846f]">
          <Link to={`/articles/${encodeURIComponent(a.id)}`}>
            Đọc chi tiết →
          </Link>
        </div>
      </div>
    </article>
  );
}
