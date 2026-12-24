import EventLogPage from "./EventLogPage";
import SavedSchedulesPage from "./SavedSchedulesPage";

const PANES = {
  log: EventLogPage,
  saved: SavedSchedulesPage,
};

export default function HistoryPage({ role, sub }) {
  const Current = PANES[sub] ?? PANES.log;
  return <Current role={role} />;
}
