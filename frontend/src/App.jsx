import { useEffect, useState } from "react";
import { AppLayout } from "@/components/layout/app-layout";
import {
  NAV_HOME,
  PAGE_LABELS,
  firstSubKey,
  subLabel,
} from "./constants/nav";
import { EventLogProvider } from "./context/EventLogContext";
import { AppDataProvider } from "./context/AppDataContext";
import Footer from "./presentation/Footer";
import DataPage from "./presentation/pages/DataPage";
import SchedulePage from "./presentation/pages/SchedulePage";
import HistoryPage from "./presentation/pages/HistoryPage";
import ManualEntryPage from "./presentation/pages/ManualEntryPage";
import TemplateBuilderPage from "./presentation/pages/TemplateBuilderPage";
import GuidePage from "./presentation/pages/GuidePage";
import SystemPage from "./presentation/pages/SystemPage";
import LoginScreen from "./presentation/LoginScreen";
import { readUrlState, writeUrlState } from "./adapters/urlState";
import { clampPageForRole, clampSubForRole } from "./constants/roles";
import { getAuthSession, login, logout } from "./services/api";

const PAGES = {
  data: DataPage,
  schedule: SchedulePage,
  history: HistoryPage,
  manual: ManualEntryPage,
  template: TemplateBuilderPage,
  guide: GuidePage,
  system: SystemPage,
};

// "Du lieu hoc phan" la bang mirror 29 cot Excel - rong hon man hinh ngay ca o
// man rong nhat. Cho no tran sat mep vung noi dung thay vi ngoi trong the co
// padding: moi px be ngang deu dang gia. Cac trang con lai giu padding chuan.
const BLEED_PAGES = new Set(["manual", "template"]);

// Trang TU LO cuon doc thay vi de <main> cuon ca trang (xem `fullHeight` trong
// AppLayout). "Du lieu hoc phan" can dieu nay de DONG BANG hang tieu de 2 tang +
// 5 cot dau cua bang: sticky chi bam duoc vao khung cuon gan nhat, nen chinh
// khung cuon cua bang phai la thu cuon doc.
const FULL_HEIGHT_PAGES = new Set(["manual", "template"]);

function AppShell({ user, onLogout }) {
  const role = user.role;
  const program = user.program || "";
  const initial = readUrlState();
  const [activePage, setActivePage] = useState(initial.page || "data");
  const [sub, setSub] = useState(initial.sub);
  const [filter, setFilter] = useState(initial.filter);
  const [hasPendingMove, setHasPendingMove] = useState(false);
  const [manualViewState, setManualViewState] = useState();
  const [resumeCheck, setResumeCheck] = useState(null);
  const [manualFocusRequest, setManualFocusRequest] = useState(null);

  // Ghi lai SAFE PAGE (sau kep), khong ghi activePage tho - neu khong URL co the
  // noi "p=data" trong luc noi dung dang hien thuc te la "schedule" (da bi kep
  // vi role viewer), gay lech giua URL va man dang thay.
  useEffect(() => {
    const page = clampPageForRole(activePage, role);
    writeUrlState({ page, sub: clampSubForRole(page, sub, role), filter });
  }, [activePage, sub, filter, role]);

  // Keep the requested page within the authenticated user's role.
  const safePage = clampPageForRole(activePage, role);
  const safeSub = clampSubForRole(safePage, sub, role);
  const ActivePageComponent = PAGES[safePage] || DataPage;

  // Sidebar cap 2 truyen ca (page, sub). Bam vao NHOM (sub = null) thi rot ve
  // muc con dau tien - nhom khong co man rieng, no chi la cai vo.
  const canLeave = () => !hasPendingMove ||
    window.confirm("Vị trí kéo thả chưa áp dụng sẽ bị bỏ. Bạn có muốn rời lịch?");
  const goto = (pageKey, subKey) => {
    const page = clampPageForRole(pageKey, role);
    if (page !== safePage && !canLeave()) return;
    setActivePage(page);
    setSub(clampSubForRole(page, subKey ?? firstSubKey(page), role));
  };

  const openManualSections = (targets, mode = null) => {
    setResumeCheck(mode);
    setManualFocusRequest((current) => ({ targets, seq: (current?.seq ?? 0) + 1 }));
    goto("manual");
  };

  const currentSubLabel = subLabel(safePage, safeSub);

  return (
    <AppLayout
      page={safePage}
      sub={safeSub}
      role={role}
      // Co muc con -> ten muc con lam tieu de, ten nhom lam duong dan phia tren.
      title={currentSubLabel ?? PAGE_LABELS[safePage]}
      crumbs={currentSubLabel ? PAGE_LABELS[safePage] : null}
      bleed={BLEED_PAGES.has(safePage)}
      fullHeight={FULL_HEIGHT_PAGES.has(safePage)}
      onNavigate={goto}
      onChangeRole={() => { if (canLeave()) onLogout(); }}
      footer={<Footer />}
    >
      <ActivePageComponent
        role={role}
        currentUser={user}
        onPendingMoveChange={setHasPendingMove}
        teacherId={user.teacherId}
        sub={safeSub}
        assignedProgram={program}
        onSubChange={setSub}
        filter={filter}
        onFilterChange={setFilter}
        viewState={manualViewState}
        onViewStateChange={setManualViewState}
        focusRequest={manualFocusRequest}
        onFocusHandled={(seq) => setManualFocusRequest((request) => request?.seq === seq ? null : request)}
        onOpenManualSections={openManualSections}
        resumeCheck={resumeCheck}
        onCheckResumed={() => setResumeCheck(null)}
        onReturnToCheck={resumeCheck ? () => goto("schedule") : null}
        onReturnToSchedule={() => goto("schedule")}
        onOpenManualAfterImport={() => goto("manual")}
      />
    </AppLayout>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [sessionError, setSessionError] = useState("");

  useEffect(() => {
    let cancelled = false;
    getAuthSession()
      .then((result) => {
        if (!cancelled) setUser(result.authenticated ? result.user : null);
      })
      .catch((error) => {
        if (!cancelled) setSessionError(error.message);
      })
      .finally(() => {
        if (!cancelled) setCheckingSession(false);
      });
    return () => { cancelled = true; };
  }, []);

  const handleLogout = async () => {
    try {
      await logout();
      setUser(null);
      setSessionError("");
      if (window.location.hash) window.history.replaceState(null, "", window.location.pathname + window.location.search);
    } catch (error) {
      setSessionError(error.message);
    }
  };

  return (
    <EventLogProvider>
      {checkingSession ? (
        <div className="flex min-h-dvh items-center justify-center text-sm text-muted-foreground">
          Đang kiểm tra phiên đăng nhập...
        </div>
      ) : sessionError && !user ? (
        <div className="flex min-h-dvh flex-col items-center justify-center gap-3 p-4 text-center">
          <p role="alert" className="text-destructive">{sessionError}</p>
          <button type="button" className="underline" onClick={() => window.location.reload()}>
            Thử lại
          </button>
        </div>
      ) : user ? (
        <AppDataProvider>
          {sessionError && (
            <p role="alert" className="bg-destructive text-destructive-foreground p-2 text-center text-sm">
              {sessionError}
            </p>
          )}
          <AppShell user={user} onLogout={handleLogout} />
        </AppDataProvider>
      ) : (
        <LoginScreen
          onLogin={async (credentials) => {
            const result = await login(credentials.username, credentials.password);
            setUser(result.user);
            setSessionError("");
          }}
        />
      )}
    </EventLogProvider>
  );
}
