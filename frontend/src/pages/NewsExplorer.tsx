import { useSearchParams } from "react-router-dom";
import { useNews } from "../context/NewsContext";
import PageHeading from "../components/PageHeading";
import SummaryToggle from "../components/SummaryToggle";
import ArticleGrid from "../components/ArticleGrid";
import { ArticleGridSkeleton, TopicSkeleton } from "../components/Skeleton";
export default function NewsExplorer() {
  const [params, setParams] = useSearchParams();
  const { articles, sources, sourcesLoading, total, sourcesError, retry, page, setPage, totalPages, hasNext, loading, fetching, isPlaceholderData, error, date } = useNews();
  const topic = params.get("topic") ?? "",
    source = params.get("source") ?? "",
    query = params.get("q") ?? "";
  const selectedSource = sources.find((s) => s.id === (source || "vnexpress"));
  const categories = selectedSource?.categories ?? [];
  const selectedCategory = topic || selectedSource?.default_category || "";
  const pageNumbers = [...new Set([1, page - 2, page - 1, page, page + 1, page + 2, totalPages])]
    .filter((number) => number >= 1 && number <= totalPages).sort((a, b) => a - b);
  const mode =
    params.get("mode") === "short"
      ? "short"
      : params.get("mode") === "summary"
        ? "summary"
        : "summary";
  const update = (key: string, value: string) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (key === "source" || key === "topic" || key === "date") next.delete("page");
        if (key === "source") next.delete("topic");
        if (value) next.set(key, value);
        else next.delete(key);
        return next;
      },
      { replace: true },
    );
  };
  const filtered = articles.filter(
    (a) =>
      `${a.title} ${a.description ?? ""}`
        .toLocaleLowerCase("vi")
        .includes(query.toLocaleLowerCase("vi")),
  );
  return (
    <>
      <PageHeading
        label="NEWS EXPLORER"
        title="Khám phá điều bạn quan tâm"
        description="Chọn nguồn và chủ đề để tải tin. Chọn ngày nếu muốn lọc theo ngày đăng; từ khóa lọc trong trang hiện tại."
      />
      <section className="rounded-[13px] border border-[#e3e9e6] bg-white px-[28px] pt-[27px] pb-[22px] shadow-[0_3px_8px_#1e503104] max-[760px]:p-[17px]">
        <div className="flex flex-wrap items-end gap-[20px] [&_label]:grid [&_label]:gap-[10px] [&_label]:text-[13px] [&_label]:text-[#6f8276] [&_label:nth-child(3)]:flex-1 [&_label:nth-child(3)]:min-w-[220px] [&>div_button]:min-h-[40px] [&>div_button]:text-[13px] max-[760px]:gap-[14px] max-[760px]:[&_label]:min-w-[130px] max-[760px]:[&_label]:flex-1 max-[760px]:[&>div]:w-full max-[760px]:[&>div]:justify-center">
          <label>
            Ngày
            <input className="min-h-[48px] rounded-[7px] border border-[#dce5de] bg-white px-[14px] py-[12px] text-[#294b3b] [font:inherit]"
              type="date"
              value={date}
              onChange={(e) => update("date", e.target.value)}
            />
          </label>
          <label>
            Nguồn
            <select className="min-h-[48px] rounded-[7px] border border-[#dce5de] bg-white px-[14px] py-[12px] text-[#294b3b] [font:inherit]"
              value={source}
              onChange={(e) => update("source", e.target.value)}
            >
              <option value="">Nguồn mặc định (VnExpress)</option>
              {sources.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
          </label>
          <label>
            Tìm kiếm
            <input className="min-h-[48px] rounded-[7px] border border-[#dce5de] bg-white px-[14px] py-[12px] text-[#294b3b] [font:inherit]"
              type="search"
              placeholder="Nhập từ khóa…"
              value={query}
              onChange={(e) => update("q", e.target.value)}
            />
          </label>
          <SummaryToggle mode={mode} onChange={(m) => update("mode", m)} />
        </div>
        {sourcesError && <p role="alert" className="mt-4 text-sm text-red-700">{sourcesError} <button onClick={retry} className="underline">Thử lại</button></p>}
        <label className="mt-5 grid max-w-[320px] gap-2 text-[13px] text-[#6f8276]">
          Loại tin
          <select aria-label="Loại tin" disabled={!categories.length} value={selectedCategory} onChange={(e) => update("topic", e.target.value)} className="min-h-[48px] rounded-[7px] border border-[#dce5de] bg-white px-[14px] py-[12px] text-[#294b3b] disabled:opacity-50">
            {!categories.length && <option value="">Đang chờ danh sách loại tin</option>}
            {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <div className="mt-[25px] flex gap-[10px] overflow-x-auto border-t border-[#edf0ee] pt-[17px] [&_button]:flex [&_button]:items-center [&_button]:gap-[8px] [&_button]:rounded-[7px] [&_button]:min-h-[40px] [&_button]:px-[17px] [&_button]:py-[11px] [&_button]:text-[13px] [&_button]:whitespace-nowrap [&_button]:text-[#68766f] [&_button[aria-pressed=true]]:bg-[#177c69] [&_button[aria-pressed=true]]:text-white max-[760px]:mt-[17px] max-[760px]:gap-[5px] max-[760px]:pt-[14px] max-[760px]:[&_button]:px-[12px]">
          {sourcesLoading && <TopicSkeleton />}
          {categories.map((c) => (
            <button
              key={c.id}
              aria-pressed={c.id === selectedCategory}
              onClick={() => update("topic", c.id)}
            >
              {c.name}
            </button>
          ))}
          <button onClick={() => setParams({})}>
            Đặt lại
          </button>
        </div>
      </section>
      <div role="status" className="my-[25px] min-h-4 text-[12px] text-[#799084]">
        {loading ? "Đang tải bài viết…" : isPlaceholderData ? `Đang tải trang ${page}…` : `${filtered.length} bài viết trên trang hiện tại · ${total} bài viết · 6 bài/trang`}
        {fetching && !loading && !isPlaceholderData && " · Đang cập nhật…"}
      </div>
      {loading ? <ArticleGridSkeleton /> : articles.length > 0 || !error ? <div aria-busy={fetching} className={`transition-opacity duration-200 ${isPlaceholderData ? "opacity-60" : "opacity-100"}`}><ArticleGrid articles={filtered} mode={mode} /></div> : null}
      <nav aria-label="Phân trang bài viết" className="my-6 flex flex-wrap items-center justify-center gap-2">
        <button disabled={loading || isPlaceholderData || page <= 1} onClick={() => setPage(page - 1)} className="rounded border px-4 py-2 disabled:opacity-40">Trang trước</button>
        {pageNumbers.map((number, index) => (
          <span key={number} className="flex items-center gap-2">
            {index > 0 && number - pageNumbers[index - 1] > 1 && <span aria-hidden="true">…</span>}
            <button aria-label={`Trang ${number}`} aria-current={page === number ? "page" : undefined} disabled={loading || isPlaceholderData || !!error} onClick={() => setPage(number)} className={`min-h-10 min-w-10 rounded border px-3 py-2 disabled:opacity-40 ${page === number ? "border-[#177c69] bg-[#177c69] text-white" : "border-[#dce5de] bg-white text-[#294b3b]"}`}>{number}</button>
          </span>
        ))}
        <span className="px-2 text-sm text-[#799084]">Trang {page}{totalPages > 0 ? ` / ${totalPages}` : ""}</span>
        <button disabled={loading || isPlaceholderData || !!error || !hasNext} onClick={() => setPage(page + 1)} className="rounded border px-4 py-2 disabled:opacity-40">Trang sau</button>
      </nav>
    </>
  );
}
