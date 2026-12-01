import { useId, useState } from "react";
import type { Article } from "../types/news";
import ArticleSummary from "./ArticleSummary";
import Icon from "./Icon";

export default function ArticleSummaryPreview({ title, url, article, sourceUrl, variant = "popover" }: {
  title: string;
  url: string;
  article?: Article;
  sourceUrl?: string;
  variant?: "popover" | "sidebar";
}) {
  const id = useId();
  const [opened, setOpened] = useState(false);

  if (variant === "sidebar") {
    return (
      <details open className="article-summary-disclosure group rounded-xl border border-[#dce7e1] bg-white">
        <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-xl px-4 py-3 text-[14px] font-semibold text-[#177c69] hover:bg-[#edf5ef] focus-visible:outline-2 focus-visible:outline-offset-[-3px] focus-visible:outline-[#3aaf98] [&::-webkit-details-marker]:hidden">
          <Icon name="spark" size={16} />
          Tóm tắt AI
          <span className="ml-auto rotate-90 group-open:-rotate-90"><Icon name="arrow" size={15} /></span>
        </summary>
        <div className="border-t border-[#dce7e1] p-4 text-sm leading-6 text-[#365346]">
          <ArticleSummary url={url} article={article} showLanguageSelector />
        </div>
      </details>
    );
  }

  return <>
    <button type="button" aria-label={`Tóm tắt – ${title}`} popoverTarget={id} className="inline-flex min-h-9 items-center gap-1.5 whitespace-nowrap rounded-full border border-[#c5ded3] bg-white px-3 text-xs font-semibold text-[#177c69] shadow-sm transition-colors hover:border-[#218770] hover:bg-[#edf5ef]">
      <Icon name="spark" size={14} />
      Tóm tắt
    </button>
    <section id={id} popover="auto" onToggle={(event) => { if (event.newState === "open") setOpened(true); }} aria-labelledby={`${id}-heading`} className="article-summary-preview fixed max-h-[min(22rem,calc(100dvh-2rem))] w-[min(22rem,calc(100%-2rem))] overflow-y-auto rounded-2xl border border-[#dce5de] bg-white p-4 text-left text-[#202e30] shadow-xl shadow-[#17372b]/15">
      <div className="flex items-center justify-between gap-2">
        <h2 id={`${id}-heading`} className="text-sm font-semibold">Bản tóm tắt</h2>
        <button type="button" popoverTarget={id} popoverTargetAction="hide" aria-label="Đóng bản tóm tắt" className="grid size-8 shrink-0 place-items-center rounded-full text-lg text-[#517762] hover:bg-[#edf5ef]"><span aria-hidden="true">×</span></button>
      </div>
      <div className="text-sm leading-6 text-[#365346]">
        {opened && <ArticleSummary url={url} article={article} showLanguageSelector />}
        {sourceUrl && <a href={sourceUrl} target="_blank" rel="noopener noreferrer" className="mt-3 inline-block text-xs font-medium text-[#177c69] underline underline-offset-4">Đọc bài gốc ↗</a>}
      </div>
    </section>
  </>;
}
