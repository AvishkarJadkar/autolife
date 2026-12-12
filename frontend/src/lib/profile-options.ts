import type { FocusArea, Lifestyle } from "@/types";

export const LIFESTYLES: { value: Lifestyle; label: string; description: string }[] = [
  { value: "student", label: "Student", description: "Classes, assignments, exams" },
  { value: "professional", label: "Professional", description: "Meetings, projects, deadlines" },
  { value: "founder", label: "Founder", description: "Building a company" },
  { value: "freelancer", label: "Freelancer", description: "Clients and deliverables" },
  { value: "executive", label: "Executive", description: "Leading teams, packed calendar" },
  { value: "personal", label: "Personal life", description: "Home, health, family" },
  { value: "other", label: "Something else", description: "A mix of everything" },
];

export const FOCUS_AREAS: { value: FocusArea; label: string }[] = [
  { value: "work", label: "Work" },
  { value: "study", label: "Study" },
  { value: "career", label: "Career" },
  { value: "health", label: "Health" },
  { value: "fitness", label: "Fitness" },
  { value: "mindfulness", label: "Mindfulness" },
  { value: "finance", label: "Finance" },
  { value: "learning", label: "Learning" },
  { value: "creativity", label: "Creativity" },
  { value: "relationships", label: "Relationships" },
  { value: "family", label: "Family" },
  { value: "side_projects", label: "Side projects" },
];

export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
