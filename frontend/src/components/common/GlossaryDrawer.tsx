import React, { useEffect, useMemo, useRef, useState } from 'react';
import { BookOpen, Search, Sparkles, X } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import {
  GLOSSARY_CATEGORIES,
  GLOSSARY_LIST,
  type GlossaryCategory,
} from '../../data/glossary';

export function GlossaryDrawer() {
  const { glossaryOpen, glossaryTermId, closeGlossary } = useApp();
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState<'all' | GlossaryCategory>('all');
  const itemRefs = useRef<Record<string, HTMLDivElement | null>>({});

  useEffect(() => {
    if (!glossaryOpen) return;
    if (glossaryTermId) {
      setSearch('');
      setCategory('all');
      window.setTimeout(() => {
        const el = itemRefs.current[glossaryTermId];
        if (el) {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      }, 80);
    }
  }, [glossaryOpen, glossaryTermId]);

  useEffect(() => {
    if (!glossaryOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeGlossary();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [glossaryOpen, closeGlossary]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return GLOSSARY_LIST.filter((item) => {
      if (category !== 'all' && item.category !== category) return false;
      if (!q) return true;
      return (
        item.term.toLowerCase().includes(q) ||
        item.shortLabel.toLowerCase().includes(q) ||
        item.summary.toLowerCase().includes(q) ||
        item.details.toLowerCase().includes(q)
      );
    });
  }, [search, category]);

  if (!glossaryOpen) return null;

  return (
    <div className="fixed inset-0 z-[100] flex justify-end">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/60"
        onClick={closeGlossary}
        aria-hidden="true"
      />

      {/* Drawer Panel */}
      <aside className="relative z-10 w-full max-w-md h-full bg-[#1C1C1F] border-l border-[#31313C] shadow-2xl flex flex-col">
        {/* Header */}
        <div className="p-4 border-b border-[#31313C] flex items-start justify-between gap-3 bg-[#282830]">
          <div>
            <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#5383E8] mb-0.5">
              <BookOpen className="w-3.5 h-3.5" />
              <span>Chú thích thuật ngữ</span>
            </div>
            <h2 className="text-base font-bold text-white">
              Từ điển chỉ số OP.GG VIP
            </h2>
            <p className="text-xs text-[#9E9EB1] mt-0.5">
              Giải thích ngắn gọn các chỉ số phong độ, lối chơi và trái vị trí.
            </p>
          </div>
          <button
            type="button"
            onClick={closeGlossary}
            aria-label="Đóng từ điển thuật ngữ"
            className="p-1.5 rounded bg-[#31313C] hover:bg-[#3E3E4D] text-[#9E9EB1] hover:text-white transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Search & Category Tabs */}
        <div className="p-3 border-b border-[#31313C] space-y-2.5 bg-[#222229]">
          <div className="flex items-center gap-2 bg-[#1C1C1F] border border-[#31313C] focus-within:border-[#5383E8] rounded px-2.5 py-1.5">
            <Search className="w-3.5 h-3.5 text-[#7B7A8E] shrink-0" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Tìm chỉ số (VIP, Trái vị trí, Lối chơi...)"
              className="w-full bg-transparent text-xs text-white placeholder:text-[#7B7A8E] focus:outline-none"
            />
            {search && (
              <button
                type="button"
                onClick={() => setSearch('')}
                className="text-[#9E9EB1] hover:text-white"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <div className="flex flex-wrap gap-1">
            {GLOSSARY_CATEGORIES.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setCategory(c.id)}
                className={`px-2 py-1 rounded text-[11px] font-semibold border transition ${
                  category === c.id
                    ? 'bg-[#5383E8] text-white border-[#5383E8]'
                    : 'bg-[#282830] text-[#9E9EB1] border-[#31313C] hover:text-white'
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>
        </div>

        {/* Entries List */}
        <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
          {filtered.length === 0 ? (
            <div className="py-10 text-center text-xs text-[#9E9EB1]">
              Không tìm thấy thuật ngữ phù hợp với "{search}".
            </div>
          ) : (
            filtered.map((item) => {
              const highlighted = glossaryTermId === item.id;
              return (
                <div
                  key={item.id}
                  ref={(el) => {
                    itemRefs.current[item.id] = el;
                  }}
                  className={`rounded p-3 border transition-colors ${
                    highlighted
                      ? 'bg-[#28344E] border-[#5383E8]'
                      : 'bg-[#282830] border-[#31313C]'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2 mb-1">
                    <h3 className="text-xs font-bold text-white flex items-center gap-1.5">
                      {highlighted && <Sparkles className="w-3 h-3 text-[#5383E8] shrink-0" />}
                      <span>{item.term}</span>
                    </h3>
                    <span className="px-1.5 py-0.5 rounded-[3px] text-[10px] font-semibold bg-[#31313C] text-[#C8C8D4] shrink-0">
                      {item.category === 'basic' ? 'Cơ bản' : 'Chỉ số'}
                    </span>
                  </div>

                  <p className="text-xs font-medium text-[#7BA4FF] leading-relaxed mb-1.5">
                    {item.summary}
                  </p>
                  <p className="text-xs text-[#C8C8D4] leading-relaxed mb-2">{item.details}</p>

                  <div className="p-2 rounded-[3px] bg-[#1C1C1F] border border-[#31313C] text-[11px] text-[#C8C8D4] space-y-1">
                    <div>
                      <span className="text-[#E8A63C] font-bold">Cách đọc: </span>
                      {item.howToRead}
                    </div>
                    {item.example && (
                      <div className="text-[#9E9EB1]">
                        <span className="text-[#E4E4EB] font-semibold">Ví dụ: </span>
                        {item.example}
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </aside>
    </div>
  );
}
