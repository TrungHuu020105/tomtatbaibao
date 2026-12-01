import { Link, useSearchParams } from "react-router-dom";
import { useNews } from "../context/NewsContext";
import PageHeading from "../components/PageHeading";
import { DigestSkeleton } from "../components/Skeleton";
import ArticleSummary from "../components/ArticleSummary";
export default function DailyDigest() {
  const [, setParams] = useSearchParams();
  const { articles: daily, loading, error, date, failedSources, retry } = useNews();
  return (
    <>
      <PageHeading
        label="DAILY DIGEST"
        title="Một ngày, những điều đáng đọc"
        description="Tin tức theo ngày bạn chọn, mặc định là hôm nay. Tạo tóm tắt AI cho những tin bạn quan tâm."
      />
      <label className="flex items-center gap-[15px]">
        Ngày bản tin{" "}
        <input className="min-h-[42px] rounded-[7px] border border-[#dce5de] bg-white px-[12px] py-[10px] text-[#294b3b] [font:inherit]"
          type="date"
          value={date}
          onChange={(e) =>
            setParams({ date: e.target.value }, { replace: true })
          }
        />
      </label>
      <div className="my-[25px] flex gap-[25px] rounded-[12px] bg-[#edf5ef] p-[24px] text-[#517762] max-[760px]:gap-[15px] max-[760px]:p-[18px] max-[760px]:text-[12px]">
        <strong>{loading ? "Đang tải bản tin…" : `${daily.length} bài viết`}</strong>
        <span>{new Set(daily.map((a) => a.category)).size} chủ đề</span>
        <span>{new Set(daily.map((a) => a.source)).size} nguồn</span>
      </div>
      {!!failedSources.length && <p role="alert" className="text-sm text-red-800">
        Chưa tải được tin từ {failedSources.join(", ")}. <button type="button" className="underline" onClick={retry}>Thử lại</button>
      </p>}
      <section className="[&_article]:my-[18px] [&_article]:flex [&_article]:gap-[25px] [&_article]:rounded-[12px] [&_article]:border [&_article]:border-[#e1e9e3] [&_article]:bg-white [&_article]:p-[25px] [&_h2]:my-[9px] [&_h2]:text-[21px] [&_h2]:leading-[1.6] [&_p]:mb-[12px] [&_p]:leading-[1.9] [&_p]:text-[#75877b] [&_a]:text-[#285e47] max-[760px]:[&_article]:gap-[15px] max-[760px]:[&_article]:p-[20px] max-[760px]:[&_h2]:text-[18px] max-[760px]:[&_p]:text-[12px]">
        {loading ? <DigestSkeleton /> : daily.length ? (
          daily.map((a, i) => (
            <article key={a.id}>
              <span className="text-[20px] leading-[1.5] font-[450] text-[#a3bba9]">0{i + 1}</span>
              <div>
                <span className="text-[9px] font-semibold text-[#2b8b73]">
                  {a.source} · {a.category} · {a.time}
                </span>
                <h2>
                  <Link to={`/articles/${encodeURIComponent(a.id)}`}>{a.title}</Link>
                </h2>
                <ArticleSummary article={a} />
                <Link to={`/articles/${encodeURIComponent(a.id)}`}>Đọc chi tiết →</Link>
              </div>
            </article>
          ))
        ) : !error ? (
          <div className="rounded-[12px] border border-dashed border-[#cbd9d0] px-[25px] py-[70px] text-center text-[#749083] [&_h3]:m-[15px] [&_p]:text-[12px] [&_p]:leading-[1.8]">
            Chưa có bài viết đã tải cho ngày này.
          </div>
        ) : null}
      </section>
    </>
  );
}
