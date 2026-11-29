import { lazy, Suspense, type ReactNode } from "react";
import { createBrowserRouter, Navigate } from "react-router-dom";
import App from "../App";
import RouteError from "../pages/RouteError";
import { ArticleGridSkeleton } from "../components/Skeleton";
const Dashboard = lazy(() => import("../pages/Dashboard"));
const NewsExplorer = lazy(() => import("../pages/NewsExplorer"));
const ArticleDetail = lazy(() => import("../pages/ArticleDetail"));
const SavedArticles = lazy(() => import("../pages/SavedArticles"));
const DailyDigest = lazy(() => import("../pages/DailyDigest"));
const Summarize = lazy(() => import("../pages/Summarize"));
const NotFound = lazy(() => import("../pages/NotFound"));
const page = (children: ReactNode) => (
  <Suspense
    fallback={
      <div className="pt-8"><ArticleGridSkeleton count={4} /></div>
    }
  >
    {children}
  </Suspense>
);
export const router = createBrowserRouter([
  {
    element: <App />,
    errorElement: <RouteError />,
    children: [
      { index: true, element: page(<Dashboard />) },
      { path: "dashboard", element: <Navigate to="/" replace /> },
      { path: "explorer", element: page(<NewsExplorer />) },
      { path: "articles", element: page(<SavedArticles />) },
      { path: "articles/:articleId", element: page(<ArticleDetail />) },
      { path: "digest", element: page(<DailyDigest />) },
      { path: "summarize", element: page(<Summarize />) },
      { path: "*", element: page(<NotFound />) },
    ],
  },
]);
