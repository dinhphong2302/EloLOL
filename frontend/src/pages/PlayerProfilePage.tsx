import React, { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Info,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { api } from '../lib/api';
import {
  ROLES,
  type MatchDetailResponse,
  type PlayerMatchItem,
  type PlayerMatchesResponse,
  type PlayerProfileResponse,
} from '../types/api';
import {
  ArchetypeBadge,
  ChampionIcon,
  ErrorBanner,
  LoadingSpinner,
  MvpAceBadge,
  PlaystyleTag,
  RegionPill,
  RoleBadge,
  RoleStatusBadge,
  SidoGradeBadge,
} from '../components/common/Badges';
import { RankEmblem, resolveRankTier } from '../components/common/RankEmblem';
import { EChartBox } from '../components/common/EChartBox';
import { MatchTenPlayersTable } from '../components/MatchTenPlayersTable';
import { TermTooltip } from '../components/common/TermTooltip';
import {
  formatArchetypeLabel,
  formatDuration,
  formatPct,
  formatRoleLabel,
  formatTimeAgo,
  getRoleDefaultSpells,
  getSummonerSpellUrl,
} from '../lib/ddragon';

function zToScore100(z: number): number {
  return Math.round(Math.min(100, Math.max(0, 50 + z * 20)));
}

const SIDO_METRICS = [
  {
    key: 'z_v_pre_obj' as const,
    rawKey: 'avg_v_pre_obj' as const,
    label: 'Tầm nhìn Mục tiêu',
    tip: 'Cắm/phá mắt trong 60 giây trước Rồng/Baron.',
  },
  {
    key: 'z_t_roam' as const,
    rawKey: 'avg_t_roam' as const,
    label: 'Đảo đường',
    tip: 'Tần suất di chuyển hỗ trợ đường khác tạo nhịp trận đấu.',
  },
  {
    key: 'z_e_engage' as const,
    rawKey: 'avg_e_engage' as const,
    label: 'Mở giao tranh',
    tip: 'Hiệu quả mở combat & đóng góp khống chế.',
  },
  {
    key: 'z_r_deficit' as const,
    rawKey: 'avg_r_deficit' as const,
    label: 'Bản lĩnh Lật kèo',
    tip: 'Giữ phong độ & lật kèo khi đội bị dẫn tiền.',
  },
];

// Lightweight shared cache for 10-player mini roster previews in match strips
const previewRosterCache = new Map<string, MatchDetailResponse>();

export function PlayerProfilePage() {
  const { puuid = '' } = useParams();
  const { region, ddragonVersion } = useApp();

  const [profile, setProfile] = useState<PlayerProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [resolving, setResolving] = useState(false);
  const [resolveNote, setResolveNote] = useState<string | null>(null);

  // 7-day vs 14-day trend toggle
  const [trendRange, setTrendRange] = useState<7 | 14>(7);

  // Match history filters
  const [roleFilter, setRoleFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [champFilter, setChampFilter] = useState<string>('');
  const [page, setPage] = useState<number>(1);
  const [matches, setMatches] = useState<PlayerMatchesResponse | null>(null);
  const [matchesLoading, setMatchesLoading] = useState(true);
  const [expandedMatchIds, setExpandedMatchIds] = useState<Record<string, boolean>>({});
  const [rosters, setRosters] = useState<Record<string, MatchDetailResponse>>({});

  const toggleMatchExpand = (matchId: string) => {
    setExpandedMatchIds((prev) => ({
      ...prev,
      [matchId]: !prev[matchId],
    }));
  };

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getPlayerProfile(puuid, region)
      .then((res) => {
        if (!cancelled) setProfile(res);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Không tải được hồ sơ');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [puuid, region]);

  useEffect(() => {
    setPage(1);
    setExpandedMatchIds({});
  }, [puuid, roleFilter, statusFilter, champFilter]);

  useEffect(() => {
    let cancelled = false;
    setMatchesLoading(true);
    api
      .getPlayerMatches(puuid, {
        role: roleFilter === 'ALL' ? undefined : roleFilter,
        role_status: statusFilter === 'ALL' ? undefined : statusFilter,
        champion: champFilter.trim() || undefined,
        page,
        limit: 20,
      })
      .then((res) => {
        if (!cancelled) setMatches(res);
      })
      .catch(() => {
        if (!cancelled) setMatches(null);
      })
      .finally(() => {
        if (!cancelled) setMatchesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [puuid, roleFilter, statusFilter, champFilter, page]);

  // Prefetch 10-player compact roster for first 10 visible matches (OP.GG right column)
  useEffect(() => {
    if (!matches || matches.items.length === 0) return;
    let cancelled = false;
    const targets = matches.items.slice(0, 10);

    // Seed from cache immediately
    const cachedMap: Record<string, MatchDetailResponse> = {};
    const missing: string[] = [];
    targets.forEach((m) => {
      const hit = previewRosterCache.get(m.match_id);
      if (hit) cachedMap[m.match_id] = hit;
      else missing.push(m.match_id);
    });
    if (Object.keys(cachedMap).length > 0) {
      setRosters((prev) => ({ ...prev, ...cachedMap }));
    }

    if (missing.length === 0) return;
    Promise.allSettled(
      missing.map((id) =>
        api.getMatchDetail(id).then((detail) => {
          previewRosterCache.set(id, detail);
          return [id, detail] as const;
        })
      )
    ).then((results) => {
      if (cancelled) return;
      const fetched: Record<string, MatchDetailResponse> = {};
      results.forEach((r) => {
        if (r.status === 'fulfilled') {
          fetched[r.value[0]] = r.value[1];
        }
      });
      if (Object.keys(fetched).length > 0) {
        setRosters((prev) => ({ ...prev, ...fetched }));
      }
    });

    return () => {
      cancelled = true;
    };
  }, [matches]);

  const handleResolveIdentity = async () => {
    setResolving(true);
    setResolveNote(null);
    try {
      await api.resolvePlayerIdentity(puuid, true);
      const updated = await api.getPlayerProfile(puuid, region);
      setProfile(updated);
      setResolveNote('Đã cập nhật');
    } catch (err: unknown) {
      setResolveNote(err instanceof Error ? err.message : 'Riot API tạm gián đoạn');
    } finally {
      setResolving(false);
    }
  };

  // 7-day / 14-day score trend chart data
  const trendChartOption = useMemo(() => {
    const items = matches?.items ?? [];
    if (items.length === 0) return null;

    // Anchor window to latest match timestamp so historical datasets always display clean 7d/14d trends
    const sortedAsc = [...items].sort((a, b) => a.game_creation - b.game_creation);
    const latestTs = sortedAsc[sortedAsc.length - 1].game_creation;
    const cutoffTs = latestTs - trendRange * 24 * 60 * 60 * 1000;
    const inWindow = sortedAsc.filter((m) => m.game_creation >= cutoffTs);
    const source = inWindow.length >= 2 ? inWindow : sortedAsc.slice(-trendRange);

    // Group by calendar date (dd/mm)
    const byDay = new Map<string, { vipSum: number; sidoSum: number; count: number; wins: number }>();
    source.forEach((m) => {
      const d = new Date(m.game_creation);
      const label = `${d.getDate().toString().padStart(2, '0')}/${(d.getMonth() + 1)
        .toString()
        .padStart(2, '0')}`;
      const cur = byDay.get(label) ?? { vipSum: 0, sidoSum: 0, count: 0, wins: 0 };
      cur.vipSum += m.vip_score;
      cur.sidoSum += m.sido_score;
      cur.count += 1;
      cur.wins += m.win === 1 ? 1 : 0;
      byDay.set(label, cur);
    });

    let labels: string[] = [];
    let vipSeries: number[] = [];

    if (byDay.size >= 3) {
      byDay.forEach((v, k) => {
        labels.push(k);
        vipSeries.push(Number((v.vipSum / v.count).toFixed(1)));
      });
    } else {
      // Fallback per-match if all matches occurred on 1-2 days
      source.forEach((m, idx) => {
        labels.push(`#${idx + 1}`);
        vipSeries.push(Number(m.vip_score.toFixed(1)));
      });
    }

    return {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#1C1C1F',
        borderColor: '#424254',
        textStyle: { color: '#F2F2F5', fontSize: 11 },
      },
      grid: { top: 18, right: 16, bottom: 22, left: 32 },
      xAxis: {
        type: 'category',
        data: labels,
        axisLabel: { color: '#9E9EB1', fontSize: 10 },
        axisLine: { lineStyle: { color: '#31313C' } },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 100,
        axisLabel: { color: '#9E9EB1', fontSize: 10 },
        splitLine: { lineStyle: { color: '#31313C' } },
      },
      series: [
        {
          name: 'Điểm VIP',
          type: 'line',
          smooth: true,
          symbolSize: 5,
          lineStyle: { color: '#5383E8', width: 2 },
          itemStyle: { color: '#5383E8' },
          areaStyle: { color: 'rgba(83, 131, 232, 0.14)' },
          data: vipSeries,
        },
      ],
    };
  }, [matches, trendRange]);

  const radarOption = useMemo(() => {
    if (!profile) return {};
    const p = profile.skill_radar_player;
    const avg = profile.skill_radar_archetype_avg;
    const vals = [
      p.s1_laning_trade,
      p.s2_macro_objective,
      p.s3_roaming_tempo,
      p.s4_vision_engage,
      p.s5_teamfight_survival,
    ].map(zToScore100);
    const avgVals = [
      avg.s1_laning_trade,
      avg.s2_macro_objective,
      avg.s3_roaming_tempo,
      avg.s4_vision_engage,
      avg.s5_teamfight_survival,
    ].map(zToScore100);

    return {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        backgroundColor: '#1C1C1F',
        borderColor: '#424254',
        textStyle: { color: '#F2F2F5', fontSize: 11 },
      },
      legend: {
        bottom: 0,
        textStyle: { color: '#9E9EB1', fontSize: 10 },
        data: ['Người chơi', 'TB lối chơi'],
      },
      radar: {
        radius: '48%',
        center: ['50%', '46%'],
        indicator: [
          { name: 'Đi đường', min: 0, max: 100 },
          { name: 'Mục tiêu', min: 0, max: 100 },
          { name: 'Đảo đường', min: 0, max: 100 },
          { name: 'Tầm nhìn', min: 0, max: 100 },
          { name: 'Giao tranh', min: 0, max: 100 },
        ],
        axisName: { color: '#C8C8D4', fontSize: 10, fontWeight: 600 },
        splitLine: { lineStyle: { color: '#31313C' } },
        splitArea: { areaStyle: { color: ['#222229', '#282830'] } },
        axisLine: { lineStyle: { color: '#3C3C4A' } },
      },
      series: [
        {
          type: 'radar',
          data: [
            {
              value: avgVals,
              name: 'TB lối chơi',
              lineStyle: { color: '#7B7A8E', width: 1.5, type: 'dashed' },
              itemStyle: { color: '#7B7A8E' },
              areaStyle: { color: 'rgba(123, 122, 142, 0.14)' },
            },
            {
              value: vals,
              name: 'Người chơi',
              lineStyle: { color: '#5383E8', width: 2 },
              itemStyle: { color: '#5383E8' },
              areaStyle: { color: 'rgba(83, 131, 232, 0.22)' },
            },
          ],
        },
      ],
    };
  }, [profile]);

  if (loading) return <LoadingSpinner label="Đang tải hồ sơ người chơi..." />;
  if (error || !profile) {
    return (
      <div className="space-y-3">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-[#9E9EB1] hover:text-[#5383E8]">
          <ArrowLeft className="w-3.5 h-3.5" /> Quay lại Bảng xếp hạng
        </Link>
        <ErrorBanner message={error || 'Không tìm thấy người chơi'} />
      </div>
    );
  }

  const topChamp = profile.top_champions[0];
  const tier = resolveRankTier(profile.rank_info, profile.latest_base_mmr, profile.leaderboard_rank);

  return (
    <div className="space-y-3">
      {/* Compact Profile Header Bar (OP.GG style) */}
      <section className="op-card px-4 py-3.5 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="relative shrink-0">
            <ChampionIcon
              champion={topChamp?.ddragon_key || topChamp?.champion_name || 'Aatrox'}
              size={68}
              rounded="rounded"
              className="border-2 border-[#424254]"
            />
            <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 px-1.5 py-0.5 rounded-[3px] bg-[#1C1C1F] border border-[#424254] text-[#F4C874] text-[10px] font-bold font-mono-num whitespace-nowrap">
              Hạng #{profile.leaderboard_rank}
            </span>
          </div>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <h1 className="text-xl font-extrabold text-white tracking-tight">
                {profile.display_name}
              </h1>
              <RegionPill region={profile.region} />
              <RoleBadge role={profile.current_main_role} />
              <ArchetypeBadge archetype={profile.current_main_archetype} />
            </div>

            {profile.tags.length > 0 && (
              <div className="flex flex-wrap gap-1 mt-1.5">
                {profile.tags.map((t) => (
                  <PlaystyleTag key={t} tag={t} />
                ))}
              </div>
            )}

            <div className="flex items-center gap-2 mt-2">
              <button
                type="button"
                onClick={handleResolveIdentity}
                disabled={resolving}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[3px] bg-[#5383E8] hover:bg-[#4171D6] text-xs font-bold text-white transition disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${resolving ? 'animate-spin' : ''}`} />
                Cập nhật
              </button>
              <Link
                to="/"
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-[3px] bg-[#31313C] hover:bg-[#3C3C4A] text-xs font-semibold text-[#C8C8D4]"
              >
                <ArrowLeft className="w-3 h-3" /> Bảng xếp hạng
              </Link>
              {resolveNote && (
                <span className="text-[11px] text-[#9E9EB1]">{resolveNote}</span>
              )}
            </div>
          </div>
        </div>

        {/* Right Quick Stat Strip */}
        <div className="grid grid-cols-3 gap-2 font-mono-num shrink-0">
          <div className="px-3 py-2 rounded-[3px] bg-[#1C1C1F] border border-[#31313C] text-center">
            <div className="text-[10px] text-[#7B7A8E]">Tỷ lệ thắng</div>
            <div className="text-base font-extrabold text-[#5383E8]">
              {formatPct(profile.winrate, 0)}
            </div>
          </div>
          <div className="px-3 py-2 rounded-[3px] bg-[#1C1C1F] border border-[#31313C] text-center">
            <div className="text-[10px] text-[#7B7A8E] flex items-center justify-center gap-1">
              Đóng góp <TermTooltip term="sido" iconOnly />
            </div>
            <div className="text-base font-extrabold text-[#00BBA3]">
              Hạng {profile.sido_breakdown.sido_grade}
            </div>
          </div>
          <div className="px-3 py-2 rounded-[3px] bg-[#1C1C1F] border border-[#31313C] text-center">
            <div className="text-[10px] text-[#7B7A8E] flex items-center justify-center gap-1">
              Điểm VIP <TermTooltip term="vip_score" iconOnly />
            </div>
            <div className="text-base font-extrabold text-[#E8A63C]">
              {profile.avg_vip_score.toFixed(1)}
            </div>
          </div>
        </div>
      </section>

      {/* OP.GG Classic 2-Column Asymmetric Layout: Left Sidebar (4 cols) + Right Feed (8 cols) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-start">
        {/* LEFT SIDEBAR */}
        <aside className="lg:col-span-4 space-y-3">
          {/* 1. Ranked Tier Card (Emblem + Tier + LP + Winrate + W/L) */}
          <div className="op-card overflow-hidden">
            <div className="px-3 py-2 border-b border-[#31313C] bg-[#222229] flex items-center justify-between text-xs">
              <span className="font-bold text-[#F2F2F5]">Xếp hạng Đơn/Đôi</span>
              <span className="text-[11px] font-mono-num text-[#9E9EB1]">
                {profile.region.toUpperCase()} • Top #{profile.leaderboard_rank}
              </span>
            </div>
            <div className="p-3 flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div
                  className="w-16 h-16 rounded-full flex items-center justify-center border shrink-0 overflow-visible"
                  style={{ backgroundColor: tier.bg, borderColor: tier.border }}
                >
                  <RankEmblem
                    tierKey={tier.tierKey}
                    emblemUrl={tier.emblemUrl}
                    variant="full"
                    size={62}
                  />
                </div>
                <div>
                  <div className="text-base font-extrabold leading-tight" style={{ color: tier.color }}>
                    {tier.label}
                  </div>
                  <div className="text-xs font-mono-num font-bold text-[#E4E4EB] mt-0.5">
                    {tier.lp.toLocaleString()} LP
                  </div>
                </div>
              </div>

              <div className="text-right font-mono-num shrink-0">
                <div className="text-xs font-bold text-[#9E9EB1]">
                  <span className="text-[#5383E8]">{profile.wins}T</span>{' '}
                  <span className="text-[#E84057]">{profile.losses}B</span>
                </div>
                <div
                  className={`text-sm font-extrabold mt-0.5 ${
                    profile.winrate >= 0.55
                      ? 'text-[#5383E8]'
                      : profile.winrate < 0.48
                      ? 'text-[#E84057]'
                      : 'text-[#F2F2F5]'
                  }`}
                >
                  Tỷ lệ thắng {formatPct(profile.winrate, 0)}
                </div>
                <div className="text-[10px] text-[#7B7A8E]">{profile.total_games} trận</div>
              </div>
            </div>
          </div>

          {/* 2. 7-Day / 14-Day Score Progression Chart */}
          <div className="op-card overflow-hidden">
            <div className="px-3 py-2 border-b border-[#31313C] bg-[#222229] flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-[#F2F2F5]">
                Biểu đồ phong độ (Điểm VIP)
              </span>
              <div className="flex items-center gap-1">
                {([7, 14] as const).map((days) => (
                  <button
                    key={days}
                    type="button"
                    onClick={() => setTrendRange(days)}
                    className={`px-2 py-0.5 rounded-[3px] text-[11px] font-bold transition ${
                      trendRange === days
                        ? 'bg-[#5383E8] text-white'
                        : 'bg-[#1C1C1F] text-[#9E9EB1] border border-[#31313C] hover:text-white'
                    }`}
                  >
                    {days} ngày
                  </button>
                ))}
              </div>
            </div>
            <div className="p-2.5">
              {trendChartOption ? (
                <EChartBox option={trendChartOption} height={155} />
              ) : (
                <div className="h-[140px] flex items-center justify-center text-xs text-[#7B7A8E]">
                  Chưa đủ trận đấu để vẽ biểu đồ.
                </div>
              )}
            </div>
          </div>

          {/* 3. Champion Pool (OP.GG Dense List) */}
          <div className="op-card overflow-hidden">
            <div className="px-3 py-2 border-b border-[#31313C] bg-[#222229] flex items-center justify-between text-xs">
              <span className="font-bold text-[#F2F2F5]">Tướng chơi nhiều nhất</span>
              <span className="text-[10px] text-[#7B7A8E]">KDA / Tỷ lệ thắng</span>
            </div>
            <div className="divide-y divide-[#31313C]">
              {profile.top_champions.slice(0, 6).map((c) => {
                const losses = Math.max(0, c.games - c.wins);
                return (
                  <div
                    key={c.champion_name}
                    className="px-3 py-2 flex items-center justify-between gap-2 hover:bg-[#31313C]/60"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <ChampionIcon
                        champion={c.ddragon_key || c.champion_name}
                        size={32}
                        rounded="rounded-full"
                      />
                      <div className="min-w-0">
                        <div className="text-xs font-bold text-white truncate">
                          {c.champion_name}
                        </div>
                        <div className="text-[10px] text-[#9E9EB1] font-mono-num">
                          VIP {c.avg_vip.toFixed(0)} • {c.games} trận
                        </div>
                      </div>
                    </div>

                    <div className="text-center font-mono-num shrink-0">
                      <div className="text-xs font-bold text-[#E4E4EB]">
                        {c.avg_kda.toFixed(2)}:1
                      </div>
                      <div className="text-[10px] text-[#7B7A8E]">KDA</div>
                    </div>

                    <div className="text-right font-mono-num shrink-0 w-16">
                      <div
                        className={`text-xs font-bold ${
                          c.winrate >= 0.6
                            ? 'text-[#E84057]'
                            : c.winrate >= 0.5
                            ? 'text-[#5383E8]'
                            : 'text-[#9E9EB1]'
                        }`}
                      >
                        {formatPct(c.winrate, 0)}
                      </div>
                      <div className="text-[10px] text-[#7B7A8E]">
                        {c.wins}T {losses}B
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* 4. 5-Axis Skill Radar (Compact) */}
          <div className="op-card overflow-hidden">
            <div className="px-3 py-2 border-b border-[#31313C] bg-[#222229] flex items-center justify-between text-xs">
              <span className="font-bold text-[#F2F2F5] flex items-center gap-1">
                Bản đồ 5 Kỹ năng <TermTooltip term="skill_5axis" iconOnly />
              </span>
              <span className="text-[10px] text-[#9E9EB1]">
                {formatArchetypeLabel(profile.current_main_archetype)}
              </span>
            </div>
            <div className="p-2">
              <EChartBox option={radarOption} height={220} />
            </div>
          </div>

          {/* 5. Autofill Risk Matrix (Compact) */}
          <div className="op-card overflow-hidden">
            <div className="px-3 py-2 border-b border-[#31313C] bg-[#222229] flex items-center justify-between text-xs">
              <span className="font-bold text-[#F2F2F5] flex items-center gap-1">
                <ShieldAlert className="w-3.5 h-3.5 text-[#E84057]" />
                Rủi ro Trái vị trí <TermTooltip term="autofill" iconOnly />
              </span>
            </div>
            <div className="p-2.5 space-y-2">
              <div className="grid grid-cols-3 gap-1.5 font-mono-num">
                <RoleMasteryBox
                  label="Sở trường"
                  color="bg-[#1F3431] text-[#00BBA3] border-[#2C524C]"
                  games={profile.role_mastery.primary_games}
                  wr={profile.role_mastery.primary_winrate}
                />
                <RoleMasteryBox
                  label="Vị trí phụ"
                  color="bg-[#3A3222] text-[#E8A63C] border-[#5C4E32]"
                  games={profile.role_mastery.secondary_games}
                  wr={profile.role_mastery.secondary_winrate}
                />
                <RoleMasteryBox
                  label="Trái vị trí"
                  color="bg-[#59343B] text-[#FF8C9B] border-[#7D444F]"
                  games={profile.role_mastery.autofill_games}
                  wr={profile.role_mastery.autofill_winrate}
                />
              </div>

              <div className="divide-y divide-[#31313C] border border-[#31313C] rounded-[3px] overflow-hidden">
                {profile.autofill_risk_matrix.map((row) => (
                  <div
                    key={row.target_role}
                    className={`flex items-center justify-between px-2.5 py-1.5 text-[11px] ${
                      row.is_native_role ? 'bg-[#1F3431]/50' : 'bg-[#1C1C1F]'
                    }`}
                  >
                    <div className="flex items-center gap-1.5">
                      <RoleBadge role={row.target_role} />
                      {row.is_native_role && (
                        <span className="text-[10px] font-bold text-[#00BBA3]">Chính</span>
                      )}
                    </div>
                    <div className="flex items-center gap-2.5 font-mono-num">
                      <span className="text-[#9E9EB1]">
                        hợp {Math.round(Math.max(0, row.cosine_similarity) * 100)}%
                      </span>
                      <span
                        className={`font-bold w-12 text-right ${
                          row.expected_winrate_delta_pct < -2.5
                            ? 'text-[#E84057]'
                            : row.expected_winrate_delta_pct < 0
                            ? 'text-[#E8A63C]'
                            : 'text-[#00BBA3]'
                        }`}
                      >
                        {row.is_native_role
                          ? '0.0%'
                          : `${row.expected_winrate_delta_pct.toFixed(1)}%`}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </aside>

        {/* RIGHT MAIN COLUMN */}
        <div className="lg:col-span-8 space-y-3">
          {/* Compact SIDO 4-Pillar Strip */}
          <section className="op-card px-3 py-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
              <div className="flex items-center gap-1.5 text-xs font-bold text-white">
                <Sparkles className="w-3.5 h-3.5 text-[#E8A63C]" />
                <span>Điểm mạnh chiến thuật</span>
                <TermTooltip term="sido" iconOnly />
                <SidoGradeBadge
                  grade={profile.sido_breakdown.sido_grade}
                  showScore={false}
                />
              </div>
              <span className="text-[11px] font-mono-num text-[#7BA4FF]">
                Top {Math.max(1, Math.round(100 - profile.sido_breakdown.sido_percentile))}% vị trí{' '}
                {formatRoleLabel(profile.current_main_role)}
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {SIDO_METRICS.map((m) => {
                const zVal = profile.sido_breakdown[
                  `avg_${m.key}` as keyof typeof profile.sido_breakdown
                ] as number;
                const score100 = zToScore100(zVal);
                return (
                  <div
                    key={m.key}
                    title={m.tip}
                    className="bg-[#1C1C1F] border border-[#31313C] rounded-[3px] px-2.5 py-1.5"
                  >
                    <div className="flex items-center justify-between text-[11px] mb-1">
                      <span className="text-[#9E9EB1] truncate flex items-center gap-1">
                        {m.label}
                        <Info className="w-2.5 h-2.5 text-[#7B7A8E] shrink-0" />
                      </span>
                      <span
                        className={`font-mono-num font-bold ${
                          score100 >= 60
                            ? 'text-[#00BBA3]'
                            : score100 <= 40
                            ? 'text-[#E84057]'
                            : 'text-[#E4E4EB]'
                        }`}
                      >
                        {score100}/100
                      </span>
                    </div>
                    <div className="h-1 bg-[#31313C] rounded-sm overflow-hidden">
                      <div
                        className={`h-full ${score100 >= 50 ? 'bg-[#5383E8]' : 'bg-[#E84057]'}`}
                        style={{ width: `${score100}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Match History Filter Bar */}
          <section className="op-card px-3 py-2 flex flex-wrap items-center justify-between gap-2 bg-[#222229]">
            <div className="text-xs font-bold text-white">
              Lịch sử đấu{' '}
              <span className="font-mono-num text-[#9E9EB1] font-normal">
                ({matches ? `${matches.total} trận` : '...'})
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <select
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value)}
                className="bg-[#1C1C1F] border border-[#31313C] rounded-[3px] px-2 py-1 text-xs text-[#F2F2F5]"
              >
                <option value="ALL">Tất cả vị trí</option>
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {formatRoleLabel(r)}
                  </option>
                ))}
              </select>

              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="bg-[#1C1C1F] border border-[#31313C] rounded-[3px] px-2 py-1 text-xs text-[#F2F2F5]"
              >
                <option value="ALL">Mọi trạng thái</option>
                <option value="PRIMARY">Sở trường</option>
                <option value="SECONDARY">Vị trí phụ</option>
                <option value="AUTOFILL">Trái vị trí</option>
              </select>

              <input
                type="text"
                value={champFilter}
                onChange={(e) => setChampFilter(e.target.value)}
                placeholder="Lọc tướng..."
                className="bg-[#1C1C1F] border border-[#31313C] rounded-[3px] px-2 py-1 text-xs text-[#F2F2F5] placeholder:text-[#7B7A8E] w-28 focus:outline-none focus:border-[#5383E8]"
              />
            </div>
          </section>

          {/* OP.GG Stacked Thin Horizontal Match Strips */}
          {matchesLoading ? (
            <div className="op-card">
              <LoadingSpinner label="Đang tải lịch sử đấu..." />
            </div>
          ) : !matches || matches.items.length === 0 ? (
            <div className="op-card py-10 text-center text-xs text-[#9E9EB1]">
              Không có trận đấu nào khớp với bộ lọc.
            </div>
          ) : (
            <div className="space-y-1.5">
              {matches.items.map((m) => (
                <OpggMatchStrip
                  key={m.match_id}
                  match={m}
                  profilePuuid={profile.puuid}
                  ddragonVersion={ddragonVersion}
                  roster={rosters[m.match_id]}
                  isExpanded={Boolean(expandedMatchIds[m.match_id])}
                  onToggleExpand={() => toggleMatchExpand(m.match_id)}
                />
              ))}
            </div>
          )}

          {/* Pagination */}
          {matches && matches.total_pages > 1 && (
            <div className="op-card px-3 py-2 flex items-center justify-between text-xs text-[#9E9EB1] bg-[#222229]">
              <span className="font-mono-num">
                Trang {matches.page} / {matches.total_pages}
              </span>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="flex items-center gap-1 px-2.5 py-1 rounded-[3px] bg-[#282830] border border-[#31313C] text-[#F2F2F5] disabled:opacity-40"
                >
                  <ChevronLeft className="w-3.5 h-3.5" /> Trước
                </button>
                <button
                  type="button"
                  disabled={page >= matches.total_pages}
                  onClick={() => setPage((p) => Math.min(matches.total_pages, p + 1))}
                  className="flex items-center gap-1 px-2.5 py-1 rounded-[3px] bg-[#282830] border border-[#31313C] text-[#F2F2F5] disabled:opacity-40"
                >
                  Sau <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function OpggMatchStrip({
  match: m,
  profilePuuid,
  ddragonVersion,
  roster,
  isExpanded,
  onToggleExpand,
}: {
  match: PlayerMatchItem;
  profilePuuid: string;
  ddragonVersion: string;
  roster?: MatchDetailResponse;
  isExpanded: boolean;
  onToggleExpand: () => void;
}) {
  const isWin = m.win === 1;
  const [spell1, spell2] = getRoleDefaultSpells(m.team_position);
  const csPerMin = m.lane_minions_first_10_min / 10;

  // 6 compact square stat/item-style slots (22x22) using real match telemetry
  const telemetrySlots = [
    { label: 'CS', val: m.lane_minions_first_10_min.toFixed(0), tip: `Lính 10 phút đầu: ${m.lane_minions_first_10_min.toFixed(0)}` },
    { label: 'G', val: Math.round(m.gold_per_minute).toString(), tip: `Vàng/phút: ${m.gold_per_minute.toFixed(0)}` },
    { label: 'DMG', val: Math.round(m.damage_per_minute).toString(), tip: `Sát thương/phút: ${m.damage_per_minute.toFixed(0)}` },
    { label: 'VIS', val: m.vision_score_per_minute.toFixed(1), tip: `Điểm tầm nhìn/phút: ${m.vision_score_per_minute.toFixed(2)}` },
    { label: 'KP', val: `${Math.round(m.kill_participation * 100)}`, tip: `Tỷ lệ tham gia hạ gục: ${formatPct(m.kill_participation, 0)}` },
    { label: 'SK', val: m.solo_kills.toString(), tip: `Hạ gục đơn: ${m.solo_kills}` },
  ];

  return (
    <div className="rounded-[4px] overflow-hidden border border-[#31313C]">
      <div
        className={`flex items-stretch transition-colors border-l-[6px] ${
          isWin
            ? 'bg-[#28344E] hover:bg-[#2E3C59] border-l-[#5383E8]'
            : 'bg-[#59343B] hover:bg-[#633A42] border-l-[#E84057]'
        }`}
      >
        {/* Main Clickable Content */}
        <div className="flex-1 px-2.5 py-2 flex flex-wrap lg:flex-nowrap items-center justify-between gap-2 min-w-0">
          {/* Col 1: Result & Time */}
          <Link
            to={`/matches/${encodeURIComponent(m.match_id)}`}
            className="w-[70px] shrink-0 leading-tight"
          >
            <div className={`text-[11px] font-extrabold ${isWin ? 'text-[#5383E8]' : 'text-[#E84057]'}`}>
              Xếp hạng Đơn
            </div>
            <div className="text-[10px] text-[#9E9EB1] mt-0.5">{formatTimeAgo(m.game_creation)}</div>
            <div className="w-8 h-[1px] bg-white/15 my-1" />
            <div className={`text-[11px] font-bold ${isWin ? 'text-[#7BA4FF]' : 'text-[#FF8C9B]'}`}>
              {isWin ? 'Thắng' : 'Thua'}
            </div>
            <div className="text-[10px] font-mono-num text-[#C8C8D4]">
              {formatDuration(m.game_duration_minutes)}
            </div>
          </Link>

          {/* Col 2: Champion + 2x2 Spells/Runes + 6 Compact Square Slots */}
          <div className="flex flex-col gap-1.5 shrink-0">
            <div className="flex items-center gap-1.5">
              <Link to={`/matches/${encodeURIComponent(m.match_id)}`} className="relative shrink-0">
                <ChampionIcon
                  champion={m.ddragon_key || m.champion_name}
                  size={44}
                  rounded="rounded-full"
                />
              </Link>
              {/* 2x2 Spells & Runes */}
              <div className="grid grid-cols-2 gap-0.5 shrink-0">
                <img
                  src={getSummonerSpellUrl(spell1, ddragonVersion)}
                  alt={spell1}
                  title="Phép bổ trợ 1"
                  className="w-5 h-5 rounded-[3px] border border-black/40 bg-[#1C1C1F]"
                />
                <span
                  title={`Vị trí: ${formatRoleLabel(m.team_position)}`}
                  className="w-5 h-5 rounded-[3px] bg-[#1C1C1F]/90 border border-white/15 flex items-center justify-center text-[9px] font-extrabold text-[#F4C874]"
                >
                  {m.team_position.slice(0, 1)}
                </span>
                <img
                  src={getSummonerSpellUrl(spell2, ddragonVersion)}
                  alt={spell2}
                  title="Phép bổ trợ 2"
                  className="w-5 h-5 rounded-[3px] border border-black/40 bg-[#1C1C1F]"
                />
                <span
                  title={`Lối chơi: ${formatArchetypeLabel(m.archetype)}`}
                  className="w-5 h-5 rounded-[3px] bg-[#1C1C1F]/90 border border-white/15 flex items-center justify-center text-[9px] font-extrabold text-[#7BA4FF]"
                >
                  {m.sido_grade}
                </span>
              </div>
            </div>

            {/* 6 Compact Square Slots (OP.GG item bar proportions) */}
            <div className="flex items-center gap-0.5">
              {telemetrySlots.map((slot) => (
                <div
                  key={slot.label}
                  title={slot.tip}
                  className={`w-[24px] h-[22px] rounded-[3px] flex flex-col items-center justify-center leading-none font-mono-num border ${
                    isWin
                      ? 'bg-[#1E273B] border-[#384B73]'
                      : 'bg-[#42252B] border-[#6E3B45]'
                  }`}
                >
                  <span className="text-[7px] text-[#9E9EB1]">{slot.label}</span>
                  <span className="text-[9px] font-bold text-white">{slot.val}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Col 3: KDA + KP% + CS/min + Badges */}
          <div className="min-w-[122px] font-mono-num">
            <div className="flex items-center gap-1.5">
              <span className="text-sm font-extrabold text-white">
                {m.kda.toFixed(2)}:1
              </span>
              <span className="text-[10px] text-[#C8C8D4]">KDA</span>
              <MvpAceBadge badge={m.badge} />
            </div>
            <div className="text-[11px] text-[#FF8C9B] font-semibold mt-0.5">
              Tham gia {formatPct(m.kill_participation, 0)}
            </div>
            <div className="text-[10px] text-[#C8C8D4]">
              Lính {csPerMin.toFixed(1)}/p • ST {Math.round(m.damage_per_minute)}/p
            </div>
            <div className="flex flex-wrap items-center gap-1 mt-1">
              <RoleBadge role={m.team_position} />
              <RoleStatusBadge status={m.role_status} />
              {m.is_upset === 1 && (
                <span className="px-1 py-0.5 rounded-[3px] text-[9px] font-bold bg-[#E8A63C] text-[#1C1C1F]">
                  Lật kèo
                </span>
              )}
            </div>
          </div>

          {/* Col 4: SIDO + VIP + Pre-Game */}
          <div className="w-[74px] shrink-0 font-mono-num text-right space-y-0.5">
            <div>
              <SidoGradeBadge grade={m.sido_grade} showScore={false} />
            </div>
            <div className="text-[11px] font-bold text-[#F4C874]">
              VIP {m.vip_score.toFixed(1)}
            </div>
            <div className="text-[10px] text-[#C8C8D4] whitespace-nowrap">
              {formatPct(m.team_pre_game_win_prob, 0)} thắng
            </div>
          </div>

          {/* Col 5: Compact 10-Player Mini Roster (OP.GG right-hand 2x5 columns) */}
          <div className="hidden md:grid grid-cols-2 gap-x-1.5 gap-y-0.5 w-[184px] shrink-0 text-[10px]">
            {roster ? (
              <>
                <div className="space-y-0.5 min-w-0">
                  {roster.blue_team.slice(0, 5).map((p) => {
                    const isMe = p.puuid === profilePuuid;
                    return (
                      <Link
                        key={p.puuid}
                        to={`/players/${encodeURIComponent(p.puuid)}`}
                        className="flex items-center gap-1 min-w-0 hover:underline"
                      >
                        <ChampionIcon
                          champion={p.ddragon_key || p.champion_name}
                          size={14}
                          rounded="rounded-[2px]"
                        />
                        <span
                          className={`truncate ${
                            isMe ? 'text-white font-bold' : 'text-[#C8C8D4]'
                          }`}
                        >
                          {p.display_name}
                        </span>
                      </Link>
                    );
                  })}
                </div>
                <div className="space-y-0.5 min-w-0">
                  {roster.red_team.slice(0, 5).map((p) => {
                    const isMe = p.puuid === profilePuuid;
                    return (
                      <Link
                        key={p.puuid}
                        to={`/players/${encodeURIComponent(p.puuid)}`}
                        className="flex items-center gap-1 min-w-0 hover:underline"
                      >
                        <ChampionIcon
                          champion={p.ddragon_key || p.champion_name}
                          size={14}
                          rounded="rounded-[2px]"
                        />
                        <span
                          className={`truncate ${
                            isMe ? 'text-white font-bold' : 'text-[#C8C8D4]'
                          }`}
                        >
                          {p.display_name}
                        </span>
                      </Link>
                    );
                  })}
                </div>
              </>
            ) : (
              <div className="col-span-2 flex items-center justify-center text-[10px] text-[#9E9EB1]">
                Bấm mở rộng xem 10 người
              </div>
            )}
          </div>
        </div>

        {/* Far-right vertical expand toggle bar (signature OP.GG strip button) */}
        <button
          type="button"
          onClick={onToggleExpand}
          aria-expanded={isExpanded}
          aria-label={isExpanded ? 'Thu gọn chi tiết 10 người' : 'Mở rộng chi tiết 10 người'}
          className={`w-8 shrink-0 flex items-end justify-center pb-2.5 transition-colors border-l ${
            isWin
              ? 'bg-[#2F436E] hover:bg-[#3A5285] border-[#3C5487] text-[#7BA4FF]'
              : 'bg-[#703C47] hover:bg-[#824552] border-[#824552] text-[#FF9AA7]'
          }`}
        >
          <ChevronDown
            className={`w-4 h-4 transition-transform duration-150 ${
              isExpanded ? 'rotate-180' : ''
            }`}
          />
        </button>
      </div>

      {/* Expandable Full 10-Player Table */}
      <MatchTenPlayersTable
        matchId={m.match_id}
        highlightPuuid={profilePuuid}
        isOpen={isExpanded}
      />
    </div>
  );
}

function RoleMasteryBox({
  label,
  color,
  games,
  wr,
}: {
  label: string;
  color: string;
  games: number;
  wr: number | null;
}) {
  return (
    <div className={`rounded-[3px] border px-2 py-1.5 text-center ${color}`}>
      <div className="text-[10px] font-bold">{label}</div>
      <div className="text-sm font-extrabold leading-tight mt-0.5">
        {games > 0 ? formatPct(wr, 0) : '—'}
      </div>
      <div className="text-[10px] opacity-80">{games} trận</div>
    </div>
  );
}
