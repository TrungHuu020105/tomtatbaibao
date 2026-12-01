export type Article = {
  id: string;
  category: string;
  title: string;
  description?: string;
  short: string;
  summary: string;
  image: string;
  time: string;
  date: string;
  publishedAt?: string;
  source: string;
  sourceUrl?: string;
  permittedContent?: string;
};

export type SummaryMode = "short" | "summary";
