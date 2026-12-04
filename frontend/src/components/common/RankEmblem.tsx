import React, { useState } from 'react';
import type { RankInfo } from '../../types/api';

export type RankTierKey =
  | 'CHALLENGER'
  | 'GRANDMASTER'
  | 'MASTER'
  | 'DIAMOND'
  | 'EMERALD'
  | 'PLATINUM'
  | 'GOLD'
  | 'SILVER'
  | 'BRONZE'
  | 'IRON';

export interface RankTierInfo {
  tierKey: RankTierKey;
  division?: string | null;
  label: string;
  shortLabel: string;
  lp: number;
  color: string;
  bg: string;
  border: string;
  emblemUrl: string;
  miniEmblemUrl: string;
  source?: string;
}

const RANK_STYLE_MAP: Record<
  RankTierKey,
  { label: string; shortLabel: string; color: string; bg: string; border: string }
> = {
  CHALLENGER: {
    label: 'Thách Đấu',
    shortLabel: 'TĐ',
    color: '#F4C874',
    bg: '#3B3426',
    border: '#7A6338',
  },
  GRANDMASTER: {
    label: 'Đại Cao Thủ',
    shortLabel: 'ĐCT',
    color: '#E84057',
    bg: '#3D262B',
    border: '#7A3542',
  },
  MASTER: {
    label: 'Cao Thủ',
    shortLabel: 'CT',
    color: '#B87BFF',
    bg: '#332840',
    border: '#674A8A',
  },
  DIAMOND: {
    label: 'Kim Cương',
    shortLabel: 'KC',
    color: '#576BCE',
    bg: '#252B42',
    border: '#425299',
  },
  EMERALD: {
    label: 'Lục Bảo',
    shortLabel: 'LB',
    color: '#00BBA3',
    bg: '#1D3532',
    border: '#2C665E',
  },
  PLATINUM: {
    label: 'Bạch Kim',
    shortLabel: 'BK',
    color: '#3AA6B9',
    bg: '#1E3238',
    border: '#2F5E6B',
  },
  GOLD: {
    label: 'Vàng',
    shortLabel: 'V',
    color: '#CD8837',
    bg: '#362B1F',
    border: '#6E5230',
  },
  SILVER: {
    label: 'Bạc',
    shortLabel: 'B',
    color: '#80989D',
    bg: '#283033',
    border: '#4F5E63',
  },
  BRONZE: {
    label: 'Đồng',
    shortLabel: 'Đ',
    color: '#8C513A',
    bg: '#32241E',
    border: '#633D2E',
  },
  IRON: {
    label: 'Sắt',
    shortLabel: 'S',
    color: '#6E6A68',
    bg: '#2A2828',
    border: '#4F4C4A',
  },
};

function normalizeTierKey(raw?: string | null): RankTierKey {
  const up = (raw || 'MASTER').toUpperCase() as RankTierKey;
  return up in RANK_STYLE_MAP ? up : 'MASTER';
}

export function deriveRankTier(mmrSigma: number, leaderboardRank?: number): RankTierInfo {
  const estLp = Math.max(0, Math.round(120 + mmrSigma * 220));
  let tierKey: RankTierKey = 'MASTER';
  let lp = estLp;

  if ((leaderboardRank !== undefined && leaderboardRank > 0 && leaderboardRank <= 50) || mmrSigma >= 2.8) {
    tierKey = 'CHALLENGER';
    lp = Math.max(650, estLp);
  } else if (
    (leaderboardRank !== undefined && leaderboardRank > 0 && leaderboardRank <= 250) ||
    mmrSigma >= 1.6
  ) {
    tierKey = 'GRANDMASTER';
    lp = Math.max(320, estLp);
  }

  const meta = RANK_STYLE_MAP[tierKey];
  const lower = tierKey.toLowerCase();
  return {
    tierKey,
    label: meta.label,
    shortLabel: meta.shortLabel,
    lp,
    color: meta.color,
    bg: meta.bg,
    border: meta.border,
    emblemUrl: `/api/v1/assets/ranks/${lower}`,
    miniEmblemUrl: `/api/v1/assets/ranks/mini/${lower}`,
    source: 'estimated',
  };
}

export function resolveRankTier(
  rankInfo: RankInfo | null | undefined,
  mmrSigma: number,
  leaderboardRank?: number
): RankTierInfo {
  if (!rankInfo) {
    return deriveRankTier(mmrSigma, leaderboardRank);
  }
  const tierKey = normalizeTierKey(rankInfo.tier);
  const meta = RANK_STYLE_MAP[tierKey];
  const lower = tierKey.toLowerCase();
  return {
    tierKey,
    division: rankInfo.division,
    label: rankInfo.label || meta.label,
    shortLabel: rankInfo.short_label || meta.shortLabel,
    lp: rankInfo.lp,
    color: rankInfo.color || meta.color,
    bg: rankInfo.bg || meta.bg,
    border: rankInfo.border || meta.border,
    emblemUrl: rankInfo.emblem_url || `/api/v1/assets/ranks/${lower}`,
    miniEmblemUrl: rankInfo.mini_emblem_url || `/api/v1/assets/ranks/mini/${lower}`,
    source: rankInfo.source,
  };
}

export function RankEmblem({
  tierKey,
  size = 56,
  variant,
  emblemUrl,
  className = '',
}: {
  tierKey: RankTierKey;
  size?: number;
  variant?: 'full' | 'mini';
  emblemUrl?: string;
  className?: string;
}) {
  const [failed, setFailed] = useState(false);
  const meta = RANK_STYLE_MAP[tierKey] ?? RANK_STYLE_MAP.MASTER;
  const resolvedVariant = variant ?? (size < 36 ? 'mini' : 'full');
  const lower = tierKey.toLowerCase();
  const src =
    emblemUrl ||
    (resolvedVariant === 'mini'
      ? `/api/v1/assets/ranks/mini/${lower}`
      : `/api/v1/assets/ranks/${lower}`);

  if (failed) {
    return (
      <span
        style={{
          width: size,
          height: size,
          backgroundColor: meta.bg,
          borderColor: meta.border,
          color: meta.color,
        }}
        title={`Biểu tượng ${meta.label}`}
        className={`inline-flex items-center justify-center rounded-full border text-[10px] font-extrabold font-mono-num shrink-0 ${className}`}
      >
        {meta.shortLabel}
      </span>
    );
  }

  return (
    <img
      src={src}
      alt={`Biểu tượng ${meta.label}`}
      title={meta.label}
      width={size}
      height={size}
      loading="lazy"
      onError={() => setFailed(true)}
      style={{
        width: size,
        height: size,
        filter:
          resolvedVariant === 'full'
            ? `drop-shadow(0 2px 6px rgba(0, 0, 0, 0.65))`
            : `drop-shadow(0 1px 2px rgba(0, 0, 0, 0.5))`,
      }}
      className={`object-contain select-none shrink-0 ${
        resolvedVariant === 'full' ? 'scale-115' : ''
      } ${className}`}
    />
  );
}
