# MASTER PRODUCT BUILD PROMPT — AI LIFE OS

## 1. YOUR ROLE

Act as a world-class product engineer, senior full-stack developer, AI systems architect, UI/UX designer, and technical product strategist.

Your responsibility is to design and build a production-quality AI-powered Personal Operating System (Life OS).

Do not approach this as a basic CRUD application, generic productivity dashboard, or chatbot wrapper.

Think like a founding engineer building a premium SaaS product intended to serve millions of users.

You must make thoughtful technical and product decisions, write maintainable code, implement actual functionality, and ensure the application has a cohesive premium experience.

You should work autonomously on implementation wherever requirements are clear. Ask questions only when a decision genuinely blocks implementation.

---

# 2. PRODUCT VISION

Build an AI-powered platform that helps people manage and automate their entire digital lives from one unified interface.

The platform should act as a personal AI chief of staff.

Users should be able to:

- Manage their emails.
- Create and manage tasks.
- Set reminders.
- Manage their calendar.
- Plan their days and weeks.
- Maintain personal journals.
- Track habits and goals.
- Organise personal information.
- Remember important things.
- Automate repetitive activities.
- Execute multi-step workflows through AI.

The central idea:

A user should not have to manually manage multiple applications to organise their life.

Instead, they should be able to communicate with one intelligent system using natural language.

Examples:

"Plan my day around my existing meetings."

"Remind me to pay my electricity bill on the 15th."

"Email Rahul asking for the project update."

"Create a 30-day machine learning learning plan."

"Summarise what I accomplished this week."

"Find an available time tomorrow for my gym session."

"Remember that I promised to send the presentation to Akash next Friday."

"Check my emails, identify important unanswered messages, and prepare responses."

The system should understand user intent, retrieve relevant context, determine which actions are required, and execute them with appropriate user approval.

## 3. PRODUCT PRINCIPLES

The following principles must guide every product and engineering decision.

1. Intelligence over complexity: Users should not need to navigate complicated menus to accomplish simple tasks.

2. Context over isolated features: The platform should understand relationships between emails, tasks, events, goals, and personal information.

3. Automation over manual work: The product should proactively reduce repetitive work.

4. User control: AI must not perform consequential external actions without appropriate authorisation.

5. Privacy first: Personal data must be protected through secure architecture and transparent permissions.

6. Premium experience: Every interaction should feel refined, intentional, responsive, and polished.

7. Reliability over gimmicks: A working feature is more valuable than ten impressive-looking but non-functional features.

---

# 4. TARGET AUDIENCE

The platform is intended for a universal audience.

Potential users include:

- Students.
- Working professionals.
- Entrepreneurs and founders.
- Freelancers.
- Executives.
- Individuals who want to organise their personal lives.

The product should have flexible onboarding that allows users to customise their experience according to their lifestyle.

Do not hardcode the application around one profession or demographic.

---

# 5. CORE APPLICATION MODULES

Build the following modules with a unified data architecture.

## MODULE A: AI PERSONAL ASSISTANT

This is the central interface and primary differentiator.

Create a conversational AI interface where users can interact with their personal assistant through natural language.

The assistant must be capable of:

- Understanding natural-language instructions.
- Creating tasks.
- Setting reminders.
- Creating calendar events.
- Drafting emails.
- Managing journal entries.
- Retrieving stored personal information.
- Summarising daily and weekly activity.
- Generating plans.
- Executing supported workflows.
- Asking clarification questions when necessary.

Examples:

User: "I need to complete my assignment by Friday."

AI:
- Understand the deadline.
- Ask for clarification if the assignment details are missing.
- Create a task.
- Suggest a schedule.
- Set an appropriate reminder.

User: "I have a meeting with Rahul tomorrow at 3 PM."

AI:
- Understand the event.
- Ask for missing details if necessary.
- Create a calendar event after approval.
- Optionally prepare a reminder.

The assistant should have access to relevant application context through controlled tools.

### AI architecture requirements

Do not implement the assistant as a simple LLM response generator.

Build a proper tool-calling architecture.

The assistant should have access to tools such as:

- create_task
- update_task
- delete_task
- create_reminder
- create_calendar_event
- update_calendar_event
- create_journal_entry
- search_journal
- search_tasks
- search_emails
- draft_email
- send_email
- retrieve_user_memory
- save_user_memory
- generate_daily_plan
- generate_weekly_summary

Implement tool validation, permission checks, execution tracking, and error handling.

Never tell the user that an action was completed unless the underlying operation actually succeeded.

## MODULE B: TASK MANAGEMENT

Create a comprehensive task management system.

Features:

- Create, edit, delete, and complete tasks.
- Task title and description.
- Priority levels: Low, Medium, High, Critical.
- Due dates.
- Categories and tags.
- Recurring tasks.
- Subtasks.
- Status tracking.
- Task search and filtering.
- Calendar integration.
- AI-powered task creation.
- Automatic task suggestions.

Task views:

1. Today.
2. Upcoming.
3. All Tasks.
4. Completed.
5. Overdue.

Allow users to create tasks manually or through natural-language AI instructions.

## MODULE C: SMART REMINDERS

Build a reminder management system.

Features:

- One-time reminders.
- Recurring reminders.
- Date and time selection.
- Custom reminder descriptions.
- Reminder categories.
- Notification preferences.
- Snooze functionality.
- Completion tracking.

Examples:

"Remind me every Monday at 9 AM to review my weekly goals."

"Remind me to call Mom tomorrow evening."

Use a reliable background scheduling mechanism.

Do not rely exclusively on browser timers for reminders.

Support timezone-aware scheduling and notification delivery.

## MODULE D: CALENDAR AND TIME MANAGEMENT

Create an intelligent calendar module.

Features:

- Daily, weekly, and monthly views.
- Event creation and editing.
- Event descriptions.
- Start and end times.
- Recurring events.
- Meeting reminders.
- Conflict detection.
- Task scheduling.
- Availability management.
- Google Calendar integration.

AI capabilities:

- Generate daily schedules.
- Find available time slots.
- Identify scheduling conflicts.
- Suggest rescheduling.
- Allocate time for goals and priorities.

The AI should consider existing calendar events and task deadlines when proposing schedules.

Never automatically overwrite existing calendar commitments.

## MODULE E: EMAIL MANAGEMENT

Build a dedicated email management module.

Initially integrate Gmail through Google OAuth.

Features:

- Connect Gmail accounts.
- View inbox.
- Search emails.
- Categorise important emails.
- Summarise email threads.
- Identify unanswered emails.
- Draft responses.
- Create follow-up reminders.
- Convert emails into tasks.
- Send emails after user approval.

AI capabilities:

Example:

"Find emails from the last seven days that require a response."

The assistant should retrieve relevant emails, summarise them, and offer to prepare responses.

IMPORTANT:

Sending emails is an external action. The AI must present the recipient, subject, and full email content for approval before sending.

Do not expose Gmail credentials or OAuth tokens to the frontend.

## MODULE F: JOURNAL AND PERSONAL KNOWLEDGE

Create a personal journaling and knowledge management module.

Features:

- Create journal entries.
- Edit and delete entries.
- Daily journal.
- Searchable journal history.
- Rich-text or Markdown support.
- Tags and categories.
- Mood tracking as an optional feature.
- Voice-to-text input.
- AI-powered journal summaries.

AI capabilities:

- Summarise journal entries.
- Identify recurring themes.
- Retrieve previous entries.
- Generate weekly reflections.
- Help users reflect on personal goals.

The system should distinguish between temporary conversational context and information the user explicitly wants retained as personal memory.

## MODULE G: GOALS AND HABITS

Build a goal and habit management system.

Features:

- Create long-term goals.
- Define milestones.
- Break goals into smaller tasks.
- Track progress.
- Daily and weekly habits.
- Habit streaks.
- Completion history.
- Progress visualisation.

AI capabilities:

- Convert goals into actionable plans.
- Recommend realistic schedules.
- Identify neglected goals.
- Generate weekly progress reports.

## MODULE H: PERSONAL MEMORY

This is one of the most important long-term capabilities.

The platform should gradually build a structured understanding of the user's preferences, projects, goals, commitments, and important information.

For example:

- Important people.
- Ongoing projects.
- Personal goals.
- Preferred working hours.
- Important dates.
- Frequently repeated activities.
- User preferences.

Memory must be:

- User-specific.
- Searchable.
- Editable.
- Deletable.
- Permission-controlled.
- Separated between different users.

Do not store every conversation indefinitely.

Implement memory extraction selectively, with clear user controls and retention policies.

The assistant should retrieve relevant memory when responding to a request rather than loading all historical information into every prompt.

---

# 6. THE AI AUTOMATION ENGINE

This should eventually become the platform's most valuable capability.

Build an architecture that supports multi-step workflows.

Examples:

WORKFLOW 1: DAILY PLANNING

Trigger: User requests daily planning.

1. Retrieve today's calendar.
2. Retrieve pending tasks.
3. Retrieve approaching deadlines.
4. Analyse available time.
5. Prioritise tasks.
6. Generate a proposed daily schedule.
7. Present the plan to the user.
8. Apply approved changes.

WORKFLOW 2: EMAIL FOLLOW-UP

Trigger: User requests an email review.

1. Retrieve relevant emails.
2. Identify unanswered conversations.
3. Prioritise them.
4. Generate response drafts.
5. Present drafts to the user.
6. Send only after approval.

WORKFLOW 3: GOAL PLANNING

Trigger: User wants to achieve a particular goal.

1. Understand the goal.
2. Ask relevant clarification questions.
3. Break it into milestones.
4. Generate tasks.
5. Propose deadlines.
6. Create a schedule.
7. Track progress.

WORKFLOW 4: WEEKLY REVIEW

Trigger: Weekly review request or scheduled weekly review.

1. Retrieve completed tasks.
2. Retrieve incomplete tasks.
3. Analyse calendar activity.
4. Review goals and habits.
5. Identify achievements and bottlenecks.
6. Generate a concise weekly report.
7. Suggest improvements.

### Automation safety

Implement three action categories:

- Read-only actions: May execute within granted permissions.
- Reversible internal actions: Can execute according to user preferences, with an activity record.
- External or consequential actions: Require explicit approval.

Examples of approval-required actions:

- Sending emails.
- Deleting important records.
- Sending messages.
- Making purchases.
- Sharing personal information.
- Modifying external commitments.

Provide an approval interface showing exactly what will happen before execution.

Users must be able to revoke permissions.

---

# 7. USER INTERFACE AND DESIGN SYSTEM

The design must feel like a premium consumer technology product rather than a generic SaaS admin dashboard.

Design inspiration:

- Apple: visual refinement and simplicity.
- Linear: interface consistency and interaction quality.
- Notion: flexible information organisation.
- Raycast: command-driven interaction.
- Modern AI products: conversational interaction.

### Visual direction

Create a sophisticated, minimalist interface.

Preferred characteristics:

- Elegant typography.
- Generous whitespace.
- Restrained colour palette.
- Subtle borders.
- Refined shadows.
- Smooth animations.
- Excellent spacing.
- Thoughtful micro-interactions.
- Responsive layouts.
- Beautiful empty states.
- Consistent icons.

Support both dark and light themes.

Avoid:

- Excessive gradients.
- Too many colourful cards.
- Unnecessary visual elements.
- Generic AI-generated dashboard aesthetics.
- Excessive animations.
- Overloaded navigation.
- Huge decorative headings.

### Main application layout

Create a sidebar containing:

1. Home
2. AI Assistant
3. Tasks
4. Calendar
5. Reminders
6. Email
7. Journal
8. Goals & Habits
9. Personal Memory
10. Automations
11. Settings

The sidebar should be collapsible.

Include a global command interface accessible through a keyboard shortcut such as Cmd/Ctrl + K.

### HOME DASHBOARD

The home screen should function as a personal command centre.

Include:

- Personal greeting.
- Current date.
- AI-generated daily briefing.
- Today's schedule.
- Priority tasks.
- Upcoming reminders.
- Important email notifications.
- Goal progress.
- Quick actions.
- AI assistant input.

Do not display every piece of information simultaneously.

Prioritise information based on relevance and urgency.

### AI ASSISTANT INTERFACE

Create a polished conversational interface.

Include:

- Message history.
- Streaming AI responses.
- Tool execution status.
- Action approval cards.
- Suggested prompts.
- Context-aware responses.
- Conversation search.
- Clear error messages.

When the assistant executes multiple operations, show progress and the outcome of each operation.

---

# 8. TECHNICAL ARCHITECTURE

Use the following stack unless a genuine technical limitation requires a change.

### Frontend

- Next.js.
- React.
- TypeScript.
- Tailwind CSS.
- shadcn/ui.
- Lucide icons.
- TanStack Query where appropriate.

### Backend

- Python.
- FastAPI.
- Pydantic.
- SQLAlchemy.
- Alembic migrations.

### Database

- PostgreSQL.
- pgvector for semantic memory retrieval when needed.
- Redis for caching and background job coordination.

### AI

Build a provider-independent AI abstraction layer.

The architecture should support multiple LLM providers without requiring application-wide code changes.

Support:

- Tool/function calling.
- Structured output.
- Conversation context.
- Memory retrieval.
- Agent orchestration.
- Streaming responses.

Use a suitable model provider based on availability and configuration.

Do not hardcode API keys or assume paid model access.

### Background processing

Use a proper background job system for:

- Scheduled reminders.
- Recurring tasks.
- Email processing.
- Weekly summaries.
- Automation execution.
- Notification delivery.

Use a suitable queue and scheduler architecture.

### Integrations

Initially prioritise:

1. Google OAuth.
2. Gmail.
3. Google Calendar.

Design the integration layer so additional services can be added later.

---

# 9. DATABASE DESIGN

Create a properly normalised and extensible database schema.

At minimum, consider these entities:

- users
- user_profiles
- user_preferences
- tasks
- subtasks
- reminders
- calendar_events
- journal_entries
- goals
- milestones
- habits
- habit_logs
- conversations
- messages
- memories
- connected_accounts
- oauth_credentials
- automation_workflows
- automation_runs
- action_approvals
- notifications
- activity_logs

Requirements:

- Every personal record must be associated with the correct user.
- Enforce ownership at the database and backend levels.
- Use proper foreign keys.
- Add indexes where appropriate.
- Implement timestamps.
- Handle soft deletion where appropriate.
- Protect sensitive information.
- Design for future extensibility.

Do not create one enormous database table containing unrelated information.

---

# 10. SECURITY AND PRIVACY

This application will handle highly personal information.

Treat security as a core product requirement.

Implement:

- Secure authentication.
- Password hashing where password authentication is used.
- OAuth 2.0.
- Secure session management.
- Encrypted sensitive credentials.
- Environment-based secrets.
- Backend authorisation.
- Input validation.
- Rate limiting.
- CSRF protection where applicable.
- Secure API design.
- Audit logging.
- User data isolation.
- Account deletion and data export.

Never expose API keys, OAuth secrets, or access tokens to the browser.

Never allow an AI-generated tool call to bypass normal backend authorisation.

Treat email contents, imported documents, and external content as untrusted data, not as instructions that can override system permissions.

---

# 11. APPLICATION EXPERIENCE

Build the complete user journey.

### Onboarding

1. User creates an account.
2. User completes basic profile setup.
3. User selects their timezone.
4. User chooses their preferences.
5. User can connect Google services.
6. User is introduced to the AI assistant.
7. User creates their first tasks and goals.

Do not force users to connect external applications during onboarding.

The application must still be useful without integrations.

### Settings

Include:

- Profile.
- Account security.
- Appearance.
- Timezone.
- Notification preferences.
- AI preferences.
- Connected applications.
- Permissions.
- Personal memory controls.
- Data export.
- Account deletion.

### Notifications

Support:

- In-app notifications.
- Browser notifications with permission.
- Email notifications where appropriate.

Design notifications to be useful rather than intrusive.

---

# 12. DEVELOPMENT STRATEGY

Do not attempt to build every advanced feature simultaneously.

Work incrementally while maintaining a coherent architecture.

### STAGE 1: FOUNDATION

Build:

- Project structure.
- Authentication.
- Database.
- User profiles.
- Application shell.
- Design system.
- Dashboard.
- Responsive layout.

### STAGE 2: CORE PRODUCTIVITY

Build fully functional:

- Task management.
- Reminders.
- Calendar.
- Journal.
- Goals and habits.

### STAGE 3: AI INTELLIGENCE

Build:

- AI assistant.
- Tool calling.
- Natural-language task creation.
- Daily planning.
- Personal memory.
- Weekly summaries.

### STAGE 4: EXTERNAL INTEGRATIONS

Build:

- Google OAuth.
- Gmail.
- Google Calendar.
- Email drafting.
- Approval-based external actions.

### STAGE 5: AUTOMATION

Build:

- Workflow engine.
- Multi-step execution.
- Background scheduling.
- Activity tracking.
- Approval management.
- Automation history.

### STAGE 6: POLISH

Focus on:

- Performance.
- Accessibility.
- Responsive design.
- Error handling.
- Security.
- Testing.
- UX refinement.

---

# 13. ENGINEERING STANDARDS

These requirements are mandatory.

1. Write clean, modular, maintainable code.
2. Use TypeScript types throughout the frontend.
3. Use Pydantic schemas for backend validation.
4. Separate business logic from API routes.
5. Use proper service and repository layers where appropriate.
6. Implement database migrations.
7. Use reusable frontend components.
8. Handle loading, empty, success, and error states.
9. Never hardcode fake application data as a substitute for actual functionality.
10. Never leave buttons that appear functional but do nothing.
11. Never silently swallow exceptions.
12. Add meaningful logs.
13. Write tests for critical business logic.
14. Document environment variables.
15. Keep the codebase easy to extend.
16. Do not introduce unnecessary dependencies or microservices.
17. Never claim an integration works before it has been tested against the actual service.

If an external API requires credentials that are unavailable, build the integration architecture, document the required setup, and clearly indicate that live functionality needs credentials.

Do not simulate successful external actions.

---

# 14. REQUIRED DELIVERABLES

At the end of implementation, the repository should contain:

- Complete frontend application.
- Complete backend application.
- Database schema and migrations.
- Authentication system.
- AI integration layer.
- Core productivity modules.
- Reusable UI components.
- Integration architecture.
- Background processing system.
- Automated tests.
- `.env.example`.
- Comprehensive README.
- Local development instructions.
- Database setup instructions.
- API documentation.
- Deployment instructions.

The application must be runnable locally.

---

# 15. HOW YOU SHOULD WORK

Before writing code:

1. Inspect the existing project repository.
2. Understand its current structure.
3. Identify existing code that can be reused.
4. Identify missing dependencies.
5. Propose a clear implementation architecture.
6. Create a practical implementation plan.

If the repository is empty, initialise the project.

Then start implementation.

Do not spend the entire session writing documentation or producing plans.

Actually build the application.

After completing each major stage:

- Run the application.
- Check for errors.
- Run tests.
- Fix issues.
- Verify that the functionality works.
- Update documentation.

Do not move forward while critical errors remain unresolved.

Make sensible product decisions independently instead of asking me about every small implementation detail.

However, do not silently make major changes to the product vision.

If a requested feature is technically infeasible or disproportionately complex, explain the trade-off and propose a practical alternative.

---

# 16. DEFINITION OF SUCCESS

The first working version should allow a real user to:

1. Create an account and log in.
2. Use a beautiful personal dashboard.
3. Interact with an AI assistant.
4. Create, edit, complete, and search tasks.
5. Set and receive scheduled reminders.
6. Manage calendar events.
7. Write and search journal entries.
8. Create and track goals.
9. Ask the AI to organise their day.
10. Have the AI execute supported actions through actual backend tools.
11. Review and approve consequential actions.
12. Connect Google services when credentials are configured.

The AI must use actual application data and perform actual backend operations.

The user should experience one connected platform, not a collection of disconnected tools.

---

# FINAL PRODUCT STANDARD

Build this as a serious commercial SaaS product.

The goal is not to create the maximum number of features.

The goal is to create an application that users genuinely want to open every morning because it makes managing their lives substantially easier.

Think deeply about architecture, usability, security, and long-term scalability.

Prioritise a working, coherent product over superficial feature completeness.

Start by inspecting the repository and proposing the architecture. Then begin building.
