export default function PageHeading({
  title,
  description,
  label,
}: {
  title: string;
  description?: string;
  label: string;
}) {
  return (
    <section className="pt-[42px] pb-[28px] [&_h1]:my-[15px] [&_h1]:text-[34px] [&_p]:leading-[1.8] [&_p]:text-[#7a8b80] max-[1000px]:[&_h1]:text-[30px] max-[760px]:pt-[30px] max-[760px]:[&_h1]:text-[27px] max-[760px]:[&_p]:text-[12px]">
      <div className="flex items-center gap-[9px] text-[10px] font-semibold tracking-[1.8px] text-[#668179] max-[760px]:text-[8px]">HYBRINEWS / {label}</div>
      <h1 className="mt-[15px] mb-[13px] text-[43px] leading-[1.35] font-[650] tracking-[-1.8px] [&_span]:text-[#218770] max-[1000px]:text-[37px] max-[760px]:text-[35px]">{title}</h1>
      {description && <p>{description}</p>}
    </section>
  );
}
