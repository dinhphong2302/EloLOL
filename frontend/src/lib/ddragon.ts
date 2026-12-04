const DEFAULT_DDRAGON_VERSION = '16.23.1';

const SPECIAL_CHAMPION_KEYS: Record<string, string> = {
  fiddlesticks: 'Fiddlesticks',
  wukong: 'MonkeyKing',
  monkeyking: 'MonkeyKing',
  reksai: 'RekSai',
  khazix: 'Khazix',
  velkoz: 'Velkoz',
  chogath: 'Chogath',
  kogmaw: 'KogMaw',
  kaisa: 'Kaisa',
  belveth: 'Belveth',
  ksante: 'KSante',
  leblanc: 'Leblanc',
  drmundo: 'DrMundo',
  masteryi: 'MasterYi',
  missfortune: 'MissFortune',
  tahmkench: 'TahmKench',
  twistedfate: 'TwistedFate',
  xinzhao: 'XinZhao',
  aurelionsol: 'AurelionSol',
  jarvaniv: 'JarvanIV',
  leesin: 'LeeSin',
  renataglasc: 'Renata',
  renata: 'Renata',
  nunuwillump: 'Nunu',
  nunu: 'Nunu',
};

export function normalizeDDragonKey(champOrKey: string): string {
  if (!champOrKey) return 'Aatrox';
  const cleaned = champOrKey.replace(/[^a-zA-Z0-9]/g, '');
  const lower = cleaned.toLowerCase();
  if (SPECIAL_CHAMPION_KEYS[lower]) {
    return SPECIAL_CHAMPION_KEYS[lower];
  }
  return cleaned || champOrKey;
}

export function getChampionIconUrl(
  ddragonKeyOrName: string,
  version: string = DEFAULT_DDRAGON_VERSION
): string {
  const key = normalizeDDragonKey(ddragonKeyOrName);
  const ver = version || DEFAULT_DDRAGON_VERSION;
  return `https://ddragon.leagueoflegends.com/cdn/${ver}/img/champion/${key}.png`;
}

export function getSummonerSpellUrl(
  spellKey: string,
  version: string = DEFAULT_DDRAGON_VERSION
): string {
  const ver = version || DEFAULT_DDRAGON_VERSION;
  return `https://ddragon.leagueoflegends.com/cdn/${ver}/img/spell/${spellKey}.png`;
}

export function getRoleDefaultSpells(role: string): [string, string] {
  switch ((role || '').toUpperCase()) {
    case 'JUNGLE':
      return ['SummonerFlash', 'SummonerSmite'];
    case 'TOP':
      return ['SummonerFlash', 'SummonerTeleport'];
    case 'BOTTOM':
      return ['SummonerFlash', 'SummonerHeal'];
    case 'UTILITY':
      return ['SummonerFlash', 'SummonerExhaust'];
    default:
      return ['SummonerFlash', 'SummonerDot'];
  }
}

export function formatRoleLabel(role: string | null | undefined): string {
  const map: Record<string, string> = {
    TOP: 'Đường trên',
    JUNGLE: 'Đi rừng',
    MIDDLE: 'Đường giữa',
    BOTTOM: 'Xạ thủ',
    UTILITY: 'Hỗ trợ',
  };
  if (!role) return '—';
  return map[role.toUpperCase()] ?? role.toUpperCase();
}

export function formatRoleShort(role: string | null | undefined): string {
  const map: Record<string, string> = {
    TOP: 'TOP',
    JUNGLE: 'RỪNG',
    MIDDLE: 'MID',
    BOTTOM: 'XẠ THỦ',
    UTILITY: 'HỖ TRỢ',
  };
  if (!role) return '—';
  return map[role.toUpperCase()] ?? role.toUpperCase();
}

export function formatArchetypeLabel(archetype: string | null | undefined): string {
  if (!archetype) return '—';
  const map: Record<string, string> = {
    TOP_FIGHTER: 'Đấu sĩ Đường trên',
    TOP_TANK: 'Chống chịu Đường trên',
    JUNGLE_CARRY: 'Rừng Gánh đội',
    JUNGLE_CONTROL: 'Rừng Kiểm soát',
    JUNGLE_UTILITY: 'Rừng Hỗ trợ',
    MID_CARRY: 'Giữa Gánh đội',
    MID_ROAM: 'Giữa Đảo đường',
    BOTTOM: 'Xạ thủ',
    UTILITY: 'Hỗ trợ',
  };
  const up = archetype.toUpperCase();
  if (map[up]) return map[up];
  return archetype
    .split('_')
    .map((w) => w.charAt(0) + w.slice(1).toLowerCase())
    .join(' ');
}

export function formatPct(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return `${(val * 100).toFixed(digits)}%`;
}

export function formatSigned(val: number | null | undefined, digits = 2, suffix = ''): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  const sign = val > 0 ? '+' : '';
  return `${sign}${val.toFixed(digits)}${suffix}`;
}

export function formatTimeAgo(epochMs: number): string {
  if (!epochMs) return '—';
  const diffSec = Math.max(0, Math.floor((Date.now() - epochMs) / 1000));
  if (diffSec < 60) return `${diffSec} giây trước`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin} phút trước`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr} giờ trước`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 30) return `${diffDay} ngày trước`;
  const d = new Date(epochMs);
  return d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: '2-digit' });
}

export function formatDuration(minutes: number): string {
  const totalSec = Math.round(minutes * 60);
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${m}p ${s.toString().padStart(2, '0')}s`;
}
