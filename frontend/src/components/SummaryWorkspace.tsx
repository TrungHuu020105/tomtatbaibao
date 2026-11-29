import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { summarizeWithComparison, type SummaryResult } from "../api/articles";
import Icon from "./Icon";

const secondaryButton = "rounded-lg border border-[#dce5de] px-4 py-2 text-sm text-[#517762] hover:bg-[#f3f7f4] disabled:cursor-not-allowed disabled:opacity-50";
const panel = "rounded-2xl border border-[#e1e9e3] bg-white p-6 max-[760px]:p-5";
const fieldLabels: Record<string, string> = {
  claim: "Nhận định", text: "Nội dung", evidence: "Dẫn chứng", status: "Trạng thái",
  verdict: "Kết luận", reason: "Lý do", original: "Ban đầu", revised: "Sau chỉnh sửa",
  before: "Trước", after: "Sau", supported: "Có căn cứ", score: "Điểm", sentence: "Câu văn",
};

function Claim({ claim, index }: { claim: Record<string, unknown>; index: number }) {
  const supported = claim.status === "supported";
  const verdict = supported ? "Có dẫn chứng hỗ trợ" : claim.status === "contradicted" ? "Mâu thuẫn với nội dung gốc" : "Cần kiểm tra thêm";
  return <li className="min-w-0 rounded-xl border border-[#e1e9e3] p-5 text-sm leading-7">
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h4 className="font-semibold">Nhận định {index + 1}</h4>
      <span className={`rounded-md px-2 py-1 text-xs font-medium ${supported ? "bg-[#edf5ef] text-[#187c69]" : "bg-amber-50 text-amber-800"}`}>{verdict}</span>
    </div>
    <p className="whitespace-pre-wrap break-words text-[#365346]">{typeof claim.claim === "string" ? claim.claim : "API chưa cung cấp nội dung nhận định."}</p>
    {typeof claim.premise === "string" && claim.premise && <blockquote className="mt-4 border-l-2 border-[#b7cfc0] pl-4"><p className="mb-1 text-xs font-semibold text-[#75877b]">Đoạn gốc đối chiếu</p><p className="whitespace-pre-wrap break-words">{claim.premise}</p></blockquote>}
    {Array.isArray(claim.conflicts) && claim.conflicts.length > 0 && <div className="mt-3"><h5 className="font-semibold text-amber-800">Điểm mâu thuẫn</h5>{detailValue(claim.conflicts)}</div>}
    {claim.missing != null && typeof claim.missing === "object" && Object.keys(claim.missing).length > 0 && <div className="mt-3"><h5 className="font-semibold text-amber-800">Thông tin thiếu căn cứ</h5>{detailValue(claim.missing)}</div>}
  </li>;
}

function detailValue(value: unknown): ReactNode {
  if (value == null) return "—";
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (Array.isArray(value)) return <ul className="space-y-2">{value.map((item, index) => <li key={index}>{detailValue(item)}</li>)}</ul>;
  if (typeof value === "object") return <dl className="space-y-2">{Object.entries(value).map(([key, item]) => <div key={key}><dt className="text-xs font-semibold text-[#75877b]">{fieldLabels[key] ?? key.replaceAll("_", " ")}</dt><dd className="mt-1 whitespace-pre-wrap break-words">{detailValue(item)}</dd></div>)}</dl>;
  return String(value);
}

type SummaryLanguage = SummaryResult["language"];

type SavedSummaryInput = {
  content: string;
  language: SummaryLanguage;
  summaries: Partial<Record<SummaryLanguage, SummaryResult>>;
  generate: (language: SummaryLanguage, signal: AbortSignal) => Promise<SummaryResult>;
};

export default function SummaryWorkspace({ article }: { article?: SavedSummaryInput }) {
  const fieldId = useId();
  const [inputContent, setInputContent] = useState("");
  const content = article?.content ?? inputContent;
  const [language, setLanguage] = useState<SummaryLanguage>(article?.language ?? "en");
  const [results, setResults] = useState<Partial<Record<SummaryLanguage, SummaryResult>>>({});
  const result = (article?.summaries ?? results)[language];
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [copyStatus, setCopyStatus] = useState("");
  const controller = useRef<AbortController | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  useEffect(() => () => controller.current?.abort(), []);

  function resetFeedback() {
    setError("");
    setCopyStatus("");
  }

  function changeContent(value: string) {
    setInputContent(value);
    setResults({});
    resetFeedback();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!content.trim() || controller.current) return;
    const request = new AbortController();
    controller.current = request;
    resetFeedback();
    setLoading(true);
    try {
      const response = article
        ? await article.generate(language, request.signal)
        : await summarizeWithComparison(content, "", request.signal, language);
      if (!article && !request.signal.aborted) setResults((previous) => ({ ...previous, [language]: response }));
    } catch (cause) {
      if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : "Không thể tạo tóm tắt. Vui lòng thử lại.");
    } finally {
      if (!request.signal.aborted) {
        controller.current = null;
        setLoading(false);
      }
    }
  }

  async function copySummary() {
    try {
      await navigator.clipboard.writeText(result?.summary ?? "");
      setCopyStatus("Đã sao chép bản tóm tắt.");
    } catch {
      setCopyStatus("Không thể sao chép tự động. Bạn có thể chọn và sao chép nội dung bên dưới.");
    }
  }

  const status = result?.verification_status;
  const statusText = status === "VERIFIED" ? "Đã xác minh" : status === "FALLBACK" ? "Đã dùng bản tóm tắt dự phòng" : status === "REVIEW_REQUIRED" ? "Cần kiểm tra lại" : "Chưa có kết quả xác minh";

  return <>
    <div className="grid items-start gap-6 min-[900px]:grid-cols-2">
      <form onSubmit={handleSubmit} className={`${panel} min-w-0`}>
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <label htmlFor={`${fieldId}-content`} className="text-lg font-semibold">Nội dung gốc</label>
          {!article && <button type="button" className={secondaryButton} disabled={loading || !content} onClick={() => { changeContent(""); inputRef.current?.focus(); }}>Xóa nội dung</button>}
        </div>
        <label htmlFor={`${fieldId}-language`} className="mb-2 block text-sm font-medium">Ngôn ngữ bài viết</label>
        <select id={`${fieldId}-language`} value={language} disabled={loading} onChange={(event) => { setLanguage(event.target.value as SummaryLanguage); resetFeedback(); }} className="w-full rounded-lg border border-[#dce5de] bg-white px-3 py-3" aria-describedby={`${fieldId}-language-hint`}>
          <option value="en">Tiếng Anh · Có đối chiếu</option>
          <option value="vi">Tiếng Việt</option>
        </select>
        <p id={`${fieldId}-language-hint`} className="mb-5 mt-2 text-xs leading-6 text-[#75877b]">{language === "en" ? "Tạo bản tóm tắt tiếng Anh kèm dẫn chứng và kết quả xác minh." : "Tạo bản tóm tắt tiếng Việt. API hiện chưa hỗ trợ đối chiếu cho tiếng Việt."}</p>
        <textarea
          ref={inputRef}
          id={`${fieldId}-content`}
          value={content}
          onChange={(event) => changeContent(event.target.value)}
          placeholder={article ? "Chưa trích xuất được nội dung bài viết." : "Dán bài viết hoặc đoạn văn bản cần tóm tắt vào đây…"}
          maxLength={article ? undefined : 60000}
          readOnly={Boolean(article)}
          required={!article}
          disabled={loading}
          aria-describedby={`${fieldId}-content-hint`}
          className="min-h-[340px] w-full resize-y rounded-xl border border-[#dce5de] bg-[#fbfcfb] p-4 leading-7 placeholder:text-[#8a9991] focus:border-[#218770] focus:outline-2 focus:outline-offset-2 focus:outline-[#3aaf98] disabled:opacity-60"
        />
        <p id={`${fieldId}-content-hint`} className="mt-3 text-xs text-[#75877b]">
          {content.length.toLocaleString("vi-VN")} {article ? "ký tự" : "/ 60.000 ký tự"}
          {article && content.length > 60000 && " · AI sẽ xử lý 60.000 ký tự đầu tiên."}
        </p>
        <button type="submit" disabled={loading || !content.trim()} className="mt-5 flex min-h-12 w-full items-center justify-center gap-2 rounded-lg bg-[#187c69] px-5 py-3 font-semibold text-white hover:bg-[#126553] disabled:cursor-not-allowed disabled:opacity-50"><Icon name="spark" size={18} />{loading ? "Đang xử lý…" : error ? "Thử lại" : result ? "Tạo lại tóm tắt" : "Tạo tóm tắt"}</button>
      </form>
      <section aria-labelledby={`${fieldId}-result`} aria-busy={loading} className={`${panel} min-h-[460px] min-w-0`}>
        <div className="mb-5 flex min-h-10 items-center justify-between gap-3">
          <h2 id={`${fieldId}-result`} className="text-lg font-semibold">Bản tóm tắt</h2>
          {!loading && result?.summary && <button type="button" className={secondaryButton} onClick={() => void copySummary()}>Sao chép</button>}
        </div>
        {loading ? <div role="status" className="rounded-xl bg-[#edf5ef] p-6 leading-7 text-[#517762]">{language === "en" ? "AI đang tóm tắt và đối chiếu các nhận định với nội dung gốc…" : "AI đang đọc nội dung và tổng hợp những ý chính…"}</div>
          : error ? <p role="alert" className="rounded-xl bg-red-50 p-5 leading-7 text-red-800">{error}</p>
          : result ? <>
            <p role="status" className={`mb-5 rounded-lg px-3 py-2 text-sm font-medium ${status === "VERIFIED" ? "bg-[#edf5ef] text-[#187c69]" : "bg-amber-50 text-amber-800"}`}>{statusText}</p>
            {status === "REVIEW_REQUIRED" ? <p className="leading-8 text-[#365346]">API chưa xác minh được bản tóm tắt nên chưa trả nội dung. Hãy kiểm tra các dẫn chứng bên dưới và thử lại với văn bản rõ ràng, đầy đủ hơn.</p> : <p className="whitespace-pre-wrap break-words leading-8 text-[#365346]">{result.summary}</p>}
            <p className="mt-6 border-t border-[#e7ecea] pt-4 text-xs leading-6 text-[#75877b]">Nội dung do AI tạo. Hãy kiểm tra lại văn bản gốc khi cần thông tin chính xác.</p>
          </> : <div className="flex min-h-[340px] flex-col items-center justify-center rounded-xl border border-dashed border-[#dce5de] px-6 text-center text-[#75877b]"><span className="mb-4 rounded-2xl bg-[#edf5ef] p-4 text-[#218770]"><Icon name="spark" size={28} /></span><h3 className="mb-2 text-base text-[#365346]">Những ý chính sẽ xuất hiện ở đây</h3><p className="text-sm leading-7">{article ? (content.trim() ? "Chọn ngôn ngữ và nhấn “Tạo tóm tắt” để lưu kết quả cho bài này." : "Bài này cần có nội dung gốc để tạo tóm tắt.") : "Chọn ngôn ngữ, dán nội dung và nhấn “Tạo tóm tắt”."}</p></div>}
        <p role="status" className="mt-3 text-sm leading-6 text-[#517762]">{copyStatus}</p>
      </section>
    </div>
    {result && !loading && <section aria-labelledby={`${fieldId}-comparison`} className={`${panel} mt-6`}>
      <h2 id={`${fieldId}-comparison`} className="text-lg font-semibold">Đối chiếu với nội dung gốc</h2>
      <p className="mt-2 text-sm leading-7 text-[#75877b]">Dẫn chứng và kết quả kiểm tra do API trả về cho bài viết này.</p>
      {result.evidence?.trim() ? <div className="mt-5 rounded-xl bg-[#f3f7f4] p-5"><h3 className="mb-3 font-semibold">Dẫn chứng từ bài viết</h3><p className="whitespace-pre-wrap break-words leading-8 text-[#365346]">{result.evidence}</p></div> : <p className="mt-5 text-sm text-[#75877b]">API chưa trả về dẫn chứng đối chiếu.</p>}
      {!!result.claims?.length && <div className="mt-6"><h3 className="mb-3 font-semibold">Các nhận định được kiểm tra ({result.claims.length})</h3><ol className="grid gap-4 min-[900px]:grid-cols-2">{result.claims.map((claim, index) => <Claim key={index} claim={claim} index={index} />)}</ol></div>}
      {!!result.edits?.length && <details className="mt-6"><summary className="cursor-pointer font-semibold text-[#187c69]">Chỉnh sửa sau đối chiếu ({result.edits.length})</summary><ol className="mt-4 space-y-4">{result.edits.map((edit, index) => <li key={index} className="rounded-xl border border-[#e1e9e3] p-4 text-sm leading-7">{detailValue(edit)}</li>)}</ol></details>}
    </section>}
  </>;
}
