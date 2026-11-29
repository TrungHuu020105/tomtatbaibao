import { useLayoutEffect } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { NewsProvider, useNews } from "./context/NewsContext";
import Header from "./components/Header";
import Footer from "./components/Footer";
function Layout() {
  const { key } = useLocation();
  const { storageError, error, retry } = useNews();
  useLayoutEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "instant" });
    document.getElementById("main-content")?.focus({ preventScroll: true });
  }, [key]);
  return (
    <>
      <a className="fixed -top-[80px] left-[20px] z-[99] bg-white p-[14px] focus:top-[10px]" href="#main-content">
        Bỏ qua đến nội dung
      </a>
      <Header />
      <main className="mx-auto max-w-[1240px] pb-[24px] focus:outline-none min-[1500px]:max-w-[1320px] max-[1320px]:mx-[40px] max-[760px]:mx-[20px]" id="main-content" tabIndex={-1}>
        {storageError && (
          <p role="status">
            Trình duyệt không cho phép lưu dữ liệu. Các thay đổi chỉ được giữ
            trong phiên này.
          </p>
        )}
        {error && <div role="alert" className="my-6 rounded-lg bg-red-50 p-4 text-red-800">{error} <button className="ml-3 underline" onClick={retry}>Thử lại</button></div>}
        <Outlet />
        <Footer />
      </main>
    </>
  );
}
export default function App() {
  return (
    <NewsProvider>
      <Layout />
    </NewsProvider>
  );
}
