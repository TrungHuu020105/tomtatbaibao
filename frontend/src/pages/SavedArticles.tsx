import { useDeferredValue, useEffect, useRef, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { archiveQuery, archiveQueryKey, importCachedArticles, savedArticleQuery, scanArticles, summarizeSavedArticle } from "../api/archive";
import { safeUrl } from "../api/articles";
import { sourcesQuery } from "../api/queries";
import Icon from "../components/Icon";
import PageHeading from "../components/PageHeading";
import SummaryWorkspace from "../components/SummaryWorkspace";
import { useNews } from "../context/NewsContext";
import { readStorage, writeStorage } from "../utils/storage";

const dateFormat = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh" });
const fieldClass = "min-h-11 w-full rounded-lg border border-[#dce5de] bg-white px-3 py-2 text-sm text-[#294b3b] disabled:opacity-50";
const secondaryButton = "rounded-lg border border-[#dce5de] bg-white px-4 py-2 text-sm font-medium text-[#177c69] hover:bg-[#edf5ef] disabled:cursor-default disabled:opacity-50";
const panel = "rounded-2xl border border-[#e1e9e3] bg-white p-6 max-[760px]:p-5";
const archiveImportKey = "hybrinews-archive-cache-import-v1";

type ArchiveAction = "scan" | "import";

export default function SavedArticles() {
  const client = useQueryClient();
  const { articleCache } = useNews();
  const [scanSource, setScanSource] = useState("vnexpress");
  const [scanCategory, setScanCategory] = useState("");
  const [query, setQuery] = useState("");
  const [source, setSource] = useState("");
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState<"newest" | "oldest">("newest");
  const [page, setPage] = useState(1);
  const [selectedUrl, setSelectedUrl] = useState("");
  const summaryHeading = useRef<HTMLHeadingElement>(null);
  const automaticImportStarted = useRef(false);

  const sources = useQuery(sourcesQuery(false));
  const feed = sources.data?.sources.find((item) => item.id === scanSource);
  const feedCategory = scanCategory || feed?.default_category || "";
  const search = useDeferredValue(query.trim());
  const list = useQuery({ ...archiveQuery({ q: search, source, category, sort, page }), placeholderData: keepPreviousData });
  const detailOptions = savedArticleQuery(selectedUrl);
  const details = useQuery(detailOptions);
  const selectedArticle = details.data;
  const originalUrl = safeUrl(selectedUrl);
  const archive = list.data;

  const archiveAction = useMutation({
    mutationFn: async (action: ArchiveAction) => {
      if (action === "import") {
        const { saved, skipped } = await importCachedArticles(articleCache);
        writeStorage(archiveImportKey, true);
        return `Đã nhập ${saved} bài viết từ trình duyệt.${skipped ? ` Bỏ qua ${skipped} bài không hợp lệ hoặc không rõ nguồn.` : ""}`;
      }
      const { scanned, saved, extracted } = await scanArticles(scanSource, feedCategory);
      if (!scanned) return "Nguồn này hiện chưa có bài trong RSS.";
      return `Đã quét ${scanned} bài và lưu ${saved} bài vào kho. Lấy được nội dung gốc của ${extracted} bài.`;
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: archiveQueryKey });
      void client.invalidateQueries({ queryKey: ["saved-article"] });
    },
  });
  const { mutate } = archiveAction;

  useEffect(() => {
    if (!articleCache.length || automaticImportStarted.current
        || readStorage(archiveImportKey, false, (value): value is boolean => value === true)) return;
    automaticImportStarted.current = true;
    mutate("import");
  }, [articleCache.length, mutate]);

  useEffect(() => {
    if (selectedUrl) summaryHeading.current?.focus();
  }, [selectedUrl]);

  function resetFilters() {
    setQuery("");
    setSource("");
    setCategory("");
    setSort("newest");
    setPage(1);
  }

  return <>
    <PageHeading label="KHO BÀI VIẾT" title="Bài viết đã lưu" description="Quét nguồn tin để lưu bài vào kho. Chọn một bài để tóm tắt và xem dẫn chứng đối chiếu với nội dung gốc." />
    <section aria-labelledby="scan-heading" className={`${panel} mb-6`}>
      <h2 id="scan-heading" className="mb-4 text-lg font-semibold">Quét và lưu bài viết</h2>
      <div className="grid items-end gap-4 min-[760px]:grid-cols-[1fr_1fr_auto] [&_label]:grid [&_label]:gap-2 [&_label]:text-sm [&_label]:text-[#517762]">
        <label>Nguồn cần quét
          <select value={scanSource} onChange={(event) => { setScanSource(event.target.value); setScanCategory(""); archiveAction.reset(); }} disabled={archiveAction.isPending || !sources.data} className={fieldClass}>
            {!sources.data && <option value="vnexpress">VnExpress</option>}
            {sources.data?.sources.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        <label>Chủ đề cần quét
          <select value={feedCategory} onChange={(event) => { setScanCategory(event.target.value); archiveAction.reset(); }} disabled={archiveAction.isPending || !feed} className={fieldClass}>
            {!feed && <option value="">Chờ danh sách chủ đề</option>}
            {feed?.categories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        <button type="button" onClick={() => mutate("scan")} disabled={archiveAction.isPending || !feedCategory} className="flex min-h-11 items-center justify-center gap-2 rounded-lg bg-[#187c69] px-5 py-2 text-sm font-semibold text-white hover:bg-[#126553] disabled:cursor-default disabled:opacity-50">
          <Icon name="search" size={17} />{archiveAction.isPending && archiveAction.variables === "scan" ? "Đang quét và lưu…" : "Quét và lưu"}
        </button>
      </div>
      {sources.isError && <p role="alert" className="mt-4 text-sm text-red-800">Không thể tải danh sách nguồn. <button type="button" onClick={() => void sources.refetch()} className="underline">Thử lại</button></p>}
      {!!articleCache.length && <button type="button" onClick={() => mutate("import")} disabled={archiveAction.isPending} className={`${secondaryButton} mt-4`}>
        {archiveAction.isPending && archiveAction.variables === "import" ? "Đang nhập bài viết…" : `Nhập bài đã cào từ trình duyệt (${articleCache.length})`}
      </button>}
      {archiveAction.isSuccess && <p role="status" className="mt-4 text-sm leading-6 text-[#187c69]">{archiveAction.data}</p>}
      {archiveAction.isError && <p role="alert" className="mt-4 text-sm leading-6 text-red-800">{archiveAction.error.message}</p>}
    </section>

    <section aria-labelledby="archive-heading" className={`${panel} mb-6`}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 id="archive-heading" className="text-lg font-semibold">Kho bài viết</h2>
        <p role="status" className="text-sm text-[#517762]">
          {list.isPending ? "Đang tải kho bài viết…" : list.isPlaceholderData ? "Đang cập nhật danh sách…" : archive ? `${archive.total} / ${archive.all_count} bài viết` : ""}
        </p>
      </div>
      <div className="grid gap-4 min-[760px]:grid-cols-2 min-[1000px]:grid-cols-[2fr_1fr_1fr_1fr] [&_label]:grid [&_label]:gap-2 [&_label]:text-sm [&_label]:text-[#517762]">
        <label>Tìm kiếm
          <input type="search" maxLength={200} placeholder="Tên bài viết hoặc nội dung tóm tắt…" value={query} onChange={(event) => { setQuery(event.target.value); setPage(1); }} className={fieldClass} />
        </label>
        <label>Nguồn tin
          <select value={source} onChange={(event) => { setSource(event.target.value); setPage(1); }} className={fieldClass}>
            <option value="">Tất cả nguồn</option>
            {archive?.sources.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        <label>Chủ đề
          <select value={category} onChange={(event) => { setCategory(event.target.value); setPage(1); }} className={fieldClass}>
            <option value="">Tất cả chủ đề</option>
            {archive?.categories.map((item) => <option key={item}>{item}</option>)}
          </select>
        </label>
        <label>Sắp xếp
          <select value={sort} onChange={(event) => { setSort(event.target.value === "oldest" ? "oldest" : "newest"); setPage(1); }} className={fieldClass}>
            <option value="newest">Lưu mới nhất</option>
            <option value="oldest">Lưu cũ nhất</option>
          </select>
        </label>
      </div>
      {(query || source || category || sort !== "newest") && <button type="button" onClick={resetFilters} className={`${secondaryButton} mt-4`}>Đặt lại bộ lọc</button>}
      {list.isError && <p role="alert" className="mt-4 text-sm text-red-800">{list.error.message} <button type="button" onClick={() => void list.refetch()} className="underline">Thử lại</button></p>}
      {archive && (archive.articles.length ? <div role="region" aria-label="Danh sách bài viết đã lưu" tabIndex={0} aria-busy={list.isFetching} className="mt-5 overflow-x-auto rounded-xl border border-[#e1e9e3]">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="bg-[#edf5ef] text-xs text-[#517762]">
            <tr><th scope="col" className="px-4 py-3">Bài viết</th><th scope="col" className="px-4 py-3">Nguồn tin</th><th scope="col" className="px-4 py-3">Thời gian lưu</th><th scope="col" className="px-4 py-3"><span className="sr-only">Tóm tắt</span></th></tr>
          </thead>
          <tbody>{archive.articles.map((article) => <tr key={article.url} className="border-t border-[#e7ecea] align-middle">
            <th scope="row" className="px-4 py-4 text-left font-normal"><p className="text-xs font-medium text-[#218770]">{article.category_name}</p><p className="mt-1 font-semibold leading-6 text-[#294b3b]">{article.title || "Bài viết chưa có tiêu đề"}</p></th>
            <td className="whitespace-nowrap px-4 py-4 text-[#517762]">{article.source}</td>
            <td className="whitespace-nowrap px-4 py-4 text-xs text-[#517762]">{dateFormat.format(new Date(article.saved_at))}</td>
            <td className="px-4 py-4 text-right"><button type="button" aria-label={`${article.has_summary ? "Xem tóm tắt" : "Chọn bài để tóm tắt"} – ${article.title}`} aria-pressed={selectedUrl === article.url} onClick={() => { setSelectedUrl(article.url); if (selectedUrl === article.url) summaryHeading.current?.focus(); }} className={`${secondaryButton} whitespace-nowrap aria-pressed:bg-[#edf5ef]`}>
              {article.has_summary ? "Xem tóm tắt" : "Chọn bài"}
            </button></td>
          </tr>)}</tbody>
        </table>
      </div> : <p className="mt-5 rounded-xl border border-dashed border-[#dce5de] p-6 text-center text-sm text-[#517762]">
        {archive.all_count ? "Không tìm thấy bài viết phù hợp với bộ lọc." : "Kho chưa có bài viết. Chọn một nguồn để quét hoặc nhập các bài đã cào trong trình duyệt."}
      </p>)}
      {archive && archive.total_pages > 1 && <nav aria-label="Phân trang kho bài viết" className="mt-5 flex flex-wrap items-center justify-end gap-3 text-sm text-[#517762]">
        <button type="button" disabled={list.isFetching || archive.page <= 1} onClick={() => setPage(archive.page - 1)} className={secondaryButton}>Trang trước</button>
        <span>Trang {archive.page} / {archive.total_pages}</span>
        <button type="button" disabled={list.isFetching || archive.page >= archive.total_pages} onClick={() => setPage(archive.page + 1)} className={secondaryButton}>Trang sau</button>
      </nav>}
    </section>

    {selectedUrl && <section aria-labelledby="archived-summary-heading">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 ref={summaryHeading} id="archived-summary-heading" tabIndex={-1} className="text-xl font-semibold focus-visible:outline-[#218770]">{selectedArticle?.title || "Tóm tắt bài đã chọn"}</h2>
        {originalUrl && <a href={originalUrl} target="_blank" rel="noopener noreferrer" className={secondaryButton}>Đọc bài gốc ↗</a>}
      </div>
      {details.isPending && <p role="status" className={panel}>Đang tải nội dung bài viết…</p>}
      {details.isError && <p role="alert" className={`${panel} text-red-800`}>{details.error.message} <button type="button" onClick={() => void details.refetch()} className="underline">Thử lại</button></p>}
      {selectedArticle && <SummaryWorkspace key={selectedArticle.url} article={{
        content: selectedArticle.content ?? "",
        language: ["bbc", "theguardian"].includes(selectedArticle.source_id) ? "en" : "vi",
        summaries: selectedArticle.summaries,
        generate: async (language, signal) => {
          const result = await summarizeSavedArticle(selectedArticle.url, language, signal);
          await client.cancelQueries({ queryKey: detailOptions.queryKey });
          client.setQueryData(detailOptions.queryKey, (current) => current && {
            ...current, summaries: { ...current.summaries, [language]: result },
          });
          void client.invalidateQueries({ queryKey: archiveQueryKey });
          return result;
        },
      }} />}
    </section>}
  </>;
}
