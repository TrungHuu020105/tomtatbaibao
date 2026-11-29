import { isRouteErrorResponse, useRouteError } from "react-router-dom";
export default function RouteError() {
  const error = useRouteError();
  return (
    <section className="rounded-[12px] border border-dashed border-[#cbd9d0] px-[25px] py-[70px] text-center text-[#749083] [&_h3]:m-[15px] [&_p]:text-[12px] [&_p]:leading-[1.8]" role="alert">
      <h1 className="mt-[15px] mb-[13px] text-[43px] leading-[1.35] font-[650] tracking-[-1.8px] [&_span]:text-[#218770] max-[1000px]:text-[37px] max-[760px]:text-[35px]">Không thể tải trang</h1>
      <p>
        {isRouteErrorResponse(error)
          ? `Lỗi ${error.status}`
          : "Vui lòng tải lại để thử kết nối lại."}
      </p>
      <a className="mt-[22px] rounded-[7px] bg-[#177c69] px-[20px] py-[12px] text-white inline-block" href="/">
        Tải lại trang tổng quan
      </a>
    </section>
  );
}
