import { Link } from "react-router-dom";
export default function Footer() {
  return (
    <footer className="mt-[50px] flex items-center gap-[25px] border-t border-[#e1e8e2] pt-[25px] [&_p]:text-[10px] [&_p]:text-[#8c9a90] [&_small]:ml-auto [&_small]:text-[9px] [&_small]:text-[#8c9a90] max-[1000px]:flex-wrap max-[1000px]:[&_small]:ml-0 max-[1000px]:[&_small]:w-full max-[760px]:mt-[30px] max-[760px]:gap-[15px]">
      <Link className="flex items-center text-[17px] font-[750] tracking-[-1px]" to="/">
        Hybri<span className="text-[#20826f]">News</span>
      </Link>
      <p>Đọc ít hơn. Hiểu nhiều hơn.</p>
      <small>Tin tức tổng hợp · Tóm tắt bằng AI</small>
    </footer>
  );
}
