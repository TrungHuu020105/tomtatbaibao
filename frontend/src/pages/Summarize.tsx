import PageHeading from "../components/PageHeading";
import SummaryWorkspace from "../components/SummaryWorkspace";

export default function Summarize() {
  return <>
    <PageHeading label="TÓM TẮT AI" title="Nội dung dài, nắm ý nhanh" description="Tóm tắt bài viết và xem dẫn chứng đối chiếu với nội dung gốc." />
    <SummaryWorkspace />
  </>;
}
