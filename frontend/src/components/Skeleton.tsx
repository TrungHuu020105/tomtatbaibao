export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`skeleton rounded-md ${className}`} />;
}

export function ArticleGridSkeleton({ count = 6, featured = false }: { count?: number; featured?: boolean }) {
  return (
    <div role="status" aria-label="Đang tải bài viết" className="grid grid-cols-2 gap-[22px] max-[1000px]:gap-[16px]">
      <span className="sr-only">Đang tải bài viết…</span>
      {Array.from({ length: count }, (_, i) => (
        <div key={i} aria-hidden="true" className={`overflow-hidden rounded-[12px] border border-[#e4eae6] bg-white max-[760px]:col-span-full ${featured && i === 0 ? "col-span-full grid grid-cols-[46%_54%] max-[1000px]:block" : ""}`}>
          <Skeleton className={`rounded-none ${featured && i === 0 ? "h-full min-h-[330px] max-[1000px]:min-h-0 max-[1000px]:h-[230px] max-[760px]:h-[260px]" : "h-[180px] max-[1000px]:h-[150px] max-[760px]:h-[190px]"}`} />
          <div className="space-y-5 p-[22px] max-[1000px]:p-[17px] max-[760px]:p-[20px]">
            <div className="flex justify-between"><Skeleton className="h-3 w-20" /><Skeleton className="h-3 w-24" /></div>
            <div className="space-y-3"><Skeleton className="h-5 w-full" /><Skeleton className="h-5 w-4/5" /></div>
            <div className="space-y-2"><Skeleton className="h-3 w-full" /><Skeleton className="h-3 w-full" /><Skeleton className="h-3 w-2/3" /></div>
            <Skeleton className="h-[78px] w-full" />
            <Skeleton className="h-3 w-24" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function TopicSkeleton() {
  return <div role="status" aria-label="Đang tải chủ đề" className="flex gap-3 overflow-hidden"><span className="sr-only">Đang tải chủ đề…</span>{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-10 w-28 shrink-0" />)}</div>;
}

export function DigestSkeleton() {
  return <div role="status" aria-label="Đang tải bản tin" className="space-y-[18px]"><span className="sr-only">Đang tải bản tin…</span>{Array.from({ length: 3 }, (_, i) => <div key={i} aria-hidden="true" className="space-y-4 rounded-[12px] border border-[#e1e9e3] bg-white p-[25px]"><Skeleton className="h-3 w-28" /><Skeleton className="h-6 w-4/5" /><Skeleton className="h-4 w-full" /><Skeleton className="h-3 w-24" /></div>)}</div>;
}

export function ArticleDetailSkeleton() {
  return <div role="status" aria-label="Đang tải nội dung bài viết" className="space-y-6 pt-8"><span className="sr-only">Đang tải nội dung bài viết…</span><Skeleton className="h-4 w-40" /><Skeleton className="h-3 w-60" /><Skeleton className="h-10 w-full max-w-[900px]" /><Skeleton className="h-10 w-2/3" /><Skeleton className="h-[360px] w-full rounded-[14px] max-[760px]:h-[230px]" /><Skeleton className="h-5 w-full" /><Skeleton className="h-5 w-4/5" /></div>;
}
