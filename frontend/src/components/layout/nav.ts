import {
  Activity, AppWindow, BarChart3, Bell, FileText, LayoutDashboard,
  Server, Settings, Siren, Users, type LucideIcon,
} from "lucide-react";

export type NavItem = { label: string; href: string; icon: LucideIcon; ready?: boolean };

// One list drives the sidebar on desktop and the slide-out menu on mobile.
// Set `ready: true` when a page is built; until then it shows "Soon".
export const navSections: { title: string; items: NavItem[] }[] = [
  {
    title: "Monitor",
    items: [
      { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard, ready: true },
      { label: "Servers", href: "/servers", icon: Server, ready: true },
      { label: "Applications", href: "/applications", icon: AppWindow, ready: true },
      { label: "Uptime", href: "/uptime", icon: Activity, ready: true },
    ],
  },
  {
    title: "Respond",
    items: [
      { label: "Alerts", href: "/alerts", icon: Bell, ready: true },
      { label: "Incidents", href: "/incidents", icon: Siren, ready: true },
      { label: "Logs", href: "/logs", icon: FileText, ready: true },
      { label: "Analytics", href: "/analytics", icon: BarChart3, ready: true },
    ],
  },
  {
    title: "Workspace",
    items: [
      { label: "Team", href: "/team", icon: Users, ready: true },
      { label: "Settings", href: "/settings", icon: Settings, ready: true },
    ],
  },
];
