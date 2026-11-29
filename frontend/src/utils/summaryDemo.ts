export const demoContent = `Thành phố Hồ Chí Minh đang mở rộng mạng lưới xe buýt điện nhằm thúc đẩy giao thông xanh và giảm ô nhiễm không khí. Các tuyến mới kết nối khu dân cư với nhà ga metro, giúp người dân thuận tiện chuyển đổi phương tiện.

Theo kế hoạch, thành phố sẽ bổ sung 200 xe buýt điện trong năm tới. Phương tiện sử dụng năng lượng sạch, có sàn thấp và được trang bị hệ thống thông tin hành trình tự động.

Người dân có thể tra cứu lịch trình và thanh toán vé qua ứng dụng di động. Giá vé dự kiến được giữ ổn định để khuyến khích sử dụng giao thông công cộng.

Các chuyên gia cho rằng việc kết nối xe buýt điện với metro sẽ giảm nhu cầu sử dụng xe cá nhân. Thành phố cũng cần đầu tư thêm trạm sạc và nâng cao chất lượng dịch vụ để thu hút hành khách.`;

export const demoSummary = "Thành phố Hồ Chí Minh đang mở rộng mạng lưới xe buýt điện nhằm thúc đẩy giao thông xanh và giảm ô nhiễm không khí. Theo kế hoạch, thành phố sẽ bổ sung 200 xe buýt điện trong năm tới. Các chuyên gia cho rằng việc kết nối xe buýt điện với metro sẽ giảm nhu cầu sử dụng xe cá nhân.";

export const demoReference = "Thành phố Hồ Chí Minh dự kiến bổ sung 200 xe buýt điện trong năm tới để phát triển giao thông xanh. Các tuyến xe kết nối với metro, tạo thuận lợi cho người dân và giảm sử dụng xe cá nhân. Thành phố cần bổ sung trạm sạc và cải thiện dịch vụ.";

export function sentenceFeatures(content: string, summary: string) {
  const sentences = Array.from(new Intl.Segmenter("vi", { granularity: "sentence" }).segment(content))
    .map(({ segment }) => segment.trim()).filter(Boolean);
  const words = (value: string) => value.toLocaleLowerCase("vi").match(/[\p{L}\p{N}]+/gu) ?? [];
  const summaryWords = new Set(words(summary));
  return sentences.map((sentence, index) => {
    const tokens = words(sentence);
    const overlap = tokens.filter((token) => summaryWords.has(token)).length;
    return {
      sentence,
      position: (index + 1) / sentences.length,
      length: tokens.length,
      overlap: tokens.length ? overlap / tokens.length : 0,
      selected: summary.toLocaleLowerCase("vi").includes(sentence.toLocaleLowerCase("vi")),
    };
  });
}
