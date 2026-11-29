import type { SummaryMode } from "../types/news";
export default function SummaryToggle({
  mode,
  onChange,
}: {
  mode: SummaryMode;
  onChange: (mode: SummaryMode) => void;
}) {
  return (
    <div className="flex gap-[3px] rounded-[8px] bg-[#f3f5f3] p-[4px]" aria-label="Độ dài tóm tắt">
      {(["summary", "short"] as const).map((value) => (
        <button
          key={value}
          aria-pressed={mode === value}
          className="flex items-center gap-[7px] rounded-[5px] px-[12px] py-[9px] text-[11px] whitespace-nowrap text-[#738079] aria-pressed:bg-white aria-pressed:font-[550] aria-pressed:text-[#1a806b] aria-pressed:shadow-[0_1px_4px_#153f2215] max-[1000px]:px-[8px]"
          onClick={() => onChange(value)}
        >
          {value === "summary"
            ? "✦ Tóm tắt nhiều câu"
            : "ϟ Siêu tóm tắt · 1 câu"}
        </button>
      ))}
    </div>
  );
}
