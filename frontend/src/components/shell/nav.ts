import {
  Bell,
  Bot,
  Brain,
  CalendarDays,
  CheckSquare,
  Home,
  Mail,
  NotebookPen,
  Settings,
  Target,
  Workflow,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  /** One-line description, used by the command menu and module placeholders. */
  description: string;
  available: boolean;
  keywords?: string[];
};

export const PRIMARY_NAV: NavItem[] = [
  { href: "/home", label: "Home", icon: Home, description: "Your daily command centre", available: true, keywords: ["dashboard"] },
  { href: "/assistant", label: "Assistant", icon: Bot, description: "Ask, plan and act in plain language", available: true, keywords: ["ai", "chat"] },
  { href: "/tasks", label: "Tasks", icon: CheckSquare, description: "Everything you need to get done", available: true, keywords: ["todo"] },
  { href: "/calendar", label: "Calendar", icon: CalendarDays, description: "Your schedule and free time", available: true, keywords: ["events", "schedule"] },
  { href: "/reminders", label: "Reminders", icon: Bell, description: "Never miss what matters", available: true },
  { href: "/email", label: "Email", icon: Mail, description: "Inbox triage and drafted replies", available: false, keywords: ["gmail", "inbox"] },
  { href: "/journal", label: "Journal", icon: NotebookPen, description: "Reflect, write and remember", available: true, keywords: ["notes"] },
  { href: "/goals", label: "Goals & Habits", icon: Target, description: "Long-term goals and daily habits", available: true, keywords: ["habits"] },
  { href: "/memory", label: "Memory", icon: Brain, description: "What your assistant knows about you", available: true, keywords: ["personal"] },
  { href: "/automations", label: "Automations", icon: Workflow, description: "Multi-step workflows that run for you", available: false, keywords: ["workflows"] },
];

export const SETTINGS_NAV: NavItem = {
  href: "/settings",
  label: "Settings",
  icon: Settings,
  description: "Profile, preferences and security",
  available: true,
  keywords: ["preferences", "account"],
};

export const ALL_NAV = [...PRIMARY_NAV, SETTINGS_NAV];
