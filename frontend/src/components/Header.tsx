import { Link, NavLink } from "react-router-dom";
export default function Header() {
  const links = [
    ["/", "Tổng quan"],
    ["/explorer", "Khám phá"],
    ["/articles", "Bài viết đã lưu"],
    ["/digest", "Bản tin ngày"],
    ["/summarize", "Tóm tắt"],
  ];
  return (
    <header className="border-b border-[#e7ecea] bg-white">
      <div className="mx-auto flex h-[86px] max-w-[1320px] items-center gap-[50px] px-[40px] min-[1500px]:max-w-[1400px] max-[1000px]:gap-[25px] max-[760px]:block max-[760px]:h-auto max-[760px]:px-[20px] max-[760px]:pt-[18px]">
        <Link
          className="flex items-center text-[23px] font-[750] tracking-[-1px] max-[760px]:text-[20px]"
          to="/"
        >
          <span className="mr-[10px] inline-flex h-[37px] w-[35px] items-center justify-center rounded-[9px] bg-[#187c69] pr-[5px] text-[25px] tracking-[-5px] text-white [&_span]:text-[#a9dac8] max-[760px]:h-[32px] max-[760px]:w-[29px] max-[760px]:text-[22px]">
            h<span>n</span>
          </span>
          Hybri<span className="text-[#20826f]">News</span>
        </Link>
        <nav
          className="flex h-full gap-[25px] max-[1000px]:gap-[18px] max-[760px]:mt-[15px] max-[760px]:h-[48px] max-[760px]:gap-[23px] max-[760px]:overflow-x-auto"
          aria-label="Điều hướng chính"
        >
          {links.map(([to, label]) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `relative flex items-center whitespace-nowrap text-[14px] max-[760px]:pb-[12px] max-[760px]:text-[11px] ${isActive ? "font-semibold text-[#187c69] after:absolute after:inset-x-0 after:bottom-0 after:h-[3px] after:bg-[#187c69] after:content-['']" : "text-[#7a8581]"}`
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </div>
    </header>
  );
}
