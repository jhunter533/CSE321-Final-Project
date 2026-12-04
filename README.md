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
| 'index()' | '/' | GET | none |
| 'agentPage()' | '/agent' | GET | none |
| 'APIsearchCourses()' | '/api/tools/search_courses' | GET | 'search_courses' | 
| 'APIcheckConflicts()' | '/api/tools/check_conflicts' | POST | 'check_conflicts' |
| 'APIgetSchedule()' | '/api/tools/get_schedule' | GET | 'get_schedule' |
| 'APIaddToSchedule()' | '/api/tools/add_to_schedule' | POST | none |
| 'APIremoveFromSchedule()' | '/api/tools/remove_from_schedule' | POST | none |
| 'APIagent()' | '/api/agent' | POST | Runs the agent |
| 'APIexportSchedule()' | '/api/schedule/export' | GET | none |
| 'APIimportSchedule()' | '/api/schedule/import' | POST | none |


## Agent Implementation
1. Student Input: The student selects a Requirement/Subject and enters optional constraints such as minimum credits, earliest start, latest end, and days to avoid
2. LLM Request: `/api/agent` validates the input and builds a goal sentence. The goal and tool definitions are then sent to the model through OpenRouter.
3. Loop: The model requests the tools that are available to the agent. The arguments are validated and then ran against SQLite. The results are then sent back to the model. 
4. Constraint Enforcement: Server filters search results in order to display valid sections for the student’s current schedule and constraints. If nothing fits, constraints are relaxed one at a time.
5. Logging: Every tool call is saved in ‘AgentLog’ with its its iteration number.
6. Display: The application shows the agent’s response and all valid sections. The Top 5 suggested sections are shown first, from 1st to 5th.

Guardrails: The agent has access to read-only tools. Tool arguments are validated, and adding/removing classes can only be done by input from the student, not the agent.

## Database Scripts
`sql/schema.sql` contains all sql code run the creates the project schema. This file will not work properly outside of python as it requires the course data to exist which is only true if in the python files.

`sql/sample_session.sql` inserts sample schedule/session data for testing.

`nmt_scheduler.db` is included with this project containing populated data and all tables.

## AI Assistance
ChatGPT was used during development to ensure database design made sense and for occasional bug fixing with sql code and parsing integration. It was also used for the Agent Loop design and the Calendar GUI design. All suggestions were reviewed, modified, and tested before any inclusion in the project.
