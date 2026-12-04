import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, BarChart3, CheckCircle2, ShieldAlert, Swords } from 'lucide-react';
import { api } from '../lib/api';
import type { MatchDetailResponse, MatchParticipantDetail } from '../types/api';
import {
  ArchetypeBadge,
  ChampionIcon,
  ErrorBanner,
  LoadingSpinner,
  MvpAceBadge,
  RegionPill,
  RoleBadge,
  RoleStatusBadge,
  SidoGradeBadge,
} from '../components/common/Badges';
import { TermTooltip } from '../components/common/TermTooltip';
import {
  formatArchetypeLabel,
  formatDuration,
  formatPct,
  formatRoleLabel,
  formatTimeAgo,
} from '../lib/ddragon';

export function MatchDetailPage() {
  const { matchId = '' } = useParams();
  const [match, setMatch] = useState<MatchDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<'scoreboard' | 'lane_diff'>('scoreboard');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getMatchDetail(matchId)
      .then((res) => {
        if (!cancelled) setMatch(res);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Không tải được chi tiết trận đấu');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [matchId]);

  if (loading) return <LoadingSpinner label="Đang tải phân tích trận đấu..." />;
  if (error || !match) {
    return (
      <div className="space-y-4">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-[#5383E8]">
          <ArrowLeft className="w-3.5 h-3.5" /> Quay lại Trang chủ
        </Link>
        <ErrorBanner message={error || 'Không tìm thấy trận đấu'} />
      </div>
    );
  }

  const maxDpm = Math.max(
    1,
    ...match.blue_team.map((p) => p.damage_per_minute),
    ...match.red_team.map((p) => p.damage_per_minute)
  );

  const autofilledPlayers = [
    ...match.blue_team.filter((p) => p.is_autofill === 1).map((p) => ({ side: 'blue' as const, p })),
    ...match.red_team.filter((p) => p.is_autofill === 1).map((p) => ({ side: 'red' as const, p })),
  ];

  const favoriteSide = match.attribution.blue_win_prob_cosine >= 0.5 ? 'Đội Xanh' : 'Đội Đỏ';

  return (
    <div className="space-y-3">
      <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-[#5383E8]">
        <ArrowLeft className="w-3.5 h-3.5" /> Quay lại Bảng xếp hạng
      </Link>

      {/* Pre-Game Summary & Autofill Overview */}
      <section className="grid grid-cols-1 xl:grid-cols-12 gap-3">
        <div className="xl:col-span-6 glass-card rounded p-5 flex flex-col justify-between space-y-4">
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <RegionPill region={match.region} />
                <span className="font-mono-num text-xs text-slate-300">{match.match_id}</span>
              </div>
              <div className="text-xs font-mono-num text-slate-400">
                {formatDuration(match.game_duration_minutes)} • {formatTimeAgo(match.game_creation)}
              </div>
            </div>

            <div className="flex items-center justify-between gap-2 mb-4">
              <h1
                className={`text-2xl font-extrabold tracking-tight ${
                  match.blue_win ? 'text-[#5383E8]' : 'text-[#E84057]'
                }`}
              >
                {match.blue_win ? 'ĐỘI XANH CHIẾN THẮNG' : 'ĐỘI ĐỎ CHIẾN THẮNG'}
              </h1>
              {match.is_upset === 1 && (
                <span className="px-2.5 py-1 rounded bg-[#E8A63C]/20 text-[#E8A63C] border border-[#E8A63C]/45 text-xs font-black tracking-wider inline-flex items-center gap-1">
                  LẬT KÈO <TermTooltip term="upset" iconOnly />
                </span>
              )}
            </div>

            {/* Clean Pre-game Win Probability Bar */}
            <div>
              <div className="flex justify-between text-xs mb-1.5">
                <span className="text-[#7BA4FF] font-semibold">
                  Dự đoán tỷ lệ thắng trước trận
                </span>
                <span className="text-white font-bold font-mono-num">
                  Xanh {formatPct(match.attribution.blue_win_prob_cosine)} — Đỏ{' '}
                  {formatPct(match.attribution.red_win_prob_cosine)}
                </span>
              </div>
              <div className="h-3 rounded-full bg-[#E84057] overflow-hidden shadow-inner">
                <div
                  className="h-full bg-[#5383E8]"
                  style={{ width: `${match.attribution.blue_win_prob_cosine * 100}%` }}
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2.5 pt-3 border-t border-[#31313C] font-mono-num text-center">
            <div className="p-2.5 rounded bg-[#1C1C1F]/75 border border-[#31313C]">
              <div className="text-[10px] text-slate-400">Đội cửa trên</div>
              <div className="text-sm font-bold text-white">{favoriteSide}</div>
            </div>
            <div className="p-2.5 rounded bg-[#1C1C1F]/75 border border-[#31313C]">
              <div className="text-[10px] text-slate-400 flex items-center justify-center gap-1">
                Trái vị trí (X / Đ) <TermTooltip term="autofill" iconOnly />
              </div>
              <div className="text-sm font-bold text-[#E84057]">
                {match.blue_autofill_count} / {match.red_autofill_count}
              </div>
            </div>
            <div className="p-2.5 rounded bg-[#1C1C1F]/75 border border-[#31313C]">
              <div className="text-[10px] text-slate-400">Thời lượng</div>
              <div className="text-sm font-bold text-slate-200">
                {formatDuration(match.game_duration_minutes)}
              </div>
            </div>
          </div>
        </div>

        {/* Autofill Players Summary Card */}
        <div className="xl:col-span-6 glass-card rounded p-5 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200 flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-[#E84057]" />
              Người chơi bị Trái vị trí trong trận
              <TermTooltip term="autofill" iconOnly />
            </h2>
            <span className="text-xs font-mono-num text-slate-400">
              {autofilledPlayers.length} người
            </span>
          </div>

          {autofilledPlayers.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center text-center gap-2 py-8 text-xs text-slate-300">
              <CheckCircle2 className="w-6 h-6 text-[#00BBA3]" />
              <span>Cả 10 người chơi đều đánh đúng vị trí sở trường hoặc vị trí phụ.</span>
            </div>
          ) : (
            <div className="space-y-2 overflow-y-auto max-h-[200px] pr-1">
              {autofilledPlayers.map(({ side, p }) => (
                <div
                  key={p.puuid}
                  className={`px-3 py-2 rounded border flex flex-wrap items-center justify-between gap-2 text-xs ${
                    side === 'blue'
                      ? 'bg-[#5383E8]/10 border-[#5383E8]/30'
                      : 'bg-[#E84057]/10 border-[#E84057]/30'
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <ChampionIcon champion={p.ddragon_key || p.champion_name} size={28} />
                    <div className="min-w-0">
                      <Link
                        to={`/players/${encodeURIComponent(p.puuid)}`}
                        className="font-bold text-white hover:text-[#5383E8] truncate block max-w-[160px]"
                      >
                        {p.display_name}
                      </Link>
                      <div className="text-[11px] text-slate-300 flex items-center gap-1">
                        <span>{p.main_archetype ? formatArchetypeLabel(p.main_archetype) : 'Sở trường khác'}</span>
                        <ArrowRight className="w-3 h-3 text-[#E84057]" />
                        <span className="font-semibold text-[#FF8C9B]">
                          {formatRoleLabel(p.team_position)}
                        </span>
                      </div>
                    </div>
                  </div>
                  <div className="text-right font-mono-num shrink-0">
                    <div className="font-bold text-slate-100">{p.kda.toFixed(2)} KDA</div>
                    <div className="text-[10px] text-[#E8A63C]">VIP {p.vip_score.toFixed(1)}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Tabs: Scoreboard vs Lane Diff */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setTab('scoreboard')}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded text-sm font-bold transition ${
            tab === 'scoreboard'
              ? 'bg-[#5383E8] text-white'
              : 'glass-card text-slate-300 hover:text-white'
          }`}
        >
          <Swords className="w-4 h-4" /> Bảng điểm 10 người (5v5)
        </button>
        <button
          type="button"
          onClick={() => setTab('lane_diff')}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded text-sm font-bold transition ${
            tab === 'lane_diff'
              ? 'bg-[#5383E8] text-white'
              : 'glass-card text-slate-300 hover:text-white'
          }`}
        >
          <BarChart3 className="w-4 h-4" /> So kè từng đường
        </button>
      </div>

      {tab === 'scoreboard' ? (
        <div className="space-y-5">
          <TeamScoreboard
            title="ĐỘI XANH"
            accent="blue"
            won={match.blue_win === 1}
            autofills={match.blue_autofill_count}
            players={match.blue_team}
            maxDpm={maxDpm}
          />
          <TeamScoreboard
            title="ĐỘI ĐỎ"
            accent="red"
            won={match.blue_win === 0}
            autofills={match.red_autofill_count}
            players={match.red_team}
            maxDpm={maxDpm}
          />
        </div>
      ) : (
        <section className="glass-card rounded overflow-hidden">
          <div className="p-4 border-b border-[#31313C]">
            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-200 flex items-center gap-1.5">
              So kè từng vị trí
              <TermTooltip term="skill_5axis" iconOnly />
            </h3>
            <p className="text-xs text-slate-400">
              Hiển thị bên nào thi đấu nổi bật hơn ở từng kỹ năng trong kèo đấu đối đầu.
            </p>
          </div>
          <div className="divide-y divide-[#31313C]">
            {match.lane_diffs.map((lane) => {
              const winnerLabel =
                lane.vip_score_diff > 2
                  ? 'Đội Xanh nhỉnh hơn'
                  : lane.vip_score_diff < -2
                  ? 'Đội Đỏ nhỉnh hơn'
                  : 'Cân bằng';
              const winnerTone =
                lane.vip_score_diff > 2
                  ? 'text-[#5383E8]'
                  : lane.vip_score_diff < -2
                  ? 'text-[#E84057]'
                  : 'text-slate-300';

              return (
                <div key={lane.role} className="p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2.5">
                      {lane.blue_champion && <ChampionIcon champion={lane.blue_champion} size={34} />}
                      <span className="text-sm font-bold text-[#5383E8]">
                        {lane.blue_champion || '—'}
                      </span>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <RoleBadge role={lane.role} />
                      <span className={`text-xs font-bold ${winnerTone}`}>{winnerLabel}</span>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <span className="text-sm font-bold text-[#E84057]">
                        {lane.red_champion || '—'}
                      </span>
                      {lane.red_champion && <ChampionIcon champion={lane.red_champion} size={34} />}
                    </div>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
                    {[
                      { label: 'Đi đường', val: lane.s1_diff },
                      { label: 'Mục tiêu', val: lane.s2_diff },
                      { label: 'Đảo đường', val: lane.s3_diff },
                      { label: 'Tầm nhìn', val: lane.s4_diff },
                      { label: 'Giao tranh', val: lane.s5_diff },
                    ].map((ax) => {
                      const sideText =
                        ax.val > 0.25 ? 'Xanh hơn' : ax.val < -0.25 ? 'Đỏ hơn' : 'Ngang nhau';
                      const sideColor =
                        ax.val > 0.25
                          ? 'text-[#5383E8]'
                          : ax.val < -0.25
                          ? 'text-[#E84057]'
                          : 'text-slate-400';
                      return (
                        <div
                          key={ax.label}
                          className="px-2.5 py-2 rounded bg-[#1C1C1F]/75 border border-[#31313C] flex items-center justify-between"
                        >
                          <span className="text-slate-400 text-[11px]">{ax.label}</span>
                          <span className={`font-bold text-[11px] ${sideColor}`}>{sideText}</span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}

function TeamScoreboard({
  title,
  accent,
  won,
  autofills,
  players,
  maxDpm,
}: {
  title: string;
  accent: 'blue' | 'red';
  won: boolean;
  autofills: number;
  players: MatchParticipantDetail[];
  maxDpm: number;
}) {
  const isBlue = accent === 'blue';
  return (
    <section className="glass-card rounded overflow-hidden">
      <div
        className={`px-4 py-3 border-b border-[#31313C] flex flex-wrap items-center justify-between gap-2 ${
          isBlue ? 'bg-[#5383E8]/10' : 'bg-[#E84057]/10'
        }`}
      >
        <div className="flex items-center gap-2.5">
          <span
            className={`text-sm font-extrabold tracking-wider ${
              isBlue ? 'text-[#5383E8]' : 'text-[#E84057]'
            }`}
          >
            {title}
          </span>
          <span
            className={`px-2 py-0.5 rounded text-[10px] font-black uppercase ${
              won
                ? 'bg-[#00BBA3]/20 text-[#00BBA3] border border-[#00BBA3]/40'
                : 'bg-slate-800 text-slate-400 border border-[#31313C]'
            }`}
          >
            {won ? 'CHIẾN THẮNG' : 'THẤT BẠI'}
          </span>
        </div>
        <div className="flex items-center gap-4 text-xs font-mono-num text-slate-300">
          <span className="text-[#E84057]">Trái vị trí: {autofills}</span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-[#31313C] text-[10px] font-bold uppercase tracking-wider text-slate-400 bg-[#1C1C1F]/60">
              <th className="py-2.5 px-3">Tướng &amp; Người chơi</th>
              <th className="py-2.5 px-3">
                <TermTooltip term="autofill">Vị trí / Trái sở trường</TermTooltip>
              </th>
              <th className="py-2.5 px-3">KDA &amp; Tham gia</th>
              <th className="py-2.5 px-3">Sát thương/phút</th>
              <th className="py-2.5 px-3">Tầm nhìn / Lính 10p</th>
              <th className="py-2.5 px-3">
                <TermTooltip term="sido">Đóng góp</TermTooltip>
              </th>
              <th className="py-2.5 px-3">
                <TermTooltip term="vip_score">VIP</TermTooltip>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#31313C] text-xs">
            {players.map((p) => {
              const dpmPct = Math.min(100, (p.damage_per_minute / maxDpm) * 100);
              return (
                <tr key={p.puuid} className="hover:bg-white/[0.03] transition-colors">
                  <td className="py-3 px-3">
                    <div className="flex items-center gap-2.5">
                      <ChampionIcon champion={p.ddragon_key || p.champion_name} size={36} />
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <Link
                            to={`/players/${encodeURIComponent(p.puuid)}`}
                            className="font-semibold text-white hover:text-[#5383E8] truncate max-w-[160px]"
                          >
                            {p.display_name}
                          </Link>
                          <MvpAceBadge badge={p.badge} />
                        </div>
                        <div className="flex items-center gap-1.5 mt-0.5">
                          <span className="text-[11px] text-slate-400">{p.champion_name}</span>
                          <ArchetypeBadge archetype={p.archetype} className="text-[10px] py-0" />
                        </div>
                      </div>
                    </div>
                  </td>

                  <td className="py-3 px-3">
                    <div className="flex items-center gap-1.5">
                      <RoleBadge role={p.team_position} />
                      <RoleStatusBadge status={p.role_status} />
                    </div>
                    {p.is_autofill === 1 && p.main_archetype && (
                      <div className="flex items-center gap-1 mt-1 text-[10px] text-[#E84057]">
                        <ShieldAlert className="w-3 h-3 shrink-0" />
                        <span>{formatArchetypeLabel(p.main_archetype)}</span>
                        <ArrowRight className="w-2.5 h-2.5" />
                        <span>{formatRoleLabel(p.team_position)}</span>
                      </div>
                    )}
                  </td>

                  <td className="py-3 px-3 font-mono-num">
                    <div className="font-bold text-slate-100">{p.kda.toFixed(2)} KDA</div>
                    <div className="text-[10px] text-slate-400">
                      Tham gia {formatPct(p.kill_participation, 0)} • Solo {p.solo_kills}
                    </div>
                  </td>

                  <td className="py-3 px-3 font-mono-num">
                    <div className="w-28">
                      <div className="text-slate-200 font-semibold mb-1">
                        {p.damage_per_minute.toFixed(0)}/p
                      </div>
                      <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                        <div
                          className={`h-full rounded-full ${isBlue ? 'bg-[#5383E8]' : 'bg-[#E84057]'}`}
                          style={{ width: `${dpmPct}%` }}
                        />
                      </div>
                    </div>
                  </td>

                  <td className="py-3 px-3 font-mono-num text-slate-300">
                    <div>Mắt {p.vision_score_per_minute.toFixed(1)}/p</div>
                    <div className="text-[10px] text-slate-400">
                      Lính 10p: {p.lane_minions_first_10_min.toFixed(0)} • Vàng {p.gold_per_minute.toFixed(0)}/p
                    </div>
                  </td>

                  <td className="py-3 px-3">
                    <SidoGradeBadge grade={p.sido_grade} showScore={false} />
                  </td>

                  <td className="py-3 px-3 font-mono-num font-extrabold text-[#E8A63C] text-sm">
                    {p.vip_score.toFixed(1)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
