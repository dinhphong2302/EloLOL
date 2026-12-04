import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Dices,
  Radio,
  RotateCcw,
  Search,
  ShieldAlert,
  Sparkles,
  Wand2,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { api } from '../lib/api';
import {
  ARCHETYPES,
  ROLES,
  type LobbyPlayerInput,
  type RoleCode,
  type RoleStatus,
  type RoleSwapOptimizeResponse,
  type SearchPlayerItem,
  type SimulatorPredictResponse,
} from '../types/api';
import { EChartBox } from '../components/common/EChartBox';
import { TermTooltip } from '../components/common/TermTooltip';
import {
  ErrorBanner,
  RoleBadge,
  RoleStatusBadge,
} from '../components/common/Badges';
import {
  formatArchetypeLabel,
  formatPct,
  formatRoleLabel,
} from '../lib/ddragon';

function createDefaultBlue(): LobbyPlayerInput[] {
  return [
    { name: 'Đường trên (Xanh)', base_mmr: 3.1, main_archetype: 'TOP_FIGHTER', assigned_role: 'TOP', role_status: 'PRIMARY' },
    { name: 'Đi rừng (Trái lane)', base_mmr: 2.5, main_archetype: 'MID_CARRY', assigned_role: 'JUNGLE', role_status: 'AUTOFILL' },
    { name: 'Đường giữa (Xanh)', base_mmr: 2.9, main_archetype: 'MID_ROAM', assigned_role: 'MIDDLE', role_status: 'PRIMARY' },
    { name: 'Xạ thủ (Xanh)', base_mmr: 2.7, main_archetype: 'BOTTOM', assigned_role: 'BOTTOM', role_status: 'PRIMARY' },
    { name: 'Hỗ trợ (Xanh)', base_mmr: 2.3, main_archetype: 'UTILITY', assigned_role: 'UTILITY', role_status: 'PRIMARY' },
  ];
}

function createDefaultRed(): LobbyPlayerInput[] {
  return [
    { name: 'Đường trên (Đỏ)', base_mmr: 2.8, main_archetype: 'TOP_TANK', assigned_role: 'TOP', role_status: 'PRIMARY' },
    { name: 'Đi rừng (Đỏ)', base_mmr: 2.9, main_archetype: 'JUNGLE_CARRY', assigned_role: 'JUNGLE', role_status: 'PRIMARY' },
    { name: 'Đường giữa (Đỏ)', base_mmr: 2.6, main_archetype: 'MID_CARRY', assigned_role: 'MIDDLE', role_status: 'PRIMARY' },
    { name: 'Xạ thủ (Đỏ)', base_mmr: 2.7, main_archetype: 'BOTTOM', assigned_role: 'BOTTOM', role_status: 'PRIMARY' },
    { name: 'Hỗ trợ (Đỏ)', base_mmr: 2.4, main_archetype: 'UTILITY', assigned_role: 'UTILITY', role_status: 'PRIMARY' },
  ];
}

function formatRiskBadge(level: string): { label: string; style: string } {
  const up = level.toUpperCase();
  if (up.includes('HIGH') || up.includes('DODGE')) {
    return {
      label: 'NÊN NÉ TRẬN',
      style: 'bg-[#E84057]/20 text-[#E84057] border-[#E84057]/45',
    };
  }
  if (up.includes('CAUTION') || up.includes('SKEW') || up.includes('MODERATE')) {
    return {
      label: 'CẨN TRỌNG',
      style: 'bg-[#F59E0B]/20 text-[#F59E0B] border-[#F59E0B]/45',
    };
  }
  return {
    label: 'AN TOÀN',
    style: 'bg-[#00BBA3]/20 text-[#00BBA3] border-[#00BBA3]/45',
  };
}

function buildVietnameseAdvice(prediction: SimulatorPredictResponse): string {
  const activeImpacts = prediction.player_impacts
    .filter((i) => Math.abs(i.win_prob_delta_pct) >= 0.3)
    .sort((a, b) => a.win_prob_delta_pct - b.win_prob_delta_pct);

  if (activeImpacts.length === 0) {
    return 'Đội hình hai bên đều đánh đúng sở trường. Bạn có thể tự tin vào trận mà không lo bất lợi vị trí.';
  }

  const worst = activeImpacts[0];
  const teamLabel = worst.team_id === 100 ? 'Đội Xanh' : 'Đội Đỏ';
  const dropPct = Math.abs(worst.win_prob_delta_pct).toFixed(1);
  const fromStyle = formatArchetypeLabel(worst.main_archetype);
  const toRole = formatRoleLabel(worst.assigned_role);

  return `${teamLabel} đang giảm khoảng ${dropPct}% tỷ lệ thắng do người chơi ${fromStyle} bị xếp đánh ${toRole}. Hãy bấm "Tối ưu đổi vị trí (AI)" để thử đổi chỗ với đồng đội trước khi quyết định né trận.`;
}

function mmrToStrength100(mmr: number): number {
  return Math.round(Math.min(100, Math.max(10, ((mmr + 1.0) / 8.5) * 90 + 10)));
}

export function SimulatorPage() {
  const { region } = useApp();
  const [autofillOnly, setAutofillOnly] = useState<boolean>(true);
  const [blue, setBlue] = useState<LobbyPlayerInput[]>(createDefaultBlue);
  const [red, setRed] = useState<LobbyPlayerInput[]>(createDefaultRed);
  const [loadedMatchId, setLoadedMatchId] = useState<string | null>(null);

  const [prediction, setPrediction] = useState<SimulatorPredictResponse | null>(null);
  const [predicting, setPredicting] = useState<boolean>(false);
  const [predictError, setPredictError] = useState<string | null>(null);

  const [blueOpt, setBlueOpt] = useState<RoleSwapOptimizeResponse | null>(null);
  const [redOpt, setRedOpt] = useState<RoleSwapOptimizeResponse | null>(null);
  const [optLoading, setOptLoading] = useState<'blue' | 'red' | null>(null);
  const [randomLoading, setRandomLoading] = useState<boolean>(false);

  // Live Game (Riot Spectator-v5) import state
  const [liveRegion, setLiveRegion] = useState<'vn2' | 'na1'>(region === 'na1' ? 'na1' : 'vn2');
  const [liveQuery, setLiveQuery] = useState<string>('');
  const [liveLoading, setLiveLoading] = useState<boolean>(false);
  const [liveBanner, setLiveBanner] = useState<{
    source: string;
    gameId: string;
    matchedDb: number;
    notice: string | null;
  } | null>(null);

  useEffect(() => {
    if (region === 'vn2' || region === 'na1') {
      setLiveRegion(region);
    }
  }, [region]);

  // Real-time predict on any state change
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setPredicting(true);
      setPredictError(null);
      api
        .predictLobby({
          region,
          granularity: '8x5',
          autofill_only: autofillOnly,
          blue,
          red,
        })
        .then((res) => setPrediction(res))
        .catch((err: unknown) =>
          setPredictError(err instanceof Error ? err.message : 'Không thể tính toán dự đoán')
        )
        .finally(() => setPredicting(false));
    }, 120);

    return () => window.clearTimeout(timer);
  }, [region, autofillOnly, blue, red]);

  const handleLoadRandomMatch = async () => {
    setRandomLoading(true);
    setBlueOpt(null);
    setRedOpt(null);
    setLiveBanner(null);
    try {
      const res = await api.getRandomSimulatorMatch({ min_autofills: 2, region });
      if (res.blue.length === 5 && res.red.length === 5) {
        setBlue(res.blue);
        setRed(res.red);
        setLoadedMatchId(res.match_id);
      }
    } catch (err: unknown) {
      setPredictError(err instanceof Error ? err.message : 'Không nạp được trận ngẫu nhiên');
    } finally {
      setRandomLoading(false);
    }
  };

  const handleLoadLiveGame = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setLiveLoading(true);
    setPredictError(null);
    setBlueOpt(null);
    setRedOpt(null);
    try {
      const res = await api.lookupLiveGame({
        region: liveRegion,
        query: liveQuery.trim(),
      });
      if (res.blue.length === 5 && res.red.length === 5) {
        setBlue(res.blue);
        setRed(res.red);
        setLoadedMatchId(null);
        setLiveBanner({
          source: res.source,
          gameId: res.game_id,
          matchedDb: res.matched_db_players,
          notice: res.notice,
        });
      }
    } catch (err: unknown) {
      setPredictError(err instanceof Error ? err.message : 'Không nạp được trận trực tiếp');
    } finally {
      setLiveLoading(false);
    }
  };

  const handleOptimizeTeam = async (side: 'blue' | 'red') => {
    setOptLoading(side);
    try {
      const teamPlayers = side === 'blue' ? blue : red;
      const baseLogit = prediction
        ? prediction.attribution.b_blue_logit + prediction.attribution.mmr_diff_logit
        : 0;
      const res = await api.optimizeRoles({
        region,
        granularity: '8x5',
        autofill_only: autofillOnly,
        base_logit: side === 'blue' ? baseLogit : -baseLogit,
        top_k: 3,
        team_players: teamPlayers,
      });
      if (side === 'blue') setBlueOpt(res);
      else setRedOpt(res);
    } catch (err: unknown) {
      setPredictError(err instanceof Error ? err.message : 'Không tìm được gợi ý đổi vị trí');
    } finally {
      setOptLoading(null);
    }
  };

  const applySwapSuggestion = (
    side: 'blue' | 'red',
    assignments: RoleSwapOptimizeResponse['suggestions'][0]['assignments']
  ) => {
    const updater = (prev: LobbyPlayerInput[]) => {
      const next = prev.map((p) => ({ ...p }));
      assignments.forEach((a) => {
        if (next[a.player_index]) {
          next[a.player_index] = {
            ...next[a.player_index],
            assigned_role: a.to_role as RoleCode,
            role_status: a.role_status as RoleStatus,
          };
        }
      });
      return next;
    };
    if (side === 'blue') {
      setBlue(updater);
      setBlueOpt(null);
    } else {
      setRed(updater);
      setRedOpt(null);
    }
  };

  const gaugeOption = useMemo(() => {
    const bluePct = prediction ? Number((prediction.blue_win_prob_cosine * 100).toFixed(1)) : 50;
    return {
      backgroundColor: 'transparent',
      series: [
        {
          type: 'gauge',
          startAngle: 180,
          endAngle: 0,
          min: 0,
          max: 100,
          center: ['50%', '72%'],
          radius: '108%',
          axisLine: {
            lineStyle: {
              width: 14,
              color: [
                [bluePct / 100, '#5383E8'],
                [1, '#E84057'],
              ],
            },
          },
          pointer: {
            length: '48%',
            width: 4,
            itemStyle: { color: '#E8A63C' },
          },
          axisTick: { show: false },
          splitLine: { show: false },
          axisLabel: { show: false },
          detail: {
            valueAnimation: false,
            formatter: '{value}%',
            color: '#ffffff',
            fontSize: 24,
            fontWeight: 800,
            fontFamily: 'JetBrains Mono',
            offsetCenter: [0, '24%'],
          },
          title: {
            offsetCenter: [0, '48%'],
            color: '#94a3b8',
            fontSize: 10,
          },
          data: [{ value: bluePct, name: 'TỶ LỆ THẮNG ĐỘI XANH' }],
        },
      ],
    };
  }, [prediction]);

  const blueAutofillCount = blue.filter((p) => p.role_status === 'AUTOFILL').length;
  const redAutofillCount = red.filter((p) => p.role_status === 'AUTOFILL').length;
  const riskBadge = prediction ? formatRiskBadge(prediction.dodge_advisor.risk_level) : null;

  return (
    <div className="space-y-3">
      {/* Header & Controls */}
      <section className="glass-card rounded p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-[#5383E8] text-xs font-bold uppercase tracking-wider mb-1">
            <Cpu className="w-4 h-4" />
            <span>CÔNG CỤ DỰ ĐOÁN PHÒNG CHỌN TƯỚNG</span>
          </div>
          <h1 className="text-2xl font-extrabold text-white flex flex-wrap items-center gap-2">
            <span>Dự đoán Thắng/Thua &amp; Gợi ý Đổi vị trí AI</span>
            <TermTooltip term="role_swap" iconOnly />
          </h1>
          <p className="text-xs text-slate-300 mt-1">
            Ước tính ngay % thắng của 2 đội khi có người bị{' '}
            <TermTooltip term="autofill">trái sở trường</TermTooltip>, đồng thời để AI tự tìm cách đổi vị trí tốt nhất cho đội.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => setAutofillOnly((v) => !v)}
            className={`px-3 py-1.5 rounded text-xs font-semibold border transition ${
              autofillOnly
                ? 'bg-[#E84057]/15 text-[#E84057] border-[#E84057]/40'
                : 'bg-[#1C1C1F] text-slate-300 border-[#31313C]'
            }`}
          >
            {autofillOnly ? 'Chỉ tính Trái vị trí' : 'Tính cả Vị trí phụ'}
          </button>

          <button
            type="button"
            onClick={handleLoadRandomMatch}
            disabled={randomLoading}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-[#E8A63C] text-[#1C1C1F] font-bold text-xs hover:brightness-110 transition disabled:opacity-50"
          >
            <Dices className={`w-4 h-4 ${randomLoading ? 'animate-spin' : ''}`} />
            Nạp 1 trận thật ngẫu nhiên
          </button>

          <button
            type="button"
            onClick={() => {
              setBlue(createDefaultBlue());
              setRed(createDefaultRed());
              setLoadedMatchId(null);
              setBlueOpt(null);
              setRedOpt(null);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-white/5 hover:bg-white/10 border border-[#31313C] text-xs font-semibold text-slate-300"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Đặt lại
          </button>
        </div>
      </section>

      {/* Live Game (Riot Spectator-v5) Import Bar */}
      <section className="glass-card rounded p-4 border border-[#5383E8]/20">
        <form
          onSubmit={handleLoadLiveGame}
          className="flex flex-col lg:flex-row lg:items-center justify-between gap-3"
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="inline-flex items-center justify-center w-8 h-8 rounded bg-[#5383E8]/15 text-[#5383E8] border border-[#5383E8]/30 shrink-0">
              <Radio className="w-4 h-4" />
            </span>
            <div>
              <div className="text-xs font-extrabold uppercase tracking-wider text-white flex items-center gap-2">
                <span>Tra cứu Trận đang đấu (Live Game)</span>
              </div>
              <div className="text-[11px] text-slate-400">
                Nhập Riot ID (<span className="font-mono-num text-slate-300">Tên#Tag</span>) để nạp trận đang diễn ra, hoặc để trống để xem trận mẫu.
              </div>
            </div>
          </div>

          <div className="flex flex-wrap sm:flex-nowrap items-center gap-2 lg:min-w-[460px] justify-end">
            <select
              value={liveRegion}
              onChange={(e) => setLiveRegion(e.target.value as 'vn2' | 'na1')}
              aria-label="Khu vực Live Game"
              className="bg-[#1C1C1F] border border-[#31313C] rounded px-2.5 py-2 text-xs font-mono-num font-bold text-slate-200 uppercase focus:outline-none focus:border-[#5383E8]/50 shrink-0"
            >
              <option value="vn2">VN2</option>
              <option value="na1">NA1</option>
            </select>

            <input
              type="text"
              value={liveQuery}
              onChange={(e) => setLiveQuery(e.target.value)}
              placeholder="Nhập Riot ID (vd: Jordi#2302)..."
              className="flex-1 min-w-[230px] bg-[#1C1C1F] border border-[#31313C] rounded px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-[#5383E8]/50"
            />

            <button
              type="submit"
              disabled={liveLoading}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[#5383E8] text-white font-extrabold text-xs hover:brightness-110 transition disabled:opacity-50 shrink-0"
            >
              <Radio className={`w-3.5 h-3.5 ${liveLoading ? 'animate-spin' : ''}`} />
              {liveLoading ? 'Đang nạp...' : 'Nạp trận Live'}
            </button>
          </div>
        </form>

        {liveBanner && (
          <div
            className={`mt-3 px-3.5 py-2.5 rounded border text-xs flex flex-wrap items-center justify-between gap-2 ${
              liveBanner.source === 'riot_spectator'
                ? 'bg-emerald-500/10 border-emerald-500/35 text-emerald-200'
                : 'bg-[#F59E0B]/10 border-[#F59E0B]/35 text-[#E8A63C]'
            }`}
          >
            <div className="space-y-0.5">
              <div className="font-mono-num font-bold">
                {liveBanner.source === 'riot_spectator'
                  ? `TRẬN TRỰC TIẾP • ${liveBanner.gameId} (${liveBanner.matchedDb}/10 có hồ sơ)`
                  : `CHẾ ĐỘ MẪU OFFLINE • ${liveBanner.gameId} (${liveBanner.matchedDb}/10 có hồ sơ)`}
              </div>
              {liveBanner.notice && <div className="text-[11px] opacity-90">{liveBanner.notice}</div>}
            </div>
            <button
              type="button"
              onClick={() => setLiveBanner(null)}
              className="underline text-[11px] hover:text-white shrink-0"
            >
              Đóng
            </button>
          </div>
        )}
      </section>

      {loadedMatchId && (
        <div className="px-4 py-2 rounded bg-[#5383E8]/10 border border-[#5383E8]/25 text-xs font-mono-num text-[#5383E8] flex items-center justify-between">
          <span>Đã nạp trận đấu thật: {loadedMatchId}</span>
          <button
            type="button"
            onClick={() => setLoadedMatchId(null)}
            className="underline hover:text-white"
          >
            Đóng
          </button>
        </div>
      )}

      {predictError && <ErrorBanner message={predictError} />}

      {/* Real-Time Result Dashboard */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-3">
        {/* Gauge */}
        <div className="lg:col-span-4 glass-card rounded p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between text-xs">
            <span className="font-bold uppercase tracking-wider text-slate-300">
              Đồng hồ Tỷ lệ thắng
            </span>
            {predicting && (
              <span className="font-mono-num text-[#5383E8] animate-pulse">Đang tính...</span>
            )}
          </div>
          <EChartBox option={gaugeOption} height={195} />
          {prediction && (
            <div className="grid grid-cols-2 gap-2 text-center font-mono-num text-xs pt-2 border-t border-[#31313C]">
              <div className="p-2 rounded bg-[#1C1C1F]/70">
                <div className="text-[10px] text-slate-400">Tỷ lệ Đội Xanh</div>
                <div className="font-bold text-[#5383E8]">
                  {formatPct(prediction.blue_win_prob_cosine)}
                </div>
              </div>
              <div className="p-2 rounded bg-[#1C1C1F]/70">
                <div className="text-[10px] text-slate-400">Tỷ lệ Đội Đỏ</div>
                <div className="font-bold text-[#E84057]">
                  {formatPct(prediction.red_win_prob_cosine)}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Dodge Advisor (Plain Vietnamese) */}
        <div className="lg:col-span-4 glass-card rounded p-5 flex flex-col justify-between space-y-4">
          {prediction && riskBadge ? (
            <>
              <div>
                <div className="flex items-center justify-between gap-2 mb-3">
                  <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200 flex items-center gap-1.5">
                    <ShieldAlert className="w-4 h-4 text-[#E8A63C]" />
                    Cố vấn Có nên né trận?
                  </h2>
                  <span
                    className={`px-2.5 py-0.5 rounded-md border text-[11px] font-black uppercase ${riskBadge.style}`}
                  >
                    {riskBadge.label}
                  </span>
                </div>
                <p className="text-xs text-slate-200 leading-relaxed bg-[#1C1C1F]/75 border border-[#31313C] rounded p-3">
                  {buildVietnameseAdvice(prediction)}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-2 text-center font-mono-num text-xs pt-2 border-t border-[#31313C]">
                <div className="p-2.5 rounded bg-[#1C1C1F]/75 border border-[#31313C]">
                  <div className="text-[10px] text-slate-400">Trái vị trí Đội Xanh</div>
                  <div
                    className={`text-sm font-bold mt-0.5 ${
                      blueAutofillCount > 0 ? 'text-[#E84057]' : 'text-[#00BBA3]'
                    }`}
                  >
                    {blueAutofillCount} người
                  </div>
                </div>
                <div className="p-2.5 rounded bg-[#1C1C1F]/75 border border-[#31313C]">
                  <div className="text-[10px] text-slate-400">Trái vị trí Đội Đỏ</div>
                  <div
                    className={`text-sm font-bold mt-0.5 ${
                      redAutofillCount > 0 ? 'text-[#E84057]' : 'text-[#00BBA3]'
                    }`}
                  >
                    {redAutofillCount} người
                  </div>
                </div>
              </div>
            </>
          ) : (
            <div className="text-xs text-slate-400">Đang chờ tính toán...</div>
          )}
        </div>

        {/* Autofill Player Impacts */}
        <div className="lg:col-span-4 glass-card rounded p-5 flex flex-col">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200 mb-3 flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4 text-[#E84057]" />
            Ai đang bị thiệt do Trái vị trí?
            <TermTooltip term="autofill" iconOnly />
          </h2>
          {prediction && prediction.player_impacts.filter((i) => Math.abs(i.logit_penalty) > 1e-4).length > 0 ? (
            <div className="space-y-2 overflow-y-auto max-h-[235px] pr-1">
              {prediction.player_impacts
                .filter((i) => Math.abs(i.logit_penalty) > 1e-4)
                .map((imp, idx) => (
                  <div
                    key={idx}
                    className={`p-2.5 rounded border text-xs ${
                      imp.team_id === 100
                        ? 'bg-[#5383E8]/5 border-[#5383E8]/25'
                        : 'bg-[#E84057]/5 border-[#E84057]/25'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="font-bold text-white">
                        {imp.team_id === 100 ? 'XANH' : 'ĐỎ'} • {formatArchetypeLabel(imp.main_archetype)} →{' '}
                        {formatRoleLabel(imp.assigned_role)}
                      </span>
                      <RoleStatusBadge status={imp.role_status} />
                    </div>
                    <div className="flex items-center justify-between font-mono-num text-[11px] text-slate-400">
                      <span>Độ hợp vị trí: {Math.round(Math.max(0, imp.cosine_similarity) * 100)}%</span>
                      <span className="font-bold text-[#E84057]">
                        {imp.win_prob_delta_pct.toFixed(1)}% tỷ lệ thắng
                      </span>
                    </div>
                  </div>
                ))}
            </div>
          ) : (
            <div className="flex-1 flex flex-col items-center justify-center text-center text-xs text-slate-400 gap-2 py-8">
              <CheckCircle2 className="w-6 h-6 text-[#00BBA3]" />
              <span>Không có ai bị phạt trái vị trí trong đội hình hiện tại.</span>
            </div>
          )}
        </div>
      </section>

      {/* 2-Team Draft Slots + Role-Swap AI */}
      <section className="grid grid-cols-1 xl:grid-cols-2 gap-3">
        <TeamLobbyEditor
          side="blue"
          title="ĐỘI XANH"
          players={blue}
          onChange={setBlue}
          onOptimize={() => handleOptimizeTeam('blue')}
          optimizing={optLoading === 'blue'}
          optimization={blueOpt}
          onApplySwap={(a) => applySwapSuggestion('blue', a)}
        />
        <TeamLobbyEditor
          side="red"
          title="ĐỘI ĐỎ"
          players={red}
          onChange={setRed}
          onOptimize={() => handleOptimizeTeam('red')}
          optimizing={optLoading === 'red'}
          optimization={redOpt}
          onApplySwap={(a) => applySwapSuggestion('red', a)}
        />
      </section>
    </div>
  );
}

function TeamLobbyEditor({
  side,
  title,
  players,
  onChange,
  onOptimize,
  optimizing,
  optimization,
  onApplySwap,
}: {
  side: 'blue' | 'red';
  title: string;
  players: LobbyPlayerInput[];
  onChange: React.Dispatch<React.SetStateAction<LobbyPlayerInput[]>>;
  onOptimize: () => void;
  optimizing: boolean;
  optimization: RoleSwapOptimizeResponse | null;
  onApplySwap: (a: RoleSwapOptimizeResponse['suggestions'][0]['assignments']) => void;
}) {
  const isBlue = side === 'blue';

  const updateSlot = (idx: number, patch: Partial<LobbyPlayerInput>) => {
    onChange((prev) => prev.map((p, i) => (i === idx ? { ...p, ...patch } : p)));
  };

  return (
    <div className="glass-card rounded overflow-hidden flex flex-col">
      <div
        className={`px-4 py-3.5 border-b border-[#31313C] flex flex-wrap items-center justify-between gap-2 ${
          isBlue ? 'bg-[#5383E8]/10' : 'bg-[#E84057]/10'
        }`}
      >
        <span
          className={`text-sm font-extrabold tracking-wider ${
            isBlue ? 'text-[#5383E8]' : 'text-[#E84057]'
          }`}
        >
          {title}
        </span>
        <button
          type="button"
          onClick={onOptimize}
          disabled={optimizing}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#1C1C1F] hover:bg-slate-900 border border-[#E8A63C]/45 text-[#E8A63C] text-xs font-bold transition disabled:opacity-50"
        >
          <Wand2 className={`w-3.5 h-3.5 ${optimizing ? 'animate-spin' : ''}`} />
          Tối ưu đổi vị trí (AI)
        </button>
      </div>

      {/* Role-Swap Optimizer Suggestions */}
      {optimization && (
        <div className="p-4 bg-[#E8A63C]/5 border-b border-[#E8A63C]/25 space-y-2.5">
          <div className="flex items-center justify-between text-xs">
            <span className="font-bold text-[#E8A63C] flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" />
              Gợi ý đổi vị trí tốt nhất
            </span>
            <span className="font-mono-num text-[#00BBA3] font-bold">
              Tăng tối đa: +{optimization.max_win_prob_gain_pct.toFixed(1)}% thắng
            </span>
          </div>

          <div className="space-y-2">
            {optimization.suggestions.map((sug) => (
              <div
                key={sug.rank}
                className="p-3 rounded bg-[#1C1C1F]/85 border border-[#31313C] flex flex-col sm:flex-row sm:items-center justify-between gap-2"
              >
                <div className="space-y-1 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="px-1.5 py-0.5 rounded bg-[#E8A63C]/20 text-[#E8A63C] font-mono-num font-bold text-[10px]">
                      #{sug.rank}
                    </span>
                    <span className="font-mono-num font-bold text-[#00BBA3]">
                      +{sug.win_prob_gain_pct.toFixed(1)}% tỷ lệ thắng
                    </span>
                    <span className="text-slate-400 font-mono-num">
                      (đổi {sug.players_moved} người)
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-300">
                    {sug.swap_summary.length > 0
                      ? sug.swap_summary.join(' • ')
                      : 'Cách xếp vị trí hiện tại đã là tối ưu nhất.'}
                  </div>
                </div>
                {sug.players_moved > 0 && (
                  <button
                    type="button"
                    onClick={() => onApplySwap(sug.assignments)}
                    className="px-3 py-1.5 rounded bg-[#5383E8] text-white font-bold text-xs shrink-0 hover:brightness-110"
                  >
                    Áp dụng
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 5 Player Slots */}
      <div className="p-4 space-y-3">
        {players.map((p, idx) => (
          <LobbySlotRow
            key={idx}
            index={idx}
            player={p}
            onUpdate={(patch) => updateSlot(idx, patch)}
          />
        ))}
      </div>
    </div>
  );
}

function LobbySlotRow({
  index,
  player,
  onUpdate,
}: {
  index: number;
  player: LobbyPlayerInput;
  onUpdate: (patch: Partial<LobbyPlayerInput>) => void;
}) {
  const [searchOpen, setSearchOpen] = useState(false);
  const [q, setQ] = useState('');
  const [hits, setHits] = useState<SearchPlayerItem[]>([]);

  useEffect(() => {
    if (!searchOpen || !q.trim()) {
      setHits([]);
      return;
    }
    const timer = window.setTimeout(() => {
      api
        .search(q.trim(), 5)
        .then((res) => setHits(res.players))
        .catch(() => setHits([]));
    }, 200);
    return () => window.clearTimeout(timer);
  }, [searchOpen, q]);

  return (
    <div className="p-3 rounded bg-[#1C1C1F]/75 border border-[#31313C] space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[10px] font-mono-num text-slate-500">#{index + 1}</span>
          <RoleBadge role={player.assigned_role} />
          <span className="text-xs font-bold text-white truncate max-w-[160px]">
            {player.name || `Vị trí #${index + 1}`}
          </span>
        </div>

        <button
          type="button"
          onClick={() => setSearchOpen((v) => !v)}
          className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-white/5 hover:bg-white/10 text-[11px] text-[#5383E8] font-semibold"
        >
          <Search className="w-3 h-3" />
          Chọn người chơi
        </button>
      </div>

      {searchOpen && (
        <div className="relative">
          <input
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Nhập tên người chơi (vd: Jordi#2302) để điền nhanh..."
            className="w-full bg-[#282830] border border-[#5383E8]/40 rounded px-2.5 py-1.5 text-xs text-white focus:outline-none"
          />
          {hits.length > 0 && (
            <div className="mt-1 rounded bg-[#282830] border border-[#31313C] divide-y divide-[#31313C] max-h-40 overflow-y-auto">
              {hits.map((h) => (
                <button
                  key={h.puuid}
                  type="button"
                  onClick={() => {
                    onUpdate({
                      puuid: h.puuid,
                      name: h.display_name,
                      base_mmr: Number(h.latest_base_mmr.toFixed(2)),
                      main_archetype: h.current_main_archetype,
                      main_role: h.current_main_role,
                      role_status:
                        h.current_main_role === player.assigned_role ? 'PRIMARY' : 'AUTOFILL',
                    });
                    setSearchOpen(false);
                    setQ('');
                  }}
                  className="w-full px-2.5 py-1.5 text-left hover:bg-white/5 flex items-center justify-between text-xs"
                >
                  <span className="font-semibold text-white truncate">{h.display_name}</span>
                  <span className="font-mono-num text-[10px] text-slate-400">
                    {formatArchetypeLabel(h.current_main_archetype)} • {formatPct(h.winrate, 0)} thắng
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        <div>
          <label className="block text-[10px] text-slate-400 uppercase mb-0.5">
            Lối chơi sở trường
          </label>
          <select
            value={player.main_archetype || 'MID_CARRY'}
            onChange={(e) => onUpdate({ main_archetype: e.target.value, puuid: null })}
            className="w-full bg-[#282830] border border-[#31313C] rounded px-2 py-1.5 text-xs text-slate-200"
          >
            {ARCHETYPES.map((a) => (
              <option key={a} value={a}>
                {formatArchetypeLabel(a)}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[10px] text-slate-400 uppercase mb-0.5">
            Vị trí được xếp
          </label>
          <select
            value={player.assigned_role}
            onChange={(e) => onUpdate({ assigned_role: e.target.value as RoleCode })}
            className="w-full bg-[#282830] border border-[#31313C] rounded px-2 py-1.5 text-xs text-slate-200"
          >
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {formatRoleLabel(r)}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[10px] text-slate-400 uppercase mb-0.5">
            Trạng thái
          </label>
          <select
            value={player.role_status}
            onChange={(e) => onUpdate({ role_status: e.target.value as RoleStatus })}
            className="w-full bg-[#282830] border border-[#31313C] rounded px-2 py-1.5 text-xs text-slate-200"
          >
            <option value="PRIMARY">Sở trường</option>
            <option value="SECONDARY">Vị trí phụ</option>
            <option value="AUTOFILL">Trái vị trí</option>
          </select>
        </div>
      </div>

      {/* Strength Slider (0-100 scale instead of Z-Score) */}
      <div className="flex items-center gap-3">
        <span className="text-[10px] text-slate-400 uppercase font-semibold shrink-0">
          Thực lực
        </span>
        <input
          type="range"
          min={-1.0}
          max={7.5}
          step={0.1}
          value={player.base_mmr}
          onChange={(e) => onUpdate({ base_mmr: parseFloat(e.target.value) })}
          className="flex-1 accent-[#5383E8] cursor-pointer"
        />
        <span className="font-mono-num text-xs font-bold text-[#5383E8] w-14 text-right">
          {mmrToStrength100(player.base_mmr)}/100
        </span>
      </div>
    </div>
  );
}
