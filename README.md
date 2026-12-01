# CSE321-Final-Project
# NMT Scheduler
## Team Members
- Jessica Hunter
- Francisco Alejos
## Deployed URL
[NMT Scheduler Link](https://jhunter533.pythonanywhere.com/)
## Test Account
No test account required/used
## Database and Tools
SQLite, Flask, HTML/CSS, JS, OpenRouter API
## Project Overview
NMT Scheduler is a web application for New Mexico Tech students to search available courses, build a semester schedule, check scheduling conflicts, and receive course suggestions using agentic AI.
## Setup and Running the Application
### Requirements
Python 3 and the following:
- flask
- requests
- python-dotenv
- beautifulsoup4

### Environment Variables
create a .env file with:
```
FLASK_SECRET_KEY=(Randomly generated string: "secrets.token_hex(32))"
OPENROUTER_API_KEY=(Key from openrouter.ai)
OPENROUTER_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
DB_PATH=nmt_scheduler.db
```

### Populate the Database
The database is already populated and provided in `nmt_scheduler.db`. To repopulate the database after deleting any existing one run:
```bash
python main.py --term 202730
```
### Start the Backend
Run the following commands in the repo folder:
```
python -m venv env
source env/bin/activate (source env/Scripts/activate depending on os)
python -m pip install flask requests python-dotenv beautifulsoup4

flask run --debug
```

Open http://127.0.0.1:5000/agent.

## REST Endpoints and Agent Tools
| Servlet/Flask Route | URL | Method | Agent Tool |
|---|---|---|---|
| 'APIsearchCourses()' | '/api/tools/search_courses' | GET | 'search_courses' | 
| 'APIcheckConflicts()' | '/api/tools/check_conflicts' | POST | 'check_conflicts' |
| 'APIgetSchedule()' | '/api/tools/get_schedule' | GET | 'get_schedule' |
| 'APIaddToSchedule()' | '/api/tools/add_to_schedule' | POST | 'add_to_schedule' |

## Agent Implementation
1. Student Input: The student selects a Requirement or Subject and optionally chooses a day to avoid
2. LLM Request: Application sends the student's request as a goal to the AI agent through OpenRouter
3. Tool Selection: The AI requests the necessary tools to complete the goal
4. Tool Execution: The Flask backend validates the request args and executes the tools using the SQLite Database and the backend service functions
5. Conflict Filtering: The agent results are filtered to only include valid courses that won't conflict with the student's schedule and the goal sentence by the student
6. Display Results: The application displays the AI response on the webpage.

## Database Scripts
`sql/schema.sql` contains all sql code run the creates the project schema. This file will not work properly outside of python as it requires the course data to exist which is only true if in the python files.

`sql/sample_session.sql` inserts sample schedule/session data for testing.
`nmt_scheduler.db` is included with this project containing populated data and all tables.

## AI Assistance
ChatGPT was used during development to ensure database design made sense and for occasional bug fixing with sql code and parsing integration. All suggestions were reviewed, modified, and tested before any inclusion in the project.
