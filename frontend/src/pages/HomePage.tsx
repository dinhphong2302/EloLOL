import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  Flame,
  Trophy,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { api } from '../lib/api';
import {
  ARCHETYPES,
  ROLES,
  type FeaturedMatchItem,
  type LeaderboardResponse,
} from '../types/api';
import {
  ArchetypeBadge,
  ChampionIcon,
  ErrorBanner,
  LoadingSpinner,
  PlaystyleTag,
  RegionPill,
  RoleBadge,
  SidoGradeBadge,
} from '../components/common/Badges';
import { RankEmblem, resolveRankTier } from '../components/common/RankEmblem';
import { TermTooltip } from '../components/common/TermTooltip';
import {
  formatArchetypeLabel,
  formatDuration,
  formatPct,
  formatRoleLabel,
} from '../lib/ddragon';

const SORT_OPTIONS = [
  { value: 'mmr', label: 'Hạng (LP)' },
  { value: 'sido', label: 'Đóng góp chiến thuật' },
  { value: 'vip', label: 'Điểm phong độ (VIP)' },
  { value: 'winrate', label: 'Tỷ lệ thắng' },
  { value: 'autofill_winrate', label: 'Thắng trái vị trí' },
  { value: 'games', label: 'Số trận' },
];

export function HomePage() {
  const { region, overview, overviewError, openGlossary } = useApp();

  const [role, setRole] = useState<string>('ALL');
  const [archetype, setArchetype] = useState<string>('ALL');
  const [sortBy, setSortBy] = useState<string>('mmr');
  const [minGames, setMinGames] = useState<number>(5);
  const [page, setPage] = useState<number>(1);
  const [leaderboard, setLeaderboard] = useState<LeaderboardResponse | null>(null);
  const [lbLoading, setLbLoading] = useState<boolean>(true);
  const [lbError, setLbError] = useState<string | null>(null);

  const [featuredType, setFeaturedType] = useState<'autofill' | 'upset' | 'sido'>('autofill');
  const [featured, setFeatured] = useState<FeaturedMatchItem[]>([]);
  const [featuredLoading, setFeaturedLoading] = useState<boolean>(true);

  useEffect(() => {
    setPage(1);
  }, [region, role, archetype, sortBy, minGames]);

  useEffect(() => {
    let cancelled = false;
    setLbLoading(true);
    setLbError(null);
    api
      .getLeaderboard({
        region,
        role: role === 'ALL' ? undefined : role,
        archetype: archetype === 'ALL' ? undefined : archetype,
        sort_by: sortBy,
        min_games: minGames,
        page,
        limit: 25,
      })
      .then((res) => {
        if (!cancelled) setLeaderboard(res);
      })
      .catch((err: unknown) => {
        if (!cancelled) setLbError(err instanceof Error ? err.message : 'Không tải được bảng xếp hạng');
      })
      .finally(() => {
        if (!cancelled) setLbLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [region, role, archetype, sortBy, minGames, page]);

  useEffect(() => {
    let cancelled = false;
    setFeaturedLoading(true);
    api
      .getFeaturedMatches({ type: featuredType, region, limit: 6 })
      .then((res) => {
        if (!cancelled) setFeatured(res.items);
      })
      .catch(() => {
        if (!cancelled) setFeatured([]);
      })
      .finally(() => {
        if (!cancelled) setFeaturedLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [featuredType, region]);

  return (
    <div className="space-y-3">
      {/* Compact OP.GG Header Strip + 4 Inline Telemetry Counters */}
      <section className="op-card px-4 py-3 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Trophy className="w-4 h-4 text-[#E8A63C]" />
            <h1 className="text-base font-bold text-white">
              Bảng xếp hạng Cao Thủ – Thách Đấu
            </h1>
            <button
              type="button"
              onClick={() => openGlossary()}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-[3px] bg-[#31313C] hover:bg-[#3C3C4A] text-[11px] font-semibold text-[#7BA4FF] transition"
            >
              <BookOpen className="w-3 h-3" />
              Giải thích chỉ số
            </button>
          </div>
          <p className="text-xs text-[#9E9EB1] mt-0.5">
            Theo dõi thứ hạng, tỷ lệ thắng, <TermTooltip term="sido">đóng góp chiến thuật</TermTooltip> và độ ổn định khi bị <TermTooltip term="autofill">trái vị trí</TermTooltip>.
          </p>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 shrink-0 font-mono-num">
          <StatPill
            label="Số trận"
            value={overview ? overview.total_matches.toLocaleString() : '—'}
            sub={overview ? `Xanh thắng ${formatPct(overview.blue_winrate)}` : ''}
          />
          <StatPill
            label="Người chơi"
            value={overview ? overview.total_players.toLocaleString() : '—'}
            sub={overview ? `${overview.avg_game_duration_minutes.toFixed(1)}p / trận` : ''}
          />
          <StatPill
            label="Trái vị trí"
            value={overview ? `${overview.role_status_distribution.autofill_pct.toFixed(1)}%` : '—'}
            valueClass="text-[#E84057]"
            sub={overview ? `Sở trường ${overview.role_status_distribution.primary_pct.toFixed(0)}%` : ''}
          />
          <StatPill
            label="Lật kèo"
            value={overview ? formatPct(overview.upset_rate) : '—'}
            valueClass="text-[#5383E8]"
            sub="Đội cửa dưới thắng"
          />
        </div>
      </section>

      {overviewError && <ErrorBanner message={overviewError} />}

      {/* Compact Featured Matches Strip */}
      <section className="op-card">
        <div className="px-3 py-2 border-b border-[#31313C] flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-xs font-bold text-[#F2F2F5]">
            <Flame className="w-3.5 h-3.5 text-[#E8A63C]" />
            <span>Trận đấu đáng chú ý</span>
          </div>
          <div className="flex items-center gap-1">
            {(
              [
                { id: 'autofill', label: 'Nhiều trái vị trí' },
                { id: 'upset', label: 'Lật kèo' },
                { id: 'sido', label: 'Đóng góp cao nhất' },
              ] as const
            ).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setFeaturedType(t.id)}
                className={`px-2.5 py-1 rounded-[3px] text-[11px] font-semibold transition ${
                  featuredType === t.id
                    ? 'bg-[#5383E8] text-white'
                    : 'bg-[#1C1C1F] text-[#9E9EB1] hover:text-white border border-[#31313C]'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        {featuredLoading ? (
          <div className="p-2.5 grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="h-[74px] rounded-[3px] bg-[#31313C]/50 animate-pulse" />
            ))}
          </div>
        ) : (
          <div className="p-2.5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-2">
            {featured.map((m) => {
              const blueWin = m.blue_win === 1;
              return (
                <Link
                  key={m.match_id}
                  to={`/matches/${encodeURIComponent(m.match_id)}`}
                  className={`rounded-[3px] border-l-4 border px-2.5 py-2 block transition-colors ${
                    blueWin
                      ? 'bg-[#28344E] border-[#33466E] border-l-[#5383E8] hover:bg-[#2F3E5E]'
                      : 'bg-[#59343B] border-[#73414B] border-l-[#E84057] hover:bg-[#663C44]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-1 text-[11px] mb-1">
                    <span className={`font-bold ${blueWin ? 'text-[#7BA4FF]' : 'text-[#FF8C9B]'}`}>
                      {blueWin ? 'Xanh thắng' : 'Đỏ thắng'}
                    </span>
                    <span className="font-mono-num text-[#C8C8D4] text-[10px]">
                      {formatDuration(m.game_duration_minutes)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-1 text-[10px] font-mono-num text-[#E4E4EB] mb-1.5">
                    <span className="truncate">{m.match_id}</span>
                    <span className="shrink-0 font-bold text-[#FFD1D7]">
                      {m.total_autofill_count} trái lane
                    </span>
                  </div>
                  <div className="h-1 rounded-sm bg-[#E84057] overflow-hidden mb-1">
                    <div
                      className="h-full bg-[#5383E8]"
                      style={{ width: `${Math.round(m.blue_win_prob_cosine * 100)}%` }}
                    />
                  </div>
                  <div className="flex items-center justify-between text-[10px] font-mono-num text-[#C8C8D4]">
                    <span>Xanh {formatPct(m.blue_win_prob_cosine, 0)}</span>
                    {m.is_upset === 1 ? (
                      <span className="text-[#F4C874] font-bold">Lật kèo</span>
                    ) : (
                      <RegionPill region={m.region} />
                    )}
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </section>

      {/* OP.GG Dense Leaderboard Table */}
      <section className="op-card overflow-hidden">
        {/* Compact Filter Bar */}
        <div className="px-3 py-2.5 border-b border-[#31313C] flex flex-wrap items-center justify-between gap-2 bg-[#222229]">
          <div className="flex flex-wrap items-center gap-1">
            {['ALL', ...ROLES].map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setRole(r)}
                className={`px-2.5 py-1 rounded-[3px] text-xs font-bold transition ${
                  role === r
                    ? 'bg-[#5383E8] text-white'
                    : 'bg-[#282830] text-[#9E9EB1] border border-[#31313C] hover:text-white'
                }`}
              >
                {r === 'ALL' ? 'Tất cả' : formatRoleLabel(r)}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              value={archetype}
              onChange={(e) => setArchetype(e.target.value)}
              className="bg-[#1C1C1F] border border-[#31313C] rounded-[3px] px-2 py-1 text-xs text-[#F2F2F5] focus:outline-none focus:border-[#5383E8]"
            >
              <option value="ALL">Tất cả 8 lối chơi</option>
              {ARCHETYPES.map((a) => (
                <option key={a} value={a}>
                  {formatArchetypeLabel(a)}
                </option>
              ))}
            </select>

            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="bg-[#1C1C1F] border border-[#31313C] rounded-[3px] px-2 py-1 text-xs text-[#F2F2F5] focus:outline-none focus:border-[#5383E8]"
            >
              {SORT_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  Sắp xếp: {o.label}
                </option>
              ))}
            </select>

            <div className="flex items-center gap-1">
              {[5, 10, 20].map((mg) => (
                <button
                  key={mg}
                  type="button"
                  onClick={() => setMinGames(mg)}
                  className={`px-2 py-1 rounded-[3px] text-[11px] font-mono-num font-bold border transition ${
                    minGames === mg
                      ? 'bg-[#28344E] text-[#7BA4FF] border-[#5383E8]'
                      : 'bg-[#1C1C1F] text-[#9E9EB1] border-[#31313C] hover:text-white'
                  }`}
                >
                  ≥{mg} trận
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Table */}
        {lbError ? (
          <div className="p-4">
            <ErrorBanner message={lbError} />
          </div>
        ) : lbLoading ? (
          <LoadingSpinner label="Đang tải bảng xếp hạng..." />
        ) : leaderboard && leaderboard.items.length === 0 ? (
          <div className="py-12 text-center text-[#9E9EB1] text-xs flex flex-col items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-[#E8A63C]" />
            <span>Không có người chơi nào khớp bộ lọc đã chọn.</span>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#31313C] text-[11px] font-semibold text-[#9E9EB1] bg-[#222229]">
                  <th className="py-2 px-3 w-12 text-center">#</th>
                  <th className="py-2 px-3">Người chơi</th>
                  <th className="py-2 px-3">Bậc hạng</th>
                  <th className="py-2 px-3">
                    <TermTooltip term="archetype">Vị trí / Lối chơi</TermTooltip>
                  </th>
                  <th className="py-2 px-3 w-36">Tỷ lệ thắng</th>
                  <th className="py-2 px-3 text-center">
                    <TermTooltip term="sido">Đóng góp</TermTooltip>
                  </th>
                  <th className="py-2 px-3 text-right">
                    <TermTooltip term="vip_score">VIP</TermTooltip>
                  </th>
                  <th className="py-2 px-3 text-right whitespace-nowrap">
                    <TermTooltip term="autofill">Trái vị trí</TermTooltip>
                  </th>
                  <th className="py-2 px-3 whitespace-nowrap">Tướng tủ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#31313C] text-xs">
                {leaderboard?.items.map((p) => {
                  const tier = resolveRankTier(p.rank_info, p.latest_base_mmr, p.rank);
                  const winPct = Math.round(p.winrate * 100);
                  return (
                    <tr
                      key={p.puuid}
                      className="hover:bg-[#31313C]/70 transition-colors"
                    >
                      <td className="py-2 px-3 text-center font-mono-num font-bold text-[#9E9EB1]">
                        {p.rank <= 3 ? (
                          <span
                            className={`inline-flex items-center justify-center w-5 h-5 rounded-[3px] text-[11px] font-extrabold ${
                              p.rank === 1
                                ? 'bg-[#E8A63C] text-[#1C1C1F]'
                                : p.rank === 2
                                ? 'bg-[#B4B4C2] text-[#1C1C1F]'
                                : 'bg-[#B8734B] text-white'
                            }`}
                          >
                            {p.rank}
                          </span>
                        ) : (
                          p.rank
                        )}
                      </td>

                      <td className="py-2 px-3">
                        <Link
                          to={`/players/${encodeURIComponent(p.puuid)}`}
                          className="group block"
                        >
                          <div className="flex items-center gap-1.5">
                            <span className="font-bold text-[#F2F2F5] group-hover:text-[#5383E8] transition-colors">
                              {p.display_name}
                            </span>
                            <RegionPill region={p.region} />
                          </div>
                          {p.tags.length > 0 && (
                            <div className="flex flex-wrap gap-1 mt-0.5">
                              {p.tags.slice(0, 2).map((tag) => (
                                <PlaystyleTag key={tag} tag={tag} />
                              ))}
                            </div>
                          )}
                        </Link>
                      </td>

                      <td className="py-2 px-3 whitespace-nowrap">
                        <div className="flex items-center gap-1.5">
                          <RankEmblem
                            tierKey={tier.tierKey}
                            emblemUrl={tier.miniEmblemUrl}
                            variant="mini"
                            size={24}
                          />
                          <div>
                            <div className="text-[11px] font-bold" style={{ color: tier.color }}>
                              {tier.label}
                            </div>
                            <div className="text-[10px] font-mono-num text-[#9E9EB1]">
                              {tier.lp.toLocaleString()} LP
                            </div>
                          </div>
                        </div>
                      </td>

                      <td className="py-2 px-3">
                        <div className="flex items-center gap-1">
                          <RoleBadge role={p.current_main_role} />
                          <ArchetypeBadge archetype={p.current_main_archetype} />
                        </div>
                      </td>

                      <td className="py-2 px-3 font-mono-num">
                        <div className="flex items-center gap-2">
                          <div className="flex-1 h-4 rounded-[3px] bg-[#E84057] overflow-hidden flex text-[10px] font-bold text-white leading-4">
                            <div
                              className="bg-[#5383E8] px-1 truncate"
                              style={{ width: `${Math.max(12, Math.min(88, winPct))}%` }}
                            >
                              {p.wins}T
                            </div>
                            <div className="flex-1 text-right px-1 truncate">
                              {p.losses}B
                            </div>
                          </div>
                          <span
                            className={`w-9 text-right text-[11px] font-bold ${
                              p.winrate >= 0.55
                                ? 'text-[#5383E8]'
                                : p.winrate < 0.48
                                ? 'text-[#E84057]'
                                : 'text-[#C8C8D4]'
                            }`}
                          >
                            {winPct}%
                          </span>
                        </div>
                      </td>

                      <td className="py-2 px-3 text-center">
                        <SidoGradeBadge grade={p.sido_grade} showScore={false} />
                      </td>

                      <td className="py-2 px-3 text-right font-mono-num font-bold text-[#E8A63C]">
                        {p.avg_vip_score.toFixed(1)}
                      </td>

                      <td className="py-2 px-3 text-right font-mono-num">
                        {p.autofill_games > 0 ? (
                          <div>
                            <span
                              className={`font-bold ${
                                (p.autofill_winrate ?? 0) >= 0.5
                                  ? 'text-[#00BBA3]'
                                  : 'text-[#E84057]'
                              }`}
                            >
                              {formatPct(p.autofill_winrate, 0)}
                            </span>
                            <span className="text-[#7B7A8E] ml-1 text-[10px]">
                              ({p.autofill_games})
                            </span>
                          </div>
                        ) : (
                          <span className="text-[#7B7A8E]">—</span>
                        )}
                      </td>

                      <td className="py-2 px-3">
                        <div className="flex items-center gap-1">
                          {p.top_champions.slice(0, 3).map((c) => (
                            <div
                              key={c.champion_name}
                              title={`${c.champion_name} — ${c.games} trận (${formatPct(c.winrate)} thắng)`}
                            >
                              <ChampionIcon
                                champion={c.ddragon_key || c.champion_name}
                                size={26}
                                rounded="rounded-full"
                              />
                            </div>
                          ))}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Compact Pagination */}
        {leaderboard && leaderboard.total_pages > 1 && (
          <div className="px-3 py-2 border-t border-[#31313C] bg-[#222229] flex items-center justify-between text-xs text-[#9E9EB1]">
            <span className="font-mono-num">
              Trang {leaderboard.page} / {leaderboard.total_pages} ({leaderboard.total.toLocaleString()} người chơi)
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="flex items-center gap-1 px-2.5 py-1 rounded-[3px] bg-[#282830] border border-[#31313C] text-[#F2F2F5] disabled:opacity-40 hover:border-[#5383E8]"
              >
                <ChevronLeft className="w-3.5 h-3.5" /> Trước
              </button>
              <button
                type="button"
                disabled={page >= leaderboard.total_pages}
                onClick={() => setPage((p) => Math.min(leaderboard.total_pages, p + 1))}
                className="flex items-center gap-1 px-2.5 py-1 rounded-[3px] bg-[#282830] border border-[#31313C] text-[#F2F2F5] disabled:opacity-40 hover:border-[#5383E8]"
              >
                Sau <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

function StatPill({
  label,
  value,
  sub,
  valueClass = 'text-white',
}: {
  label: string;
  value: string;
  sub: string;
  valueClass?: string;
}) {
  return (
    <div className="bg-[#1C1C1F] border border-[#31313C] rounded-[3px] px-2.5 py-1.5 min-w-[104px]">
      <div className="text-[10px] text-[#7B7A8E] font-medium">{label}</div>
      <div className={`text-sm font-extrabold leading-tight ${valueClass}`}>{value}</div>
      {sub && <div className="text-[10px] text-[#9E9EB1] truncate">{sub}</div>}
    </div>
  );
}
