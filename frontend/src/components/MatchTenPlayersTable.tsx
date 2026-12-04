import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowRight, ShieldAlert } from 'lucide-react';
import { api } from '../lib/api';
import type { MatchDetailResponse, MatchParticipantDetail } from '../types/api';
import {
  ChampionIcon,
  MvpAceBadge,
  RoleBadge,
  RoleStatusBadge,
  SidoGradeBadge,
} from './common/Badges';
import { formatPct, formatRoleLabel } from '../lib/ddragon';

const ROLE_ORDER: Record<string, number> = {
  TOP: 0,
  JUNGLE: 1,
  MIDDLE: 2,
  BOTTOM: 3,
  UTILITY: 4,
};

// In-memory cache so collapsing and re-expanding a match row does not refetch
const matchDetailCache = new Map<string, MatchDetailResponse>();

export interface MatchTenPlayersTableProps {
  matchId: string;
  highlightPuuid?: string;
  isOpen: boolean;
}

export function MatchTenPlayersTable({
  matchId,
  highlightPuuid,
  isOpen,
}: MatchTenPlayersTableProps) {
  const [detail, setDetail] = useState<MatchDetailResponse | null>(
    () => matchDetailCache.get(matchId) ?? null
  );
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const cached = matchDetailCache.get(matchId);
    if (cached) {
      setDetail(cached);
      setError(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    api
      .getMatchDetail(matchId)
      .then((res) => {
        matchDetailCache.set(matchId, res);
        if (!cancelled) setDetail(res);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Không tải được dữ liệu 10 người chơi');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [matchId, isOpen]);

  if (!isOpen) return null;

  if (loading) {
    return (
      <div className="bg-[#1C1C1F]/95 border-t border-[#31313C] px-5 py-6 flex items-center justify-center gap-3 text-xs text-slate-400 font-mono-num">
        <div className="w-4 h-4 rounded-full border-2 border-[#5383E8]/25 border-t-[#5383E8] animate-spin" />
        <span>Đang tải bảng chi tiết 10 người chơi ({matchId})...</span>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="bg-[#1C1C1F]/95 border-t border-[#31313C] px-5 py-4 text-xs text-rose-300 flex items-center justify-between gap-3">
        <span>{error || 'Không tìm thấy chi tiết trận đấu.'}</span>
        <Link
          to={`/matches/${encodeURIComponent(matchId)}`}
          className="inline-flex items-center gap-1 text-[#5383E8] hover:underline font-semibold shrink-0"
        >
          Mở trang chi tiết <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>
    );
  }

  const sortTeam = (players: MatchParticipantDetail[]) =>
    [...players].sort(
      (a, b) => (ROLE_ORDER[a.team_position] ?? 9) - (ROLE_ORDER[b.team_position] ?? 9)
    );

  const blueTeam = sortTeam(detail.blue_team);
  const redTeam = sortTeam(detail.red_team);

  return (
    <div className="bg-[#1C1C1F]/95 border-t border-[#31313C] px-4 sm:px-5 py-4 space-y-4">
      {/* Drawer Summary Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#31313C]">
        <div className="flex flex-wrap items-center gap-3 text-xs font-mono-num">
          <span className="font-bold text-slate-200">
            Đội hình 10 Người chơi (5 Xanh – 5 Đỏ)
          </span>
          <span className="text-slate-500">•</span>
          <span className="text-slate-300">
            Dự đoán trước trận:{' '}
            <strong className="text-[#5383E8]">
              Đội Xanh {formatPct(detail.attribution.blue_win_prob_cosine)}
            </strong>{' '}
            /{' '}
            <strong className="text-[#E84057]">
              Đội Đỏ {formatPct(detail.attribution.red_win_prob_cosine)}
            </strong>
          </span>
          {(detail.blue_autofill_count > 0 || detail.red_autofill_count > 0) && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#E84057]/15 text-[#E84057] border border-[#E84057]/35 font-bold text-[11px]">
              <ShieldAlert className="w-3 h-3" />
              Trái vị trí: {detail.blue_autofill_count} Xanh / {detail.red_autofill_count} Đỏ
            </span>
          )}
        </div>

        <Link
          to={`/matches/${encodeURIComponent(matchId)}`}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#5383E8]/10 hover:bg-[#5383E8]/20 text-[#5383E8] border border-[#5383E8]/35 text-xs font-bold transition"
        >
          Xem chi tiết đầy đủ
          <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>

      {/* Blue Team Table */}
      <TeamCompactTable
        side="blue"
        won={detail.blue_win === 1}
        players={blueTeam}
        highlightPuuid={highlightPuuid}
      />

      {/* Red Team Table */}
      <TeamCompactTable
        side="red"
        won={detail.blue_win === 0}
        players={redTeam}
        highlightPuuid={highlightPuuid}
      />
    </div>
  );
}

function TeamCompactTable({
  side,
  won,
  players,
  highlightPuuid,
}: {
  side: 'blue' | 'red';
  won: boolean;
  players: MatchParticipantDetail[];
  highlightPuuid?: string;
}) {
  const isBlue = side === 'blue';
  const accentText = isBlue ? 'text-[#5383E8]' : 'text-[#E84057]';
  const headerBg = isBlue
    ? 'bg-[#5383E8]/[0.07] border-[#5383E8]/25'
    : 'bg-[#E84057]/[0.07] border-[#E84057]/25';

  return (
    <div className="rounded border border-[#31313C] overflow-hidden bg-[#0B111E]/80">
      <div className={`px-3.5 py-2 border-b flex items-center justify-between text-xs ${headerBg}`}>
        <div className="flex items-center gap-2 font-bold">
          <span className={accentText}>{isBlue ? 'ĐỘI XANH' : 'ĐỘI ĐỎ'}</span>
          <span
            className={`px-1.5 py-0.5 rounded text-[10px] font-mono-num font-extrabold ${
              won
                ? 'bg-[#00BBA3]/20 text-[#00BBA3] border border-[#00BBA3]/40'
                : 'bg-slate-800 text-slate-400 border border-[#31313C]'
            }`}
          >
            {won ? 'THẮNG' : 'THUA'}
          </span>
        </div>
        <span className="text-[11px] font-mono-num text-slate-400">
          5 người chơi
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-[#31313C] text-[10px] font-bold uppercase tracking-wider text-slate-400 bg-[#1C1C1F]/70">
              <th className="py-2 px-3">Tướng &amp; Người chơi</th>
              <th className="py-2 px-3">Vị trí / Trạng thái</th>
              <th className="py-2 px-3 text-right">KDA</th>
              <th className="py-2 px-3 text-right">Sát thương / Tầm nhìn</th>
              <th className="py-2 px-3 text-right">Đóng góp / VIP</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#31313C] text-xs">
            {players.map((p) => {
              const isHighlighted = Boolean(highlightPuuid && p.puuid === highlightPuuid);
              const isAutofill =
                p.is_autofill === 1 || (p.role_status || '').toUpperCase() === 'AUTOFILL';

              return (
                <tr
                  key={p.puuid}
                  className={`transition-colors ${
                    isHighlighted
                      ? 'bg-[#5383E8]/[0.11] ring-1 ring-inset ring-[#5383E8]/40'
                      : isAutofill
                      ? 'bg-[#E84057]/[0.04] hover:bg-[#E84057]/[0.08]'
                      : 'hover:bg-white/[0.03]'
                  }`}
                >
                  {/* Champion & Summoner */}
                  <td className="py-2 px-3">
                    <div className="flex items-center gap-2.5 min-w-[180px]">
                      <ChampionIcon
                        champion={p.ddragon_key || p.champion_name}
                        size={30}
                        rounded="rounded-md"
                      />
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <Link
                            to={`/players/${encodeURIComponent(p.puuid)}`}
                            className={`font-semibold truncate max-w-[155px] hover:text-[#5383E8] transition ${
                              isHighlighted ? 'text-[#5383E8]' : 'text-slate-100'
                            }`}
                            title={p.display_name}
                          >
                            {p.display_name}
                          </Link>
                          <MvpAceBadge badge={p.badge} />
                        </div>
                        <div className="text-[10px] text-slate-400 font-mono-num">
                          {p.champion_name}
                          {isHighlighted && (
                            <span className="ml-1.5 text-[#5383E8] font-bold">• Đang xem</span>
                          )}
                        </div>
                      </div>
                    </div>
                  </td>

                  {/* Actual Role + Autofill Warning Badge */}
                  <td className="py-2 px-3">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <RoleBadge role={p.team_position} />
                      {isAutofill ? (
                        <span
                          className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-extrabold uppercase tracking-wider font-mono-num bg-[#E84057]/20 text-[#E84057] border border-[#E84057]/50"
                          title={`Bị xếp trái sở trường từ ${
                            p.main_role ? formatRoleLabel(p.main_role) : 'N/A'
                          } sang ${formatRoleLabel(p.team_position)}`}
                        >
                          <AlertTriangle className="w-3 h-3 shrink-0" />
                          TRÁI VỊ TRÍ
                        </span>
                      ) : (
                        <RoleStatusBadge status={p.role_status} />
                      )}
                    </div>
                    {isAutofill && p.main_role && (
                      <div className="text-[10px] text-rose-300/80 mt-0.5">
                        Sở trường: {formatRoleLabel(p.main_role)}
                      </div>
                    )}
                  </td>

                  {/* KDA & KP */}
                  <td className="py-2 px-3 text-right font-mono-num whitespace-nowrap">
                    <div
                      className={`font-bold ${
                        p.kda >= 4
                          ? 'text-[#5383E8]'
                          : p.kda >= 2.5
                          ? 'text-slate-100'
                          : 'text-slate-400'
                      }`}
                    >
                      {p.kda.toFixed(2)} KDA
                    </div>
                    <div className="text-[10px] text-slate-400">
                      Tham gia {formatPct(p.kill_participation, 0)}
                    </div>
                  </td>

                  {/* Damage & Vision & CS */}
                  <td className="py-2 px-3 text-right font-mono-num whitespace-nowrap">
                    <div className="text-slate-200 font-semibold">
                      {p.damage_per_minute.toFixed(0)} ST/phút
                    </div>
                    <div className="text-[10px] text-slate-400">
                      Mắt {p.vision_score_per_minute.toFixed(1)}/p • Lính 10p: {p.lane_minions_first_10_min.toFixed(0)}
                    </div>
                  </td>

                  {/* Tactical Grade & VIP */}
                  <td className="py-2 px-3 text-right font-mono-num whitespace-nowrap">
                    <div className="flex items-center justify-end gap-2">
                      <SidoGradeBadge grade={p.sido_grade} showScore={false} />
                      <span className="text-xs font-extrabold text-[#E8A63C] w-9 text-right">
                        {p.vip_score.toFixed(1)}
                      </span>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
