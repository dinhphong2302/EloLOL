import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import {
  formatArchetypeLabel,
  formatRoleLabel,
  formatRoleShort,
  getChampionIconUrl,
} from '../../lib/ddragon';

export function ChampionIcon({
  champion,
  size = 32,
  className = '',
  rounded = 'rounded',
}: {
  champion: string;
  size?: number;
  className?: string;
  rounded?: string;
}) {
  const { ddragonVersion } = useApp();
  const [errored, setErrored] = useState(false);

  if (errored || !champion) {
    return (
      <div
        style={{ width: size, height: size }}
        className={`flex items-center justify-center bg-[#31313C] border border-[#424254] text-[10px] font-bold text-[#9E9EB1] shrink-0 ${rounded} ${className}`}
        title={champion}
      >
        {(champion || '?').slice(0, 3).toUpperCase()}
      </div>
    );
  }

  return (
    <img
      src={getChampionIconUrl(champion, ddragonVersion)}
      alt={champion}
      title={champion}
      width={size}
      height={size}
      loading="lazy"
      onError={() => setErrored(true)}
      style={{ width: size, height: size }}
      className={`object-cover border border-[#3C3C4A] bg-[#1C1C1F] shrink-0 ${rounded} ${className}`}
    />
  );
}

const ROLE_STYLES: Record<string, string> = {
  TOP: 'bg-[#352C26] text-[#E8A63C] border-[#524334]',
  JUNGLE: 'bg-[#1F3431] text-[#00BBA3] border-[#2C524C]',
  MIDDLE: 'bg-[#253149] text-[#6B9BFF] border-[#394D73]',
  BOTTOM: 'bg-[#3B262C] text-[#E8667A] border-[#5C3841]',
  UTILITY: 'bg-[#312840] text-[#B894FF] border-[#4B3D66]',
};

export function RoleBadge({ role, className = '' }: { role: string; className?: string }) {
  const key = (role || '').toUpperCase();
  const style = ROLE_STYLES[key] ?? 'bg-[#31313C] text-[#9E9EB1] border-[#424254]';
  return (
    <span
      title={`Vị trí: ${formatRoleLabel(key)}`}
      className={`inline-flex items-center px-1.5 py-0.5 text-[10px] font-bold tracking-wide uppercase rounded-[3px] border font-mono-num whitespace-nowrap ${style} ${className}`}
    >
      {formatRoleShort(key)}
    </span>
  );
}

export function ArchetypeBadge({
  archetype,
  className = '',
}: {
  archetype: string | null | undefined;
  className?: string;
}) {
  if (!archetype) return null;
  return (
    <span
      className={`inline-flex items-center px-1.5 py-0.5 text-[11px] font-medium rounded-[3px] bg-[#1C1C1F] text-[#C8C8D4] border border-[#31313C] whitespace-nowrap ${className}`}
    >
      {formatArchetypeLabel(archetype)}
    </span>
  );
}

export function RoleStatusBadge({
  status,
  className = '',
}: {
  status: string | null | undefined;
  className?: string;
}) {
  const up = (status || '').toUpperCase();
  if (!up) {
    return (
      <span
        title="Chưa đủ dữ liệu lịch sử để xác định vị trí sở trường"
        className={`inline-flex items-center px-1.5 py-0.5 text-[10px] font-semibold rounded-[3px] border bg-[#31313C] text-[#9E9EB1] border-[#424254] whitespace-nowrap ${className}`}
      >
        Mới
      </span>
    );
  }
  const map: Record<string, { style: string; label: string; tip: string }> = {
    PRIMARY: {
      style: 'bg-[#1F3431] text-[#00BBA3] border-[#2C524C]',
      label: 'Sở trường',
      tip: 'Đang đánh đúng vị trí chính (sở trường)',
    },
    SECONDARY: {
      style: 'bg-[#3A3222] text-[#E8A63C] border-[#5C4E32]',
      label: 'Vị trí phụ',
      tip: 'Đang đánh vị trí phụ',
    },
    AUTOFILL: {
      style: 'bg-[#59343B] text-[#FF7B8C] border-[#824551]',
      label: 'Trái vị trí',
      tip: 'Autofill — Bị hệ thống ép đánh vị trí không phải sở trường',
    },
  };
  const info = map[up] ?? {
    style: 'bg-[#31313C] text-[#9E9EB1] border-[#424254]',
    label: up,
    tip: up,
  };
  return (
    <span
      title={info.tip}
      className={`inline-flex items-center px-1.5 py-0.5 text-[10px] font-bold rounded-[3px] border whitespace-nowrap ${info.style} ${className}`}
    >
      {info.label}
    </span>
  );
}

export function SidoGradeBadge({
  grade,
  score,
  showScore = true,
}: {
  grade: string;
  score?: number;
  showScore?: boolean;
}) {
  const map: Record<string, string> = {
    'S+': 'bg-[#3D3321] text-[#F4C874] border-[#735D33]',
    S: 'bg-[#28344E] text-[#6B9BFF] border-[#3F598C]',
    A: 'bg-[#1F3431] text-[#00BBA3] border-[#2C524C]',
    B: 'bg-[#31313C] text-[#C8C8D4] border-[#454554]',
    C: 'bg-[#59343B] text-[#FF7B8C] border-[#7D444F]',
  };
  const cls = map[grade] ?? map.B;
  return (
    <span
      title="Điểm đóng góp chiến thuật SIDO (hạng S+ cao nhất, C thấp nhất)"
      className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-[3px] border text-[11px] font-bold font-mono-num whitespace-nowrap ${cls}`}
    >
      <span>{grade}</span>
      {showScore && score !== undefined && (
        <span className="opacity-85 font-medium">
          {score > 0 ? `+${score.toFixed(2)}` : score.toFixed(2)}
        </span>
      )}
    </span>
  );
}

export function TierBadge({ tier }: { tier: string }) {
  const map: Record<string, string> = {
    'S+': 'bg-[#E8A63C] text-[#1C1C1F] border-[#E8A63C]',
    S: 'bg-[#5383E8] text-white border-[#5383E8]',
    A: 'bg-[#00BBA3] text-[#1C1C1F] border-[#00BBA3]',
    B: 'bg-[#31313C] text-[#E4E4EB] border-[#424254]',
    C: 'bg-[#59343B] text-[#FF8C9B] border-[#7A444F]',
  };
  return (
    <span
      className={`inline-flex items-center justify-center w-7 h-5 rounded-[3px] text-[11px] font-extrabold border font-mono-num ${
        map[tier] ?? map.B
      }`}
    >
      {tier}
    </span>
  );
}

export function MvpAceBadge({ badge }: { badge: string | null | undefined }) {
  if (!badge) return null;
  if (badge === 'MVP') {
    return (
      <span className="inline-flex items-center px-1.5 py-0.5 rounded-[3px] text-[10px] font-extrabold tracking-wide bg-[#E8A63C] text-[#1C1C1F]">
        MVP
      </span>
    );
  }
  return (
    <span className="inline-flex items-center px-1.5 py-0.5 rounded-[3px] text-[10px] font-extrabold tracking-wide bg-[#7D59D9] text-white">
      ACE
    </span>
  );
}

export function RegionPill({ region }: { region: string }) {
  const up = (region || '').toUpperCase();
  const isVn = up === 'VN2';
  return (
    <span
      className={`inline-flex items-center px-1.5 py-0.5 rounded-[3px] text-[10px] font-bold uppercase font-mono-num border ${
        isVn
          ? 'bg-[#3B262C] text-[#FF8C9B] border-[#5E3A43]'
          : 'bg-[#253149] text-[#7BA4FF] border-[#394D73]'
      }`}
    >
      {up}
    </span>
  );
}

const PLAYSTYLE_TAG_VI: Record<string, string> = {
  'Autofill Survivor': 'Sống sót trái vị trí',
  'Consistent Macro': 'Macro ổn định',
  'Tempo Catalyst': 'Tạo nhịp trận đấu',
  'Lane Bully': 'Áp đảo đi đường',
  'Vision Maestro': 'Bậc thầy tầm nhìn',
  'Teamfight Anchor': 'Trụ cột giao tranh',
  'Clutch Comeback': 'Bản lĩnh lật kèo',
  'Solo Carry': 'Gánh đội đơn',
  'Engage Specialist': 'Mở giao tranh',
};

export function PlaystyleTag({ tag }: { tag: string }) {
  const label = PLAYSTYLE_TAG_VI[tag] ?? tag;
  return (
    <span className="inline-flex items-center px-1.5 py-0.5 rounded-[3px] text-[10px] font-medium bg-[#31313C] text-[#C8C8D4] border border-[#424254] whitespace-nowrap">
      {label}
    </span>
  );
}

export function LoadingSpinner({ label = 'Đang tải dữ liệu...' }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-12 gap-2.5 text-[#9E9EB1]">
      <div className="w-6 h-6 rounded-full border-2 border-[#31313C] border-t-[#5383E8] animate-spin" />
      <span className="text-xs font-medium">{label}</span>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="bg-[#59343B] border border-[#E84057] rounded px-4 py-3 text-xs text-[#FFD6DC]">
      <div className="font-bold text-white mb-0.5">Không thể kết nối máy chủ dữ liệu</div>
      <div className="font-mono-num opacity-90">{message}</div>
    </div>
  );
}
