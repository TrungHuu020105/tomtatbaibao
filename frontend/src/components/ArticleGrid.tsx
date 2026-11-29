import type { Article, SummaryMode } from "../types/news";
import ArticleCard from "./ArticleCard";
export default function ArticleGrid({
  articles,
  mode,
  featured = false,
}: {
  articles: Article[];
  mode?: SummaryMode;
  featured?: boolean;
}) {
  return articles.length ? (
    <div className="grid grid-cols-2 gap-[22px] max-[1000px]:gap-[16px]">
      {articles.map((a, i) => (
        <ArticleCard
          key={a.id}
          article={a}
          mode={mode}
          featured={featured && i === 0}
        />
      ))}
    </div>
  ) : (
    <div className="rounded-[12px] border border-dashed border-[#cbd9d0] px-[25px] py-[70px] text-center text-[#749083] [&_h3]:m-[15px] [&_p]:text-[12px] [&_p]:leading-[1.8]">
      <h3>Chưa có bài viết phù hợp</h3>
      <p>Thử thay đổi bộ lọc hoặc trang tin.</p>
    </div>
  );
}
