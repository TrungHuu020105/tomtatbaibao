import { Link } from "react-router-dom";
export default function NotFound() {
  return (
    <section className="rounded-[12px] border border-dashed border-[#cbd9d0] px-[25px] py-[70px] text-center text-[#749083] [&_h3]:m-[15px] [&_p]:text-[12px] [&_p]:leading-[1.8]">
      <h1 className="mt-[15px] mb-[13px] text-[43px] leading-[1.35] font-[650] tracking-[-1.8px] [&_span]:text-[#218770] max-[1000px]:text-[37px] max-[760px]:text-[35px]">404</h1>
      <h2>Không tìm thấy trang hoặc bài viết</h2>
      <p>Đường dẫn có thể không tồn tại trong bản demo.</p>
      <Link className="mt-[22px] rounded-[7px] bg-[#177c69] px-[20px] py-[12px] text-white inline-block" to="/">
        Về trang tổng quan
      </Link>
    </section>
  );
}
