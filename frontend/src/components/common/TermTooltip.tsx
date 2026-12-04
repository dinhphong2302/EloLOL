import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { BookOpen, HelpCircle } from 'lucide-react';
import { GLOSSARY } from '../../data/glossary';
import { useApp } from '../../context/AppContext';

interface TermTooltipProps {
  term: keyof typeof GLOSSARY | string;
  children?: React.ReactNode;
  /** Compact mode shows only the (?) badge next to an existing label */
  iconOnly?: boolean;
  className?: string;
}

export function TermTooltip({
  term,
  children,
  iconOnly = false,
  className = '',
}: TermTooltipProps) {
  const entry = GLOSSARY[term];
  const { openGlossary } = useApp();
  const [open, setOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; placement: 'top' | 'bottom' } | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const closeTimerRef = useRef<number | null>(null);

  if (!entry) {
    return <>{children}</>;
  }

  const updatePosition = () => {
    const el = triggerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const popoverWidth = 310;
    const margin = 12;
    let left = rect.left + rect.width / 2 - popoverWidth / 2;
    if (left < margin) left = margin;
    if (left + popoverWidth > window.innerWidth - margin) {
      left = window.innerWidth - popoverWidth - margin;
    }

    const spaceBelow = window.innerHeight - rect.bottom;
    const placement: 'top' | 'bottom' = spaceBelow < 230 && rect.top > 230 ? 'top' : 'bottom';
    const top = placement === 'bottom' ? rect.bottom + 8 : rect.top - 8;
    setCoords({ top, left, placement });
  };

  const handleOpen = () => {
    if (closeTimerRef.current) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
    updatePosition();
    setOpen(true);
  };

  const scheduleClose = () => {
    if (pinned) return;
    if (closeTimerRef.current) window.clearTimeout(closeTimerRef.current);
    closeTimerRef.current = window.setTimeout(() => {
      setOpen(false);
    }, 140);
  };

  useEffect(() => {
    if (!open) return;
    const onScrollOrResize = () => updatePosition();
    const onDocClick = (e: MouseEvent) => {
      if (
        triggerRef.current?.contains(e.target as Node) ||
        popoverRef.current?.contains(e.target as Node)
      ) {
        return;
      }
      setPinned(false);
      setOpen(false);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setPinned(false);
        setOpen(false);
      }
    };
    window.addEventListener('scroll', onScrollOrResize, true);
    window.addEventListener('resize', onScrollOrResize);
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('scroll', onScrollOrResize, true);
      window.removeEventListener('resize', onScrollOrResize);
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        onMouseEnter={handleOpen}
        onMouseLeave={scheduleClose}
        onClick={(e) => {
          e.stopPropagation();
          if (pinned) {
            setPinned(false);
            setOpen(false);
          } else {
            setPinned(true);
            handleOpen();
          }
        }}
        aria-label={`Giải thích thuật ngữ ${entry.term}`}
        className={`inline-flex items-center gap-1 align-middle text-left cursor-help focus:outline-none group ${className}`}
      >
        {!iconOnly && children && (
          <span className="border-b border-dotted border-[#7B7A8E] group-hover:border-[#5383E8] group-hover:text-[#7BA4FF] transition-colors">
            {children}
          </span>
        )}
        <HelpCircle className="w-3.5 h-3.5 text-[#7B7A8E] group-hover:text-[#5383E8] shrink-0 transition-colors" />
      </button>

      {open &&
        coords &&
        createPortal(
          <div
            ref={popoverRef}
            onMouseEnter={handleOpen}
            onMouseLeave={scheduleClose}
            style={{
              position: 'fixed',
              top: coords.top,
              left: coords.left,
              width: 300,
              transform: coords.placement === 'top' ? 'translateY(-100%)' : 'none',
              zIndex: 9999,
            }}
            className="rounded bg-[#222229] border border-[#424254] shadow-xl p-3 text-left normal-case tracking-normal font-normal"
          >
            <div className="flex items-start justify-between gap-2 mb-1">
              <div className="text-xs font-bold text-[#7BA4FF] leading-snug">{entry.term}</div>
              <span className="px-1.5 py-0.5 rounded-[3px] bg-[#31313C] text-[10px] text-[#9E9EB1] font-semibold shrink-0">
                Chú thích
              </span>
            </div>
            <p className="text-xs text-[#E4E4EB] leading-relaxed">{entry.summary}</p>
            <div className="mt-2 pt-2 border-t border-[#31313C] text-[11px] text-[#9E9EB1] leading-relaxed">
              <span className="text-[#F2F2F5] font-semibold">Cách đọc nhanh: </span>
              {entry.howToRead}
            </div>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setPinned(false);
                setOpen(false);
                openGlossary(entry.id);
              }}
              className="mt-2 inline-flex items-center gap-1.5 text-[11px] font-semibold text-[#5383E8] hover:underline"
            >
              <BookOpen className="w-3 h-3" />
              Xem giải thích chi tiết trong Từ điển
            </button>
          </div>,
          document.body
        )}
    </>
  );
}
