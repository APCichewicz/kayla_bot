# Monolith Todo Bot

A Discord bot that integrates with [Vikunja](https://vikunja.io/) to manage your todos through conversational flows and sends automated reminders for upcoming and overdue tasks.

## Overview

This single-user bot allows you to manage your Vikunja todos directly from Discord through interactive conversations. It runs scheduled jobs to send proactive reminders about tasks that are due soon or overdue.

## Features

- **Conversational Interface**: Interactive prompts guide you through creating, updating, and managing todos
- **Quick Actions**: Instant list and complete commands without prompts
- **Automated Reminders**: Scheduled notifications for:
  - Tasks due in 5 minutes
  - Tasks due in 6 minutes to 1 hour
  - Tasks overdue from today
  - Tasks due today (more than 1 hour away)
  - Tasks due tomorrow
  - Tasks overdue from yesterday
- **Quiet Hours**: No reminders sent between midnight and 7am
- **Smart Filtering**: Reminders avoid overlap between time windows
- **Timeout Protection**: Conversations auto-expire after 60 seconds of inactivity

## Architecture

The application follows a layered architecture with conversational flow management:

```
┌─────────────────┐
│  Discord User   │ (Single user only)
└────────┬────────┘
         │ !todo
         ▼
┌─────────────────────┐
│    DiscordBot       │  ← Main entry, handles Discord events
└─────────┬───────────┘
          │
          ├─────────────────────┬──────────────────┐
          ▼                     ▼                  ▼
┌──────────────────┐  ┌──────────────────┐  ┌─────────────────┐
│ConversationHandler│  │  TodoService     │  │MessageFormatter │
│(Interactive flow)│  │(Business logic)  │  │(Format output)  │
└──────────────────┘  └────────┬─────────┘  └─────────────────┘
                               │
                    ┌──────────┴──────────┐
                    ▼                     ▼
          ┌──────────────┐      ┌─────────────────┐
          │VikunjaClient │      │ReminderScheduler│
          │  (API calls) │      │   (Cron jobs)   │
          └──────────────┘      └────────┬────────┘
                                         │
                                         ▼
                                ┌─────────────────┐
                                │ ReminderService │
                                │  (Check todos)  │
                                └─────────────────┘
```

## Component Breakdown

### Core Components

#### 1. **DiscordBot** (`discord_bot.py`)
- Main Discord client that receives messages and events
- Manages conversational state
- Routes messages to conversation handler
- Executes completed actions via TodoService
- Sends reminder DMs to user

#### 2. **ConversationHandler** (`conversation_handler.py`)
- Manages interactive conversational flows
- Tracks conversation state per user
- Handles input validation with re-prompts
- Supports mid-flow cancellation ("cancel")
- Auto-expires conversations after 60 seconds
- Provides quick actions (list, complete)

#### 3. **MessageFormatter** (`message_formatter.py`)
- Formats todos as Discord embeds
- Creates reminder notifications with appropriate styling
- Handles error and success messages
- Converts timestamps to user-friendly formats

### Service Layer

#### 4. **TodoService** (`todo_service.py`)
- Business logic for todo operations
- Validates input data
- Coordinates between Discord and Vikunja
- Handles CRUD operations for todos

#### 5. **ReminderService** (`reminder_service.py`)
- Determines which reminders to send
- Queries todos based on smart time windows
- Filters tasks to avoid duplicate reminders
- Respects quiet hours (midnight-7am)

#### 6. **ReminderScheduler** (`reminder_scheduler.py`)
- Manages cron jobs for periodic reminder checks
- Three schedules: 5-minute, hourly, daily
- Triggers reminder service and sends notifications
- Uses APScheduler for job management

### Data Layer

#### 7. **VikunjaClient** (`vikunja_client.py`)
- HTTP client for Vikunja REST API
- Handles authentication and token management
- Performs CRUD operations on tasks
- Queries tasks by date ranges and filters

### Models

#### 8. **Models** (`models.py`)
Contains data classes:
- **Todo**: Represents a task with title, description, due date, priority, status
- **Enums**: TodoStatus, TodoPriority, ReminderType

#### 9. **Config** (`config.py`)
- Centralized configuration management
- Loads settings from environment variables
- Single user credentials for Vikunja
- Reminder schedules and quiet hours

## Data Flow

### Interactive Todo Creation

```
User: "!todo"
  │
  ▼
DiscordBot: "What would you like to do? 1) Create 2) List 3) Update 4) Delete 5) Complete"
  │
  ▼
User: "1" (or "create")
  │
  ▼
ConversationHandler (state: AWAITING_TITLE)
  │
  ▼
DiscordBot: "What's the title of your todo?"
  │
  ▼
User: "Buy groceries"
  │
  ▼
ConversationHandler (stores title, state: AWAITING_DESCRIPTION)
  │
  ▼
DiscordBot: "Add a description? (or type 'skip')"
  │
  ▼
User: "Milk, eggs, bread"
  │
  ▼
ConversationHandler (stores description, state: AWAITING_DUE_DATE)
  │
  ▼
DiscordBot: "When is this due? Examples: 'tomorrow 2pm', 'in 3 hours', '2024-12-25'"
  │
  ▼
User: "tomorrow 2pm"
  │
  ▼
ConversationHandler (parses & stores date, state: AWAITING_PRIORITY)
  │
  ▼
DiscordBot: "What priority? (low/medium/high/urgent)"
  │
  ▼
User: "high"
  │
  ▼
ConversationHandler (state: COMPLETED)
  │
  ▼
DiscordBot.execute_action()
  │
  ▼
TodoService.create_todo(title="Buy groceries", description="...", due_date=..., priority=HIGH)
  │
  ▼
VikunjaClient.create_task() → POST to Vikunja API
  │
  ▼
MessageFormatter.format_success()
  │
  ▼
DiscordBot sends "✅ Todo created successfully!"
```

### Sending Reminders

```
Cron job triggers (every 5 minutes)
  │
  ▼
ReminderScheduler._check_5min_reminders()
  │
  ├─▶ Check if quiet hours (midnight-7am) → exit if true
  │
  ▼
ReminderService.get_tasks_due_in_5_minutes()
  │
  ├─▶ VikunjaClient.get_tasks_due_between(now, now+5min)
  │
  ▼
Returns: [todo1, todo2, ...]
  │
  ▼
If todos found:
  ├─▶ MessageFormatter.format_reminder(todos, ReminderType.DUE_IN_5MIN)
  ├─▶ DiscordBot.send_reminder() → DM to user
  └─▶ Done (no tracking needed, cron manages timing)

──────────────────────────────────────────────────

Cron job triggers (every hour)
  │
  ▼
ReminderScheduler._check_hourly_reminders()
  │
  ├─▶ Check if quiet hours → exit if true
  │
  ▼
ReminderService.get_tasks_for_hourly_reminder()
  │
  ├─▶ VikunjaClient.get_tasks_due_between(now+5min, now+1hour)
  ├─▶ VikunjaClient.get_overdue_tasks_from_date(today)
  ├─▶ Combine and deduplicate
  │
  ▼
Returns: [todo1, todo2, ...]
  │
  ▼
If todos found:
  ├─▶ MessageFormatter.format_reminder(todos, ReminderType.DUE_IN_HOUR)
  └─▶ DiscordBot.send_reminder() → DM to user

──────────────────────────────────────────────────

Cron job triggers (daily, e.g., 9am)
  │
  ▼
ReminderScheduler._check_daily_reminders()
  │
  ├─▶ Check if quiet hours → exit if true
  │
  ▼
ReminderService.get_tasks_for_daily_reminder()
  │
  ├─▶ Get tasks due today (filter: > 1 hour away)
  ├─▶ Get tasks due tomorrow (entire day)
  ├─▶ Get tasks overdue from yesterday
  ├─▶ Combine and deduplicate
  │
  ▼
Returns: [todo1, todo2, ...]
  │
  ▼
If todos found:
  ├─▶ MessageFormatter.format_reminder(todos, ReminderType.DUE_TODAY)
  └─▶ DiscordBot.send_reminder() → DM to user
```

## Reminder Logic

### Time Windows (No Overlap)

**5-Minute Cron** (runs every 5 minutes):
- Tasks due in next 5 minutes

**Hourly Cron** (runs every hour):
- Tasks due in 6 minutes to 1 hour, OR
- Tasks overdue from today (same calendar day, past due time)

**Daily Cron** (runs once per day, e.g., 9am):
- Tasks due today but more than 1 hour away, OR
- Tasks due tomorrow (entire day), OR
- Tasks overdue from yesterday (previous calendar day)

**Quiet Hours**: No reminders between midnight (00:00) and 7am (07:00)

## Setup

### Prerequisites

- Python 3.11+
- Discord bot token ([How to create](https://discord.com/developers/applications))
- Vikunja instance (self-hosted or cloud)

### Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd monolith_bot_no_ai
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Configure environment variables:
```bash
cp .env.example .env
# Edit .env with your settings
```

Required environment variables:
```
# Discord settings
DISCORD_BOT_TOKEN=your_discord_bot_token
DISCORD_USER_ID=your_discord_user_id
DISCORD_COMMAND_PREFIX=!todo

# Vikunja settings
VIKUNJA_API_URL=https://vikunja.example.com
VIKUNJA_USERNAME=your_username
VIKUNJA_PASSWORD=your_password
VIKUNJA_TIMEOUT_SECONDS=30
VIKUNJA_DEFAULT_PROJECT_ID=optional_project_id

# Reminder settings
REMINDER_5MIN_CRON=*/5 * * * *
REMINDER_HOURLY_CRON=0 * * * *
REMINDER_DAILY_CRON=0 9 * * *
REMINDER_QUIET_HOURS_START=0
REMINDER_QUIET_HOURS_END=7

# General settings
TIMEZONE=America/New_York
LOG_LEVEL=INFO
```

4. Run the bot:
```bash
python main.py
```

## Usage

### Starting a Conversation

Type the command prefix in Discord:
```
!todo
```

The bot will present an action menu:
```
What would you like to do?
1. Create a new todo
2. List todos
3. Update a todo
4. Delete a todo
5. Complete a todo

Type a number or action name, or 'cancel' to exit.
```

### Creating a Todo

```
You: !todo
Bot: What would you like to do? 1) Create ...

You: create
Bot: What's the title of your todo?

You: Buy groceries
Bot: Add a description? (or type 'skip')

You: Milk, eggs, bread
Bot: When is this due? Examples: 'tomorrow 2pm', 'in 3 hours', '2024-12-25 14:00'

You: tomorrow 2pm
Bot: What priority? (low/medium/high/urgent)

You: high
Bot: ✅ Todo created: "Buy groceries" due tomorrow at 2:00 PM
```

### Quick Actions

**List todos immediately:**
```
You: !todo
Bot: What would you like to do? ...

You: list
Bot: [Shows formatted list of todos]
```

**Complete a todo:**
```
You: !todo
Bot: What would you like to do? ...

You: complete
Bot: Which todo to complete?
     1. Buy groceries (due tomorrow)
     2. Call dentist (due in 3 hours)

You: 1
Bot: ✅ Marked "Buy groceries" as complete!
```

### Conversation Features

**Canceling mid-flow:**
```
You: !todo
Bot: What would you like to do? ...

You: create
Bot: What's the title?

You: cancel
Bot: ❌ Action canceled.
```

**Invalid input re-prompting:**
```
Bot: What priority? (low/medium/high/urgent)

You: super important
Bot: ❌ Invalid priority. Please choose: low, medium, high, or urgent

You: high
Bot: ✅ Got it!
```

**Timeout:**
```
Bot: What's the title?
[User doesn't respond for 60 seconds]
Bot: ⏱️ Conversation timed out. Type !todo to start over.
```

### Reminders

Reminders are sent automatically via DM:
```
🔔 Reminder: Tasks due soon!

📌 Due in 5 minutes:
• Call dentist (Priority: High)

⏰ Due in next hour:
• Team meeting prep (Priority: Medium)

📅 Due today:
• Submit report (Priority: Urgent)

⚠️ Overdue from today:
• Review pull request (Priority: Medium)
```

## Development

### Project Structure

```
monolith_bot_no_ai/
├── main.py                     # Application entry point
├── discord_bot.py              # Discord client and event handlers
├── conversation_handler.py     # Conversational flow management
├── message_formatter.py        # Discord message formatting
├── todo_service.py             # Todo business logic
├── reminder_service.py         # Reminder determination logic
├── reminder_scheduler.py       # Cron job management
├── vikunja_client.py           # Vikunja API client
├── models.py                   # Data models and enums
├── config.py                   # Configuration management
├── requirements.txt            # Python dependencies
└── README.md                  # This file
```

### Adding Features

To add a new conversation flow:
1. Add action to `Action` enum in `conversation_handler.py`
2. Add state(s) to `ConversationState` enum
3. Implement `_handle_<action>_flow()` method in `ConversationHandler`
4. Add case in `_handle_awaiting_action()` to route to new flow
5. Add corresponding method in `TodoService` if needed
6. Update `DiscordBot.execute_action()` to handle new action

To modify reminder logic:
1. Update time window calculation in `ReminderService`
2. Adjust cron schedules in config if needed
3. Update reminder type in `ReminderType` enum if adding new types

## Testing

Run tests with:
```bash
pytest
```

Run type checking:
```bash
mypy --strict .
```

Run linting:
```bash
ruff check .
```

Format code:
```bash
ruff format .
```

## Architecture Decisions

### Why No Database?

- Single user = no need for user mappings
- Vikunja is source of truth for todos
- No need to track reminder history (cron timing handles it)
- Simpler deployment and maintenance

### Why Conversational Flow?

- More user-friendly than remembering command syntax
- Guided prompts reduce errors
- Easy to add validation and examples
- Natural for mobile Discord usage

### Why In-Memory Conversation State?

- Conversations are short-lived (60s timeout)
- Single user = low memory footprint
- Restart clears state naturally
- No need for persistence

## License

[Your License Here]

## Contributing

Contributions are welcome! Please open an issue or submit a pull request.

## Support

For questions or issues, please open a GitHub issue.
