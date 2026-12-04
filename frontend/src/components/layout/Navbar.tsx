import React, { useEffect, useRef, useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  BookOpen,
  Cpu,
  Search,
  Swords,
  Trophy,
  X,
} from 'lucide-react';
import { useApp, type GlobalRegion } from '../../context/AppContext';
import { api } from '../../lib/api';
import type { SearchResponse } from '../../types/api';
import { ChampionIcon, RegionPill, RoleBadge } from '../common/Badges';
import { formatArchetypeLabel, formatPct } from '../../lib/ddragon';

const NAV_ITEMS = [
  { to: '/', label: 'Bảng xếp hạng', icon: Trophy, end: true },
  { to: '/simulator', label: 'Dự đoán & Đổi lane', icon: Cpu, end: false },
  { to: '/champions', label: 'Xếp hạng Tướng', icon: Swords, end: false },
];

const REGIONS: { value: GlobalRegion; label: string; tip: string }[] = [
  { value: 'pooled', label: 'Tất cả', tip: 'Gộp VN2 & NA1' },
  { value: 'vn2', label: 'VN2', tip: 'Máy chủ Việt Nam' },
  { value: 'na1', label: 'NA1', tip: 'Máy chủ Bắc Mỹ' },
];

export function Navbar() {
  const { region, setRegion, openGlossary } = useApp();
  const navigate = useNavigate();

  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [open, setOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const wrapperRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onClickOutside = (e: MouseEvent) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onClickOutside);
    return () => document.removeEventListener('mousedown', onClickOutside);
  }, []);

  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed) {
      setResults(null);
      setSearching(false);
      return;
    }
    const timer = window.setTimeout(() => {
      setSearching(true);
      api
        .search(trimmed, 6)
        .then((res) => {
          setResults(res);
          setOpen(true);
        })
        .catch(() => {
          setResults(null);
        })
        .finally(() => setSearching(false));
    }, 200);

    return () => window.clearTimeout(timer);
  }, [query]);

  const handleSelectPath = (path: string) => {
    setOpen(false);
    setQuery('');
    navigate(path);
  };

  const hasResults =
    results &&
    (results.players.length > 0 || results.matches.length > 0 || results.champions.length > 0);

  return (
    <header className="sticky top-0 z-50 bg-[#282830] border-b border-[#31313C]">
      {/* Top OP.GG Brand & Utility Strip */}
      <div className="bg-[#5383E8] text-white">
        <div className="max-w-[1280px] mx-auto px-3 sm:px-4 h-11 flex items-center justify-between gap-3">
          <Link to="/" className="flex items-center gap-2 shrink-0">
            <span className="font-black tracking-tight text-lg leading-none">OP.GG</span>
            <span className="px-1.5 py-0.5 text-[10px] font-extrabold rounded-[3px] bg-[#1C1C1F]/25 text-white border border-white/25 leading-none">
              VIP
            </span>
          </Link>

          {/* Compact Search Bar */}
          <div ref={wrapperRef} className="relative flex-1 max-w-[440px]">
            <div className="flex items-center gap-2 bg-[#1C1C1F] border border-[#1C1C1F] focus-within:border-white/50 rounded px-2.5 h-8 transition-colors">
              <Search className="w-3.5 h-3.5 text-[#9E9EB1] shrink-0" />
              <input
                type="text"
                value={query}
                onFocus={() => query.trim() && setOpen(true)}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Tìm tên người chơi (vd: Jordi#2302), tướng, mã trận..."
                className="w-full bg-transparent text-xs text-[#F2F2F5] placeholder:text-[#7B7A8E] focus:outline-none"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => {
                    setQuery('');
                    setResults(null);
                    setOpen(false);
                  }}
                  className="text-[#9E9EB1] hover:text-white"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            {open && query.trim().length > 0 && (
              <div className="absolute left-0 right-0 mt-1 bg-[#282830] rounded border border-[#424254] overflow-hidden z-50 shadow-2xl text-[#F2F2F5]">
                {searching && (
                  <div className="px-3 py-2.5 text-xs text-[#9E9EB1]">
                    Đang tìm kiếm...
                  </div>
                )}

                {!searching && !hasResults && (
                  <div className="px-3 py-3 text-xs text-[#9E9EB1] space-y-1.5">
                    <div>Không tìm thấy kết quả cho "{query}".</div>
                    {results?.notice && (
                      <div className="p-2 rounded bg-[#3A3222] border border-[#5C4E32] text-[#E8A63C] text-[11px]">
                        {results.notice}
                      </div>
                    )}
                  </div>
                )}

                {!searching && results && hasResults && (
                  <div className="max-h-[400px] overflow-y-auto divide-y divide-[#31313C]">
                    {results.players.length > 0 && (
                      <div className="p-1.5">
                        <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[#7B7A8E]">
                          Người chơi
                        </div>
                        {results.players.map((p) => (
                          <button
                            key={p.puuid}
                            type="button"
                            onClick={() => handleSelectPath(`/players/${encodeURIComponent(p.puuid)}`)}
                            className="w-full flex items-center justify-between gap-2 px-2 py-1.5 rounded hover:bg-[#31313C] text-left"
                          >
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5">
                                <span className="text-xs font-bold text-white truncate">
                                  {p.display_name}
                                </span>
                                <RegionPill region={p.region} />
                              </div>
                              <div className="flex items-center gap-1.5 mt-0.5 text-[11px] text-[#9E9EB1] font-mono-num">
                                <RoleBadge role={p.current_main_role} />
                                <span>{p.total_games} trận</span>
                              </div>
                            </div>
                            <div className="text-right font-mono-num shrink-0">
                              <div className="text-xs font-bold text-[#5383E8]">
                                {formatPct(p.winrate)}
                              </div>
                              <div className="text-[10px] text-[#9E9EB1]">
                                {formatArchetypeLabel(p.current_main_archetype)}
                              </div>
                            </div>
                          </button>
                        ))}
                      </div>
                    )}

                    {results.matches.length > 0 && (
                      <div className="p-1.5">
                        <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[#7B7A8E]">
                          Trận đấu
                        </div>
                        {results.matches.map((m) => (
                          <button
                            key={m.match_id}
                            type="button"
                            onClick={() => handleSelectPath(`/matches/${encodeURIComponent(m.match_id)}`)}
                            className="w-full flex items-center justify-between gap-2 px-2 py-1.5 rounded hover:bg-[#31313C] text-left"
                          >
                            <div className="flex items-center gap-1.5 min-w-0">
                              <RegionPill region={m.region} />
                              <span className="text-xs font-mono-num text-[#E4E4EB] truncate">
                                {m.match_id}
                              </span>
                            </div>
                            <div className="flex items-center gap-2 text-[11px] font-mono-num shrink-0">
                              <span className="text-[#E84057]">
                                {m.blue_autofill_count + m.red_autofill_count} trái lane
                              </span>
                              <span className={m.blue_win ? 'text-[#5383E8] font-bold' : 'text-[#E84057] font-bold'}>
                                {m.blue_win ? 'XANH' : 'ĐỎ'}
                              </span>
                            </div>
                          </button>
                        ))}
                      </div>
                    )}

                    {results.champions.length > 0 && (
                      <div className="p-1.5">
                        <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[#7B7A8E]">
                          Tướng
                        </div>
                        {results.champions.map((c) => (
                          <button
                            key={`${c.champion_name}-${c.primary_role}`}
                            type="button"
                            onClick={() =>
                              handleSelectPath(
                                `/champions?role=${encodeURIComponent(c.primary_role)}&q=${encodeURIComponent(c.champion_name)}`
                              )
                            }
                            className="w-full flex items-center justify-between gap-2 px-2 py-1.5 rounded hover:bg-[#31313C] text-left"
                          >
                            <div className="flex items-center gap-2">
                              <ChampionIcon champion={c.ddragon_key || c.champion_name} size={24} />
                              <div>
                                <div className="text-xs font-semibold text-white">
                                  {c.champion_name}
                                </div>
                                <div className="text-[10px] text-[#9E9EB1]">
                                  {formatArchetypeLabel(c.archetype)}
                                </div>
                              </div>
                            </div>
                            <div className="text-right font-mono-num text-xs">
                              <div className="text-[#00BBA3] font-bold">{formatPct(c.winrate)}</div>
                              <div className="text-[10px] text-[#9E9EB1]">{c.games} trận</div>
                            </div>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Right Controls: Region + Glossary */}
          <div className="flex items-center gap-2 shrink-0">
            <div className="flex items-center bg-[#1C1C1F]/30 rounded p-0.5 border border-white/15">
              {REGIONS.map((r) => {
                const active = region === r.value;
                return (
                  <button
                    key={r.value}
                    type="button"
                    title={r.tip}
                    onClick={() => setRegion(r.value)}
                    className={`px-2 py-0.5 rounded-[3px] text-[11px] font-bold whitespace-nowrap transition-colors ${
                      active
                        ? 'bg-white text-[#1C1C1F]'
                        : 'text-white/80 hover:text-white'
                    }`}
                  >
                    {r.label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={() => openGlossary()}
              title="Mở Từ điển giải thích chỉ số"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#1C1C1F]/35 hover:bg-[#1C1C1F]/55 border border-white/20 text-white text-[11px] font-bold whitespace-nowrap transition"
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Thuật ngữ</span>
            </button>
          </div>
        </div>
      </div>

      {/* Secondary OP.GG Navigation Tabs Bar */}
      <div className="bg-[#282830]">
        <nav className="max-w-[1280px] mx-auto px-3 sm:px-4 flex items-center gap-1 overflow-x-auto">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-1.5 px-3 py-2.5 text-xs font-bold whitespace-nowrap border-b-2 transition-colors ${
                  isActive
                    ? 'border-[#5383E8] text-white'
                    : 'border-transparent text-[#9E9EB1] hover:text-white'
                }`
              }
            >
              <Icon className="w-3.5 h-3.5 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </div>
    </header>
  );
}
