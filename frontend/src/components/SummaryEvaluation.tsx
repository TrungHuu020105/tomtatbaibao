import { useMemo } from "react";
import { demoReference, sentenceFeatures } from "../utils/summaryDemo";

const metrics = [
  { name: "ROUGE-1", precision: 0.72, recall: 0.68, f1: 0.6994, description: "Độ trùng khớp từng từ" },
  { name: "ROUGE-2", precision: 0.49, recall: 0.45, f1: 0.4691, description: "Độ trùng khớp cặp từ liên tiếp" },
  { name: "ROUGE-L", precision: 0.65, recall: 0.61, f1: 0.6294, description: "Chuỗi từ chung dài nhất" },
];
const percent = (value: number) => `${(value * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%`;

export default function SummaryEvaluation({ content, summary, isDemo = false }: {
  content: string;
  summary: string;
  isDemo?: boolean;
}) {
  const rows = useMemo(() => sentenceFeatures(content, summary), [content, summary]);
  return (
    <section aria-label="Đánh giá và đặc trưng bản tóm tắt" className="mt-6 min-w-0 rounded-2xl border border-[#e1e9e3] bg-white p-6 max-[760px]:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Đánh giá & bảng đặc trưng</h2>
        <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-800">Điểm ROUGE giả lập</span>
      </div>
      <p className="mt-3 text-sm leading-6 text-[#75877b]">Điểm bên dưới là dữ liệu minh họa giao diện, chưa được tính từ mô hình hay API. ROUGE cần bản tóm tắt tham chiếu để đánh giá mức độ trùng khớp, không phản ánh độ chính xác thông tin.</p>
      <div className="mt-5 grid gap-4 min-[640px]:grid-cols-3">
        {metrics.map((metric) => (
          <div key={metric.name} className="rounded-xl border border-[#dce5de] bg-[#f8faf9] p-4">
            <h3 className="text-sm text-[#365346]">{metric.name}</h3>
            <p className="mt-2 text-3xl font-semibold tracking-tight text-[#187c69]">{percent(metric.f1)} <span className="text-xs font-normal text-[#75877b]">F1</span></p>
            <div aria-hidden="true" className="mt-3 h-1.5 overflow-hidden rounded-full bg-[#e1e9e3]"><div className="h-full rounded-full bg-[#218770]" style={{ width: percent(metric.f1).replace(",", ".") }} /></div>
            <dl className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-xs text-[#517762]">
              <div><dt>Precision</dt><dd className="mt-1 font-semibold">{percent(metric.precision)}</dd></div>
              <div><dt>Recall</dt><dd className="mt-1 font-semibold">{percent(metric.recall)}</dd></div>
            </dl>
            <p className="mt-3 text-xs leading-5 text-[#75877b]">{metric.description}</p>
          </div>
        ))}
      </div>
      {isDemo && <details className="mt-4 rounded-lg bg-[#f3f7f4] p-4 text-sm leading-7 text-[#517762]"><summary className="cursor-pointer font-medium">Bản tóm tắt tham chiếu mẫu</summary><p className="mt-2">{demoReference}</p><p className="mt-2 text-xs">Văn bản minh họa; các điểm ROUGE ở trên là số giả lập cố định.</p></details>}
      <div className="mt-7 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-base font-semibold">Bảng đặc trưng từng câu</h3>
        <span className="text-xs text-[#75877b]">{rows.length} câu · {rows.filter((row) => row.selected).length} câu trích nguyên văn</span>
      </div>
      <p className="mt-2 text-xs leading-6 text-[#75877b]">Đặc trưng được tính trực tiếp từ văn bản: vị trí câu / tổng số câu, số đơn vị chữ hoặc số (bỏ dấu câu) và tỷ lệ từ xuất hiện trong tóm tắt. “Trích nguyên văn” chỉ đánh dấu câu được giữ nguyên, không xác định câu đã được diễn đạt lại.</p>
      <div role="region" aria-label="Bảng đặc trưng, có thể cuộn ngang" tabIndex={0} className="mt-4 max-h-[440px] overflow-auto rounded-xl border border-[#e1e9e3] focus-visible:outline-2 focus-visible:outline-[#218770]">
        <table className="w-full min-w-[680px] text-left text-sm">
          <caption className="sr-only">Các đặc trưng cơ bản của từng câu trong văn bản gốc</caption>
          <thead className="sticky top-0 bg-[#edf5ef] text-xs text-[#517762]"><tr>{["Câu", "Nội dung", "Vị trí", "Độ dài", "Trùng từ", "Trích nguyên văn"].map((label) => <th key={label} scope="col" className="px-4 py-3 font-semibold">{label}</th>)}</tr></thead>
          <tbody>{rows.map((row, index) => <tr key={index} className="border-t border-[#e7ecea] align-top text-[#435b4b]">
            <th scope="row" className="px-4 py-4 font-medium">{index + 1}</th>
            <td className="min-w-[260px] px-4 py-4 leading-6">{row.sentence}</td>
            <td className="px-4 py-4 tabular-nums">{percent(row.position)}</td>
            <td className="px-4 py-4 tabular-nums">{row.length}</td>
            <td className="px-4 py-4 tabular-nums">{percent(row.overlap)}</td>
            <td className="px-4 py-4"><span className={`whitespace-nowrap rounded-full px-2 py-1 text-xs ${row.selected ? "bg-[#e2eee5] text-[#177c69]" : "bg-[#f3f5f4] text-[#75877b]"}`}>{row.selected ? "Có" : "Không"}</span></td>
          </tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}
