import { useState } from "react";
import {
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  archiveQueryKey,
  savedArticleQuery,
  summarizeSavedArticle,
  type SummaryLanguage,
} from "../api/archive";
import { ApiError } from "../api/client";
import type { Article, SummaryMode } from "../types/news";

const sentences = new Intl.Segmenter("vi", { granularity: "sentence" });
const buttonClass =
  "mt-2 rounded-md border border-[#b7cfc0] px-3 py-2 text-[12px] text-[#177c69] hover:bg-[#e2eee5]";

export default function ArticleSummary({
  article,
  url = article?.id ?? "",
  mode = "summary",
  compact = false,
  showLanguageSelector = false,
}: {
  article?: Article;
  url?: string;
  mode?: SummaryMode;
  compact?: boolean;
  showLanguageSelector?: boolean;
}) {
  const client = useQueryClient();
  const [selectedLanguage, setSelectedLanguage] = useState<SummaryLanguage>();
  const savedOptions = savedArticleQuery(url);
  const saved = useQuery(savedOptions);
  const englishSource =
    saved.data?.source_id === "bbc" || saved.data?.source_id === "theguardian";
  const sourceLanguage =
    saved.data?.summary_language ?? (englishSource ? "en" : "vi");
  const summaries = saved.data?.summaries;
  const sourceSummary = summaries?.[sourceLanguage];
  const otherLanguage = sourceLanguage === "en" ? "vi" : "en";
  const canSwitchSummary =
    showLanguageSelector && Boolean(summaries?.[otherLanguage]);
  const displayLanguage =
    canSwitchSummary && selectedLanguage === otherLanguage
      ? otherLanguage
      : sourceLanguage;

  const canGenerate =
    Boolean(saved.data?.content?.trim()) && !sourceSummary?.summary;
  const mutationKey = ["saved-article-summary", url];
  const generating = useIsMutating({ mutationKey, exact: true }) > 0;
  const generation = useMutation({
    mutationKey,
    mutationFn: () => summarizeSavedArticle(url, sourceLanguage),
    onSuccess: async (summary) => {
      await client.cancelQueries({
        queryKey: savedOptions.queryKey,
        exact: true,
      });
      client.setQueryData(
        savedOptions.queryKey,
        (previous) =>
          previous && {
            ...previous,
            summaries: { ...previous.summaries, [summary.language]: summary },
          },
      );
      setSelectedLanguage(undefined);
      void client.invalidateQueries({ queryKey: archiveQueryKey });
    },
    onError: (error) => {
      if (
        error instanceof ApiError &&
        (error.status === 404 || error.status === 409)
      ) {
        void client.invalidateQueries({
          queryKey: savedOptions.queryKey,
          exact: true,
        });
      }
    },
  });

  if (saved.isPending) return <p role="status">Đang tải tóm tắt đã lưu…</p>;
  if (generating) return <p role="status">Đang tạo tóm tắt.</p>;
  if (saved.data === null && !saved.isError)
    return <p>Lưu bài viết vào kho để tạo tóm tắt.</p>;

  const result = summaries?.[displayLanguage];
  const summary = result?.summary ?? "";
  const text =
    mode === "short"
      ? sentences.segment(summary).containing(0)?.segment.trim() || summary
      : summary;
  return (
    <>
      {saved.isError && (
        <p role="alert" className="text-xs leading-5 text-red-800">
          {saved.error.message}{" "}
          <button
            type="button"
            className="underline"
            onClick={() => void saved.refetch()}
          >
            Tải lại
          </button>
        </p>
      )}
      {canSwitchSummary && (
        <label className="mb-3 flex flex-wrap items-center gap-2 text-xs text-[#517762]">
          Xem bản tóm tắt đã lưu
          <select
            value={displayLanguage}
            onChange={(event) =>
              setSelectedLanguage(event.target.value as SummaryLanguage)
            }
            className="rounded-md border border-[#dce5de] bg-white px-2 py-1 text-[#294b3b]"
          >
            <option value="vi">Tiếng Việt</option>
            <option value="en">Tiếng Anh</option>
          </select>
        </label>
      )}
      {text ? (
        <p
          className={`whitespace-pre-line [overflow-wrap:anywhere] ${compact ? "line-clamp-3" : ""}`}
        >
          {text}
        </p>
      ) : (
        result && <p role="status">Chưa có bản tóm tắt.</p>
      )}
      {generation.error && <p role="alert">{generation.error.message}</p>}
      {canGenerate ? (
        <button
          type="button"
          className={buttonClass}
          onClick={() => generation.mutate()}
        >
          {generation.error
            ? "Thử lại tóm tắt"
            : sourceSummary
              ? "Tạo lại tóm tắt"
              : "✦ Tạo tóm tắt AI"}
        </button>
      ) : (
        !result &&
        !saved.isError && <p>Bài đã lưu chưa có nội dung gốc để tạo tóm tắt.</p>
      )}
    </>
  );
}
