import React, { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Search, ShieldCheck, Swords } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { api } from '../lib/api';
import { ARCHETYPES, ROLES, type ChampionsResponse } from '../types/api';
import {
  ArchetypeBadge,
  ChampionIcon,
  ErrorBanner,
  LoadingSpinner,
  RoleBadge,
  SidoGradeBadge,
  TierBadge,
} from '../components/common/Badges';
import { TermTooltip } from '../components/common/TermTooltip';
import {
  formatArchetypeLabel,
  formatPct,
  formatRoleLabel,
} from '../lib/ddragon';

export function ChampionsPage() {
  const { region } = useApp();
  const [searchParams] = useSearchParams();

  const [role, setRole] = useState<string>(searchParams.get('role') || 'ALL');
  const [archetype, setArchetype] = useState<string>('ALL');
  const [autofillOnly, setAutofillOnly] = useState<boolean>(false);
  const [minGames, setMinGames] = useState<number>(10);
  const [searchText, setSearchText] = useState<string>(searchParams.get('q') || '');

  const [data, setData] = useState<ChampionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getChampions({
        region,
        role: role === 'ALL' ? undefined : role,
        archetype: archetype === 'ALL' ? undefined : archetype,
        autofill_only: autofillOnly,
        min_games: autofillOnly ? Math.min(minGames, 5) : minGames,
      })
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load champions');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [region, role, archetype, autofillOnly, minGames]);

  const filteredChampions = useMemo(() => {
    if (!data) return [];
    const q = searchText.trim().toLowerCase();
    if (!q) return data.champions;
    return data.champions.filter((c) => c.champion_name.toLowerCase().includes(q));
  }, [data, searchText]);

  return (
    <div className="space-y-3">
      {/* Header */}
      <section className="glass-card rounded p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-[#5383E8] text-xs font-bold uppercase tracking-wider mb-1">
            <Swords className="w-4 h-4" />
            <span>XẾP HẠNG SỨC MẠNH TƯỚNG</span>
          </div>
          <h1 className="text-2xl font-extrabold text-white">
            Bảng xếp hạng Tướng &amp; Tướng dễ chơi khi Trái vị trí
          </h1>
          <p className="text-xs text-slate-300 mt-1">
            Xem tướng mạnh theo 5 vị trí, 8 <TermTooltip term="archetype">lối chơi</TermTooltip>, và bật lọc{' '}
            <strong>An toàn khi trái vị trí</strong> để chọn tướng dễ đánh khi bị{' '}
            <TermTooltip term="autofill">Autofill</TermTooltip>.
          </p>
        </div>

        {/* Autofill-Safe VIP Toggle */}
        <button
          type="button"
          onClick={() => setAutofillOnly((v) => !v)}
          className={`inline-flex items-center gap-2 px-4 py-2.5 rounded font-bold text-sm border transition shrink-0 ${
            autofillOnly
              ? 'bg-[#00BBA3]/20 text-[#00BBA3] border-[#00BBA3]/50 '
              : 'bg-[#1C1C1F] text-slate-200 border-[#31313C] hover:border-[#00BBA3]/40'
          }`}
        >
          <ShieldCheck className="w-4 h-4" />
          <span>{autofillOnly ? 'Lọc Tướng an toàn trái vị trí: BẬT' : 'Bật lọc Tướng an toàn trái vị trí'}</span>
        </button>
      </section>

      {/* Tier List Table */}
      <section className="glass-card rounded overflow-hidden">
        <div className="p-4 sm:p-5 border-b border-[#31313C] space-y-3">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1 bg-[#1C1C1F] p-1 rounded border border-[#31313C]">
              {['ALL', ...ROLES].map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => setRole(r)}
                  className={`px-2.5 py-1 rounded-md text-xs font-bold transition ${
                    role === r ? 'bg-[#5383E8] text-white' : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {r === 'ALL' ? 'Tất cả' : formatRoleLabel(r)}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <select
                value={archetype}
                onChange={(e) => setArchetype(e.target.value)}
                className="bg-[#1C1C1F] border border-[#31313C] rounded px-2.5 py-1.5 text-xs text-slate-200"
              >
                <option value="ALL">Tất cả 8 lối chơi</option>
                {ARCHETYPES.map((a) => (
                  <option key={a} value={a}>
                    {formatArchetypeLabel(a)}
                  </option>
                ))}
              </select>

              <select
                value={minGames}
                onChange={(e) => setMinGames(Number(e.target.value))}
                className="bg-[#1C1C1F] border border-[#31313C] rounded px-2.5 py-1.5 text-xs text-slate-200 font-mono-num"
              >
                <option value={5}>Tối thiểu 5 trận</option>
                <option value={10}>Tối thiểu 10 trận</option>
                <option value={25}>Tối thiểu 25 trận</option>
                <option value={50}>Tối thiểu 50 trận</option>
              </select>

              <div className="flex items-center gap-1.5 bg-[#1C1C1F] border border-[#31313C] rounded px-2.5 py-1.5">
                <Search className="w-3.5 h-3.5 text-slate-400" />
                <input
                  type="text"
                  value={searchText}
                  onChange={(e) => setSearchText(e.target.value)}
                  placeholder="Tìm tên tướng..."
                  className="bg-transparent text-xs text-white placeholder:text-slate-500 focus:outline-none w-32"
                />
              </div>
            </div>
          </div>
        </div>

        {error ? (
          <div className="p-5">
            <ErrorBanner message={error} />
          </div>
        ) : loading ? (
          <LoadingSpinner label="Đang tải bảng xếp hạng tướng..." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#31313C] text-[11px] font-bold uppercase tracking-wider text-slate-400 bg-[#1C1C1F]/60">
                  <th className="py-3 px-4 w-16">Hạng</th>
                  <th className="py-3 px-4">Tướng</th>
                  <th className="py-3 px-4">
                    <TermTooltip term="archetype">Vị trí &amp; Lối chơi</TermTooltip>
                  </th>
                  <th className="py-3 px-4">Tỷ lệ thắng</th>
                  <th className="py-3 px-4">Tỷ lệ chọn</th>
                  <th className="py-3 px-4">KDA / ST mỗi phút</th>
                  <th className="py-3 px-4">
                    <TermTooltip term="sido">Đóng góp</TermTooltip>
                  </th>
                  <th className="py-3 px-4">
                    <TermTooltip term="vip_score">Điểm VIP</TermTooltip>
                  </th>
                  <th className="py-3 px-4">
                    <TermTooltip term="autofill">Thắng trái vị trí</TermTooltip>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#31313C] text-xs">
                {filteredChampions.map((c) => (
                  <tr
                    key={`${c.champion_name}-${c.team_position}`}
                    className="hover:bg-white/[0.03] transition-colors"
                  >
                    <td className="py-3 px-4">
                      <TierBadge tier={c.tier} />
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2.5">
                        <ChampionIcon champion={c.ddragon_key || c.champion_name} size={34} />
                        <div>
                          <div className="font-bold text-white text-sm">{c.champion_name}</div>
                          <div className="text-[10px] font-mono-num text-slate-400">
                            {c.games} trận
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-1.5">
                        <RoleBadge role={c.team_position} />
                        <ArchetypeBadge archetype={c.archetype} />
                      </div>
                    </td>
                    <td className="py-3 px-4 font-mono-num">
                      <span
                        className={`font-bold ${
                          c.winrate >= 0.52
                            ? 'text-[#00BBA3]'
                            : c.winrate < 0.48
                            ? 'text-[#E84057]'
                            : 'text-slate-200'
                        }`}
                      >
                        {formatPct(c.winrate)}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono-num text-slate-300">
                      {formatPct(c.pick_rate)}
                    </td>
                    <td className="py-3 px-4 font-mono-num text-slate-300">
                      <div>{c.avg_kda.toFixed(2)} KDA</div>
                      <div className="text-[10px] text-slate-400">{c.avg_dpm.toFixed(0)} ST/phút</div>
                    </td>
                    <td className="py-3 px-4">
                      <SidoGradeBadge grade={c.sido_grade} showScore={false} />
                    </td>
                    <td className="py-3 px-4 font-mono-num font-bold text-[#E8A63C]">
                      {c.avg_vip_score.toFixed(1)}
                    </td>
                    <td className="py-3 px-4 font-mono-num">
                      {c.autofill_games > 0 && c.autofill_winrate !== null ? (
                        <div>
                          <span
                            className={`font-bold ${
                              c.autofill_winrate >= 0.5 ? 'text-[#00BBA3]' : 'text-[#E84057]'
                            }`}
                          >
                            {formatPct(c.autofill_winrate)}
                          </span>
                          <span className="text-slate-500 ml-1">({c.autofill_games} trận)</span>
                        </div>
                      ) : (
                        <span className="text-slate-500">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
