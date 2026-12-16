import SystemConfigPage from "./SystemConfigPage";
import UserManagementPage from "./UserManagementPage";

const PANES = {
  config: SystemConfigPage,
  users: UserManagementPage,
};

export default function SystemPage({ role, sub, currentUser }) {
  const Current = PANES[sub] ?? PANES.config;
  return <Current role={role} currentUser={currentUser} />;
}
