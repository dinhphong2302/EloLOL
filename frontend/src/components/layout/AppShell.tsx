import React from 'react';
import { Outlet } from 'react-router-dom';
import { BookOpen } from 'lucide-react';
import { Navbar } from './Navbar';
import { GlossaryDrawer } from '../common/GlossaryDrawer';
import { useApp } from '../../context/AppContext';

export function AppShell() {
  const { openGlossary } = useApp();

  return (
    <div className="min-h-screen flex flex-col bg-[#1C1C1F] text-[#F2F2F5]">
      <Navbar />
      <main className="flex-1 w-full max-w-[1280px] mx-auto px-3 sm:px-4 py-4">
        <Outlet />
      </main>
      <footer className="border-t border-[#31313C] bg-[#1C1C1F] py-3.5 mt-6">
        <div className="max-w-[1280px] mx-auto px-3 sm:px-4 flex flex-col sm:flex-row items-center justify-between gap-2 text-[11px] text-[#7B7A8E]">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-medium text-[#9E9EB1]">
              OP.GG VIP • Thống kê LMHT Cao Thủ – Thách Đấu (VN2 &amp; NA1)
            </span>
            <button
              type="button"
              onClick={() => openGlossary()}
              className="inline-flex items-center gap-1 text-[#5383E8] hover:underline font-semibold"
            >
              <BookOpen className="w-3 h-3" />
              Từ điển thuật ngữ
            </button>
          </div>
          <div>Dữ liệu chuẩn hóa Riot Data Dragon • Mở tự do 100%</div>
        </div>
      </footer>
      <GlossaryDrawer />
    </div>
  );
}
