import { useQuery } from "@tanstack/react-query";
import { summaryQuery } from "../api/queries";
import type { Article, SummaryMode } from "../types/news";
import SummaryEvaluation from "./SummaryEvaluation";
import { demoContent, demoSummary } from "../utils/summaryDemo";

export default function ArticleSummary({ article, mode = "summary", autoLoad = false, compact = false, evaluation = false }: {
  article: Article;
  mode?: SummaryMode;
  autoLoad?: boolean;
  compact?: boolean;
  evaluation?: boolean;
}) {
  const hasContent = Boolean(article.permittedContent?.trim());
  const summary = useQuery({ ...summaryQuery(article), enabled: autoLoad && hasContent });
  const buttonClass = "mt-2 rounded-md border border-[#b7cfc0] px-3 py-2 text-[12px] text-[#177c69] hover:bg-[#e2eee5]";
  const text = summary.data
    ? mode === "short"
      ? Array.from(new Intl.Segmenter("vi", { granularity: "sentence" }).segment(summary.data))[0]?.segment.trim() || summary.data
      : summary.data
    : "";
  const isDemo = !text;
  const evaluationPanel = evaluation && <details className="mt-5">
    <summary className="cursor-pointer text-sm font-medium text-[#177c69]">Xem đánh giá demo & bảng đặc trưng</summary>
    {isDemo && <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm leading-7 text-[#435b4b]">
      <p className="font-semibold text-amber-800">Dữ liệu demo · Chủ đề xe buýt điện</p>
      <p className="mt-2">Chưa có bản tóm tắt AI của bài viết này. Phần đánh giá bên dưới sử dụng văn bản mẫu để minh họa.</p>
      <details className="mt-3">
        <summary className="cursor-pointer font-medium">Xem văn bản gốc mẫu</summary>
        <p className="mt-2 whitespace-pre-line">{demoContent}</p>
      </details>
      <p className="mt-3 font-medium">Bản tóm tắt mẫu</p>
      <p className="mt-2">{demoSummary}</p>
    </div>}
    <SummaryEvaluation content={isDemo ? demoContent : article.permittedContent ?? ""} summary={isDemo ? demoSummary : text} isDemo={isDemo} />
  </details>;

  if (!hasContent) return <><p>Chưa có nội dung để tóm tắt. Vui lòng đọc bài gốc.</p>{evaluationPanel}</>;
  if (summary.isFetching) return <><p role="status">Đang tạo tóm tắt…</p>{evaluationPanel}</>;
  if (summary.isError) return (
    <div>
      <p role="alert">{summary.error.message}</p>
      <button type="button" className={buttonClass} onClick={() => void summary.refetch()}>Thử lại tóm tắt</button>
      {evaluationPanel}
    </div>
  );
  if (summary.data) {
    return <>
      <p className={`whitespace-pre-line [overflow-wrap:anywhere] ${compact ? "line-clamp-3" : ""}`}>{text}</p>
      {evaluationPanel}
    </>;
  }
  return <><button type="button" className={buttonClass} onClick={() => void summary.refetch()}>✦ Tạo tóm tắt AI</button>{evaluationPanel}</>;
}
