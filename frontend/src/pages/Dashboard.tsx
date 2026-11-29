import { Link } from "react-router-dom";
import { useNews } from "../context/NewsContext";
import ArticleGrid from "../components/ArticleGrid";
import { ArticleGridSkeleton, DigestSkeleton, TopicSkeleton } from "../components/Skeleton";
export default function Dashboard() {
  const { articles, loading, error, sources, sourcesError, retry } = useNews();
  const latest = articles;
  const source = sources.find((s) => s.id === "vnexpress");
  const categories = source?.categories ?? [];
  return (
    <>
      <section className="flex items-center justify-between pt-[48px] pb-[38px] max-[760px]:pt-[32px] max-[760px]:pb-[25px] [&_p]:text-[13px] [&_p]:leading-[1.8] [&_p]:text-[#84918b] max-[760px]:[&_p]:text-[11px]">
        <div>
          <div className="flex items-center gap-[9px] text-[10px] font-semibold tracking-[1.8px] text-[#668179] max-[760px]:text-[8px]">
            <span className="inline-block size-[6px] rounded-full bg-[#2e9b7f]" /> GÓC NHÌN MỚI, MỖI NGÀY
          </div>
          <h1 className="mt-[15px] mb-[13px] text-[43px] leading-[1.35] font-[650] tracking-[-1.8px] [&_span]:text-[#218770] max-[1000px]:text-[37px] max-[760px]:text-[35px]">
            Thế giới chuyển động.
            <br />
            Bạn luôn <span>bắt nhịp.</span>
          </h1>
          <p>
            Cập nhật tin tức từ các nguồn báo bạn quan tâm.
          </p>
        </div>
        <div className="relative flex min-w-[355px] items-center gap-[18px] overflow-hidden rounded-[14px] border border-[#e2ebe4] bg-[#edf4ef] px-[35px] py-[31px] [&_strong]:text-[19px] [&_strong]:leading-[1.6] [&_strong]:font-[550] [&_strong]:tracking-[-.5px] [&_p]:mt-[9px] [&_p]:text-[10px] max-[1000px]:min-w-[280px] max-[1000px]:p-[25px] max-[1000px]:[&_strong]:text-[17px] max-[760px]:hidden">
          <div>
            <strong>
              Một chút thời gian.
              <br />
              Cả một thế giới.
            </strong>
            <p>Chọn ngày. Chọn chủ đề. Khám phá.</p>
            <Link to="/explorer">Khám phá tin tức →</Link>
          </div>
        </div>
      </section>
      <div className="mb-[30px] flex gap-[10px] overflow-x-auto border-t border-[#edf0ee] py-[15px] [&_a]:rounded-[7px] [&_a]:bg-[#edf3ee] [&_a]:px-[17px] [&_a]:py-[11px] [&_a]:text-[12px] [&_a]:whitespace-nowrap [&_a]:text-[#397b65] max-[760px]:gap-[5px]">
        {sourcesError && <p role="alert" className="text-sm text-red-700">{sourcesError} <button onClick={retry} className="underline">Thử lại</button></p>}
        {!source && !sourcesError && <TopicSkeleton />}
        {categories.map((c) => (
          <Link
            key={c.id}
            to={`/explorer?source=vnexpress&topic=${encodeURIComponent(c.id)}`}
          >
            {c.name} ↗
          </Link>
        ))}
      </div>
      <div className="mt-[35px] grid grid-cols-[minmax(0,1fr)_300px] gap-[30px] min-[1500px]:grid-cols-[minmax(0,1fr)_320px] max-[1000px]:grid-cols-[minmax(0,1fr)_260px] max-[1000px]:gap-[20px] max-[760px]:mt-[26px] max-[760px]:grid-cols-1">
        <section>
          <div className="mb-[22px] flex items-center justify-between [&_h2]:text-[19px] [&_h2]:font-semibold [&_h2]:tracking-[-.5px] max-[760px]:flex-wrap max-[760px]:gap-[15px] max-[760px]:[&_h2]:text-[17px]">
            <h2>Tin nổi bật · VnExpress</h2>
            <Link to="/explorer">Xem tất cả →</Link>
          </div>
          {loading && <ArticleGridSkeleton count={5} featured />}
          {!loading && (latest.length > 0 || !error) && <ArticleGrid
            articles={latest}
            featured
          />}
        </section>
        <aside className="pt-0 max-[760px]:grid max-[760px]:grid-cols-2 max-[760px]:gap-[20px]">
          <section className="rounded-[12px] border border-[#dfeae2] bg-[#edf5ef] p-[22px] [&_h2]:mt-[20px] [&_h2]:mb-[9px] [&_h2]:text-[23px] [&_h2]:font-[550] [&_h2]:tracking-[-.8px] max-[760px]:col-span-full">
            <div className="flex items-center gap-[9px] text-[10px] font-semibold tracking-[1.8px] text-[#668179] max-[760px]:text-[8px]">BẢN TIN NHANH</div>
            <h2>Một vòng hôm nay</h2>
            <p className="text-[10px] leading-[1.9] text-[#7b9081]">Những chuyển động đáng chú ý.</p>
            {loading && <div className="mt-5"><DigestSkeleton /></div>}
            {latest.slice(0, 3).map((a, i) => (
              <Link className="flex w-full gap-[12px] border-b border-[#dbe7dd] py-[19px] text-left [&_small]:text-[9px] [&_small]:text-[#658570] [&_p]:mt-[5px] [&_p]:text-[11px] [&_p]:leading-[1.8] [&_p]:text-[#435b4b]" to={`/articles/${encodeURIComponent(a.id)}`} key={a.id}>
                <span className="text-[20px] leading-[1.5] font-[450] text-[#a3bba9]">0{i + 1}</span>
                <div>
                  <small>{a.category}</small>
                  <p>{a.title}</p>
                </div>
              </Link>
            ))}
            <Link className="mt-[20px] block text-[#187c69]" to="/digest">
              Đọc bản tin ngày →
            </Link>
          </section>
        </aside>
      </div>
    </>
  );
}
