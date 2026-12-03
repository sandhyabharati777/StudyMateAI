import React, { useState } from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import { Layout, NavKey } from './components/Layout';
import { AuthPage } from './pages/AuthPage';
import { DashboardPage } from './pages/DashboardPage';
import { CreateStudyPackPage } from './pages/CreateStudyPackPage';
import { MyStudyPacksPage } from './pages/MyStudyPacksPage';
import { StudyPackDetailPage } from './pages/StudyPackDetailPage';
import { PromptLabPage } from './pages/PromptLabPage';
import { PracticeMCQsPage } from './pages/PracticeMCQsPage';
import { FlashcardsPage } from './pages/FlashcardsPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { SettingsPage } from './pages/SettingsPage';
import type { StudyPackDetail } from './types';

function AppContent() {
  const { user, loading } = useAuth();
  const [activeNav, setActiveNav] = useState<NavKey>('dashboard');
  const [selectedPackId, setSelectedPackId] = useState<number | null>(null);
  const [createdPackCache, setCreatedPackCache] = useState<StudyPackDetail | null>(null);

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <div className="flex flex-col items-center gap-3">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-indigo-200 border-t-indigo-600" />
          <p className="text-sm font-medium text-slate-500">Loading StudyMate AI...</p>
        </div>
      </div>
    );
  }

  if (!user) {
    return <AuthPage />;
  }

  const openPack = (packId: number) => {
    setSelectedPackId(packId);
    setCreatedPackCache(null);
    setActiveNav('pack_detail');
  };

  return (
    <Layout activeNav={activeNav} onNavigate={(nav) => setActiveNav(nav)}>
      {activeNav === 'dashboard' && (
        <DashboardPage onNavigate={setActiveNav} onOpenPack={openPack} />
      )}
      {activeNav === 'create' && (
        <CreateStudyPackPage
          onPackCreated={(pack) => {
            setCreatedPackCache(pack);
            setSelectedPackId(pack.id);
            setActiveNav('pack_detail');
          }}
        />
      )}
      {activeNav === 'packs' && (
        <MyStudyPacksPage onOpenPack={openPack} onCreateNew={() => setActiveNav('create')} />
      )}
      {activeNav === 'pack_detail' && selectedPackId !== null && (
        <StudyPackDetailPage
          packId={selectedPackId}
          initialPack={createdPackCache}
          onBack={() => setActiveNav('packs')}
          onStartMCQ={(pid) => {
            setSelectedPackId(pid);
            setActiveNav('practice_mcqs');
          }}
          onStartFlashcards={(pid) => {
            setSelectedPackId(pid);
            setActiveNav('flashcards');
          }}
        />
      )}
      {activeNav === 'prompt_lab' && <PromptLabPage />}
      {activeNav === 'practice_mcqs' && <PracticeMCQsPage initialPackId={selectedPackId} />}
      {activeNav === 'flashcards' && <FlashcardsPage initialPackId={selectedPackId} />}
      {activeNav === 'analytics' && <AnalyticsPage />}
      {activeNav === 'settings' && <SettingsPage />}
    </Layout>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <AppContent />
      </AuthProvider>
    </ToastProvider>
  );
}
