export type GlossaryCategory = 'basic' | 'metrics';

export interface GlossaryEntry {
  id: string;
  term: string;
  shortLabel: string;
  category: GlossaryCategory;
  summary: string;
  details: string;
  howToRead: string;
  example?: string;
}

export const GLOSSARY_CATEGORIES: { id: 'all' | GlossaryCategory; label: string }[] = [
  { id: 'all', label: 'Tất cả' },
  { id: 'basic', label: 'Cơ bản cho người chơi' },
  { id: 'metrics', label: 'Chỉ số phong độ' },
];

export const GLOSSARY: Record<string, GlossaryEntry> = {
  sido: {
    id: 'sido',
    term: 'Hạng Đóng Góp Chiến Thuật',
    shortLabel: 'Đóng góp',
    category: 'metrics',
    summary:
      'Đánh giá mức độ "chơi thông minh và đóng góp cho đội" của một người chơi, thay vì chỉ nhìn vào số mạng hạ gục (KDA).',
    details:
      'Tổng hợp 4 yếu tố chiến thuật quan trọng theo từng vị trí: (1) Cắm/phá mắt trước khi Rồng & Baron xuất hiện, (2) Đảo đường hỗ trợ đồng đội, (3) Mở giao tranh hiệu quả, và (4) Giữ phong độ khi đội đang bị dẫn tiền.',
    howToRead:
      'Xếp hạng từ S+ (xuất sắc nhất) → S → A → B → C. Hạng càng cao nghĩa là tạo ảnh hưởng chiến thuật càng tốt.',
    example: 'Hạng S nghĩa là người chơi tạo ảnh hưởng bản đồ tốt hơn đa số tuyển thủ cùng vị trí.',
  },
  autofill: {
    id: 'autofill',
    term: 'Trái vị trí (Autofill)',
    shortLabel: 'Trái vị trí',
    category: 'basic',
    summary:
      'Tình trạng hệ thống ghép trận buộc người chơi phải đánh một vị trí không phải sở trường chính để tìm trận nhanh hơn.',
    details:
      'Mỗi trận của người chơi được chia thành 3 trạng thái: Sở trường (đánh đúng vị trí tủ), Vị trí phụ (vị trí thứ 2 hay đánh), và Trái vị trí (vị trí rất ít chơi, dưới 15% số trận).',
    howToRead:
      'Càng nhiều người bị Trái vị trí trong đội thì rủi ro thua càng cao — đặc biệt khi bị ép đi Rừng hoặc Hỗ trợ.',
    example: 'Người chuyên đánh Đường giữa bị ép đi Rừng sẽ có nhãn "Trái vị trí" màu đỏ.',
  },
  vip_score: {
    id: 'vip_score',
    term: 'Điểm Phong Độ (VIP 0–100)',
    shortLabel: 'Điểm VIP',
    category: 'metrics',
    summary:
      'Điểm tổng kết phong độ tổng thể của người chơi trên thang điểm 100 quen thuộc, dễ so sánh nhanh.',
    details:
      'Kết hợp hài hòa giữa chỉ số chiến đấu (hạ gục, hỗ trợ, sát thương mỗi phút), khả năng kiểm soát tầm nhìn, đóng góp mục tiêu lớn và độ ổn định xuyên suốt trận đấu.',
    howToRead:
      'Từ 75 trở lên là phong độ rất tốt; 55–74 là ổn định; dưới 50 là đang thi đấu dưới sức.',
  },
  archetype: {
    id: 'archetype',
    term: 'Lối chơi (8 Phong cách)',
    shortLabel: 'Lối chơi',
    category: 'basic',
    summary:
      'Phân loại chi tiết 8 phong cách chơi thay vì chỉ gom chung thành 5 vị trí cơ bản.',
    details:
      'Cùng đi Đường trên nhưng người chuyên Đấu sĩ đánh rất khác người chuyên Chống chịu. Hệ thống chia thành 8 nhóm: Đấu sĩ Đường trên, Chống chịu Đường trên, Rừng Gánh đội, Rừng Hỗ trợ, Giữa Gánh đội, Giữa Đảo đường, Xạ thủ, và Hỗ trợ.',
    howToRead:
      'Giúp biết rõ thế mạnh của từng người và dự đoán chính xác hơn khi họ phải đổi sang vị trí khác.',
  },
  skill_5axis: {
    id: 'skill_5axis',
    term: 'Bản đồ 5 Kỹ Năng (Thang 0–100)',
    shortLabel: '5 Kỹ Năng',
    category: 'metrics',
    summary:
      '5 chỉ số vẽ nên "bản đồ điểm mạnh – điểm yếu" của người chơi trong suốt trận đấu.',
    details:
      'Gồm 5 mặt: Đi đường, Mục tiêu (Rồng/Baron/Trụ), Đảo đường, Tầm nhìn & Mở giao tranh, và Sinh tồn giao tranh tổng.',
    howToRead:
      'Mức 50 là trung bình cùng nhóm lối chơi; điểm càng cao (65–100) nghĩa là kỹ năng đó càng nổi trội.',
  },
  upset: {
    id: 'upset',
    term: 'Lật kèo bất ngờ',
    shortLabel: 'Lật kèo',
    category: 'basic',
    summary:
      'Trận đấu mà đội bị đánh giá có tỷ lệ thắng thấp hơn trước trận nhưng cuối cùng lại giành chiến thắng.',
    details:
      'Hệ thống tính tỷ lệ thắng trước trận dựa trên thực lực và tình trạng trái vị trí của hai đội. Khi đội "cửa dưới" thắng ngược, trận đấu được gắn nhãn Lật kèo.',
    howToRead:
      'Xem các trận Lật kèo giúp hiểu cách những tuyển thủ xuất sắc vượt qua bất lợi đội hình.',
  },
  role_swap: {
    id: 'role_swap',
    term: 'Gợi ý Đổi vị trí (AI)',
    shortLabel: 'Đổi vị trí AI',
    category: 'basic',
    summary:
      'Công cụ tự động thử mọi cách hoán đổi vị trí giữa 5 thành viên trong đội để tìm phương án tăng tỷ lệ thắng cao nhất.',
    details:
      'Khi trong phòng chọn tướng có 1–2 người bị ép trái sở trường, đổi chỗ giữa các đồng đội thường giúp cả đội dễ đánh hơn rất nhiều. AI đề xuất ngay top 3 phương án đổi chỗ tốt nhất.',
    howToRead:
      'Bấm "Tối ưu đổi vị trí (AI)" rồi bấm "Áp dụng" để xem tỷ lệ thắng dự kiến của đội tăng lên bao nhiêu %.',
  },
  region: {
    id: 'region',
    term: 'Máy chủ (Tất cả / VN2 / NA1)',
    shortLabel: 'Khu vực',
    category: 'basic',
    summary:
      'Chọn bộ dữ liệu theo máy chủ bạn muốn xem: Việt Nam (VN2), Bắc Mỹ (NA1), hoặc gộp cả hai (Tất cả).',
    details:
      'VN2 là máy chủ Việt Nam, NA1 là máy chủ Bắc Mỹ. Chế độ "Tất cả" tổng hợp dữ liệu của cả hai khu vực.',
    howToRead:
      'Bạn có thể chuyển đổi khu vực bất cứ lúc nào ở góc trên bên phải thanh điều hướng.',
  },
};

export const GLOSSARY_LIST: GlossaryEntry[] = Object.values(GLOSSARY);
