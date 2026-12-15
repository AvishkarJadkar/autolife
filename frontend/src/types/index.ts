import type { components, paths } from "./api.gen";

type Schemas = components["schemas"];

export type User = Schemas["UserOut"];
export type Profile = Schemas["ProfileOut"];
export type Preferences = Schemas["PreferencesOut"];
export type ProfileUpdate = Schemas["ProfileUpdate"];
export type PreferencesUpdate = Schemas["PreferencesUpdate"];
export type SessionInfo = Schemas["SessionOut"];
export type ActivityEntry = Schemas["ActivityOut"];
export type SignupRequest = Schemas["SignupRequest"];
export type LoginRequest = Schemas["LoginRequest"];

export type Lifestyle = NonNullable<ProfileUpdate["lifestyle"]>;
export type FocusArea = NonNullable<ProfileUpdate["focus_areas"]>[number];
export type Theme = NonNullable<PreferencesUpdate["theme"]>;

export type Page<T> = { items: T[]; total: number };

export type Task = Schemas["TaskOut"];
export type TaskCreate = Schemas["TaskCreate"];
export type TaskUpdate = Schemas["TaskUpdate"];
export type TaskCounts = Schemas["TaskCounts"];
export type TaskFacets = Schemas["TaskFacets"];
export type TaskCompleteResult = Schemas["TaskCompleteOut"];
export type Subtask = Schemas["SubtaskOut"];
export type Priority = Task["priority"];
export type TaskView = keyof TaskCounts;

export type Reminder = Schemas["ReminderOut"];
export type ReminderCreate = Schemas["ReminderCreate"];
export type ReminderUpdate = Schemas["ReminderUpdate"];
export type Notification = Schemas["NotificationOut"];
export type NotificationList = Schemas["NotificationList"];

export type CalendarEvent = Schemas["EventOut"];
export type EventCreate = Schemas["EventCreate"];
export type EventUpdate = Schemas["EventUpdate"];
export type EventSaveResult = Schemas["EventSaveOut"];
export type Occurrence = Schemas["Occurrence"];
export type FreeSlots = Schemas["FreeSlotsOut"];

export type JournalEntry = Schemas["JournalOut"];
export type JournalCreate = Schemas["JournalCreate"];
export type JournalUpdate = Schemas["JournalUpdate"];
export type JournalStats = Schemas["JournalStats"];

export type Goal = Schemas["GoalOut"];
export type GoalCreate = Schemas["GoalCreate"];
export type GoalUpdate = Schemas["GoalUpdate"];
export type Milestone = Schemas["MilestoneOut"];
export type Habit = Schemas["HabitOut"];
export type HabitCreate = Schemas["HabitCreate"];
export type HabitUpdate = Schemas["HabitUpdate"];

export type TodayOverview = Schemas["TodayOverview"];

export type AssistantStatus = Schemas["AssistantStatus"];
export type Conversation = Schemas["ConversationOut"];
export type ConversationDetail = Schemas["ConversationDetail"];
export type ChatMessage = Schemas["MessageOut"];
export type ToolExecution = Schemas["ToolExecutionOut"];
export type Approval = Schemas["ApprovalOut"];
export type Briefing = Schemas["BriefingOut"];

export type AutomationWorkflow = Schemas["WorkflowOut"];
export type AutomationKind = AutomationWorkflow["kind"];
export type AutomationSchedule = Schemas["ScheduleIn"];
export type AutomationRunBrief = Schemas["RunBrief"];
export type AutomationRun = Schemas["RunOut"];
export type WorkerStatus = Schemas["WorkerStatusOut"];
export type AutomationRunStep = Schemas["RunStepOut"];

export type Memory = Schemas["MemoryOut"];
export type MemoryList = Schemas["MemoryList"];
export type MemoryCreate = Schemas["MemoryCreate"];
export type MemoryUpdate = Schemas["MemoryUpdate"];
export type MemoryKind = NonNullable<MemoryCreate["kind"]>;

export type Integrations = Schemas["IntegrationsOut"];
export type GoogleIntegration = Schemas["GoogleIntegrationOut"];
export type GoogleAccount = Schemas["GoogleAccountOut"];
export type GoogleFeature = Schemas["GoogleConnectIn"]["features"][number];
export type CalendarSyncResult = Schemas["CalendarSyncOut"];

export type EmailView = "inbox" | "needs_reply" | "sent" | "all";
export type ThreadList = Schemas["ThreadListOut"];
export type ThreadSummary = Schemas["ThreadSummaryOut"];
export type ThreadDetail = Schemas["ThreadDetailOut"];
export type EmailMessage = Schemas["EmailMessageOut"];
export type ThreadSummaryText = Schemas["ThreadSummaryTextOut"];
export type SendEmail = Schemas["SendEmailIn"];

export type AISettings = Schemas["AISettingsOut"];
export type AIModelInput = Schemas["AIModelIn"];
export type AITestResult = Schemas["AITestOut"];

export type PermissionMode = Schemas["ToolPermissionOut"]["mode"];
export type ToolPermission = Schemas["ToolPermissionOut"];
export type Permissions = Schemas["PermissionsOut"];
export type PermissionChange = Schemas["PermissionChangeOut"];
export type ActivityItem = Schemas["ActivityItem"];
export type ActivityPage = Schemas["ActivityPage"];
export type ActivityCategory = NonNullable<
  NonNullable<paths["/api/v1/activity"]["get"]["parameters"]["query"]>["category"]
>;
