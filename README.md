# Team Task Manager

A full-stack task management application with role-based access control (Admin/Member).

## Features

### Authentication

- User signup/login with JWT
- Password hashing with bcrypt
- Role-based access (Admin/Member)

### Project Management

- Create, view, delete projects
- Track project progress

### Task Management

- Create tasks with title, description, priority, due date
- Assign tasks to team members
- Update task status (pending, in-progress, completed, cancelled)
- Track overdue tasks

### Dashboard

- Statistics overview
- Task status distribution

## Tech Stack

- **Backend**: Python Flask
- **Database**: SQLite/PostgreSQL with SQLAlchemy ORM
- **Authentication**: JWT
- **Frontend**: HTML5, CSS3, JavaScript

## Installation

### Prerequisites

- Python 3.8 or higher
- pip (Python package manager)

### Setup Instructions

1. **Download or clone the project**

2. **Create virtual environment**

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### admin mail and password

1. **admin@example.com**
2. **admin123**
