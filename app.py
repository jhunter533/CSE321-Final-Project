import os
import sqlite3
import uuid
import json

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session

import agent
import database
import tools
import schedule_file

# Load .env file into Python environment
load_dotenv()

# Initialize the Flask application and configure secret key and database location
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY")
DB_PATH = os.environ.get("DB_PATH", "nmt_scheduler.db")
app.config["MAX_CONTENT_LENGTH"] = 512 * 1024               # Biggest upload that is accepted (512KB)

# Create a database connection
def getConnection():
    return database.connect(DB_PATH)

# Makes sure that every browser session has a unique identifier
def ensureSession():
    if "sid" not in session:
        session["sid"] = str(uuid.uuid4())

    return session["sid"]

# Create a custom jinja template filter
@app.template_filter("hhmm")
def hhmm(minutes):
    # Meeting times are stored as minutes after midnight
    if minutes is None:
        return "TBA"
    return f"{minutes // 60:02d}:{minutes % 60:02d}"

# Create a reusable way for the API endpoints to execute backend tools
def handleTool(name, args):
    # Get the browser session ID
    sid = session.get("sid")

    if not sid:
        return jsonify(success=False, error="Not logged in"), 401

    # Establish database connection
    connection = getConnection()

    try:
        # Get schedule associated with the session ID
        scheduleID = database.get_or_create_schedule(connection, sid)

        # Execute the requested tool and commit database changes
        result = tools.runTool(connection, scheduleID, name, args)
        connection.commit()

        # Return the result dictionary as a JSON
        return jsonify(result), (200 if result.get("success") else 400)
    # Handle validation errors from tool.py
    except tools.ValidationError as e:
        connection.rollback()
        return jsonify(success=False, error=str(e)), 400
    # Handle database errors
    except sqlite3.Error:
        connection.rollback()
        app.logger.exception("database error in %s", name)
        return jsonify(success=False, error="Database error"), 500
    # Regardless, close the connection
    finally:
        connection.close()

# Creat course search API, obtain query parameter, then execute tool
@app.get("/api/tools/search_courses")
def APIsearchCourses():
    return handleTool("search_courses", {"query": request.args.get("query"), "minimum_credits": request.args.get("minimum_credits")})

# Create conflict checking API endpoint, get JSON request body, then execute tool
@app.post("/api/tools/check_conflicts")
def APIcheckConflicts():
    return handleTool("check_conflicts", request.get_json(silent=True) or {})

# Create the get schedule API, and then execute
@app.get("/api/tools/get_schedule")
def APIgetSchedule():
    return handleTool("get_schedule", {})

# Create the add to schedule API endpoint, retrieve submitted section ID, then execute tool
@app.post("/api/tools/add_to_schedule")
def APIaddToSchedule():
    return handleTool("add_to_schedule", request.get_json(silent=True) or {})

@app.post("/api/tools/remove_from_schedule")
def APIremoveFromSchedule():
    return handleTool("remove_from_schedule", request.get_json(silent=True) or {})

# Create the AI Agent form options
def getFormOptions(connection):
    # Obtain the requirements and course subjects
    requirements = [{"code": row[0], "name": row[1]} for row in connection.execute("SELECT code, name FROM Requirement ORDER BY code")]
    subjects = [row[0] for row in connection.execute("SELECT DISTINCT subject FROM Course ORDER BY subject")]

    return requirements, subjects

# Creates the homepage for the web application
@app.get("/")
def index():
    return agentPage()

def buildGoal(query, constraints):
# Create the AI agent's goal
    goal = f"Find sections for {query} that fit the current schedule."

    if constraints["minimum_credits"]:
        goal += f" Each section must be worth at least {constraints['minimum_credits']} credits."
    if constraints["earliest_start"] is not None:
        goal += f" Classes must start at or after {hhmm(constraints['earliest_start'])}."
    if constraints["latest_end"] is not None:
        goal += f" Classes must end by {hhmm(constraints['latest_end'])}."
    if constraints["avoid_days"]:
        goal += f" I do not want classes on " + ", ".join(constraints["avoid_days"]) + "."
    return goal

# Creates the /agent page. The form on it is submitted by JavaScript to /api/agent
@app.get("/agent")
def agentPage():
    # ensure session browser exists and connect to database
    sid = ensureSession()
    connection = getConnection()
    
    try:
        # Make sure the student has a schedule, then get the form options
        database.get_or_create_schedule(connection, sid)
        connection.commit()
        requirements, subjects = getFormOptions(connection)

        return render_template("index.html", requirements=requirements, subjects=subjects)
    except sqlite3.Error:
        connection.rollback()
        app.logger.exception("database error from /agent")
        return "Database error", 500
    finally:
        connection.close()

# Creates the agent API -> Takes form values as JSON and return agent's suggestions as JSON
@app.post("/api/agent")
def APIagent():
    # Same login check as the tool endpoints
    sid = session.get("sid")
    if not sid:
        return jsonify(success=False, error="Not logged in"), 401

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        body = {}

    connection = getConnection()

    try:
        # get student schedule
        scheduleID = database.get_or_create_schedule(connection, sid)
        connection.commit()

        #get the values and validate them before they go anywhere
        try:
            query = tools.cleanQuery(connection, body.get("requirement_section"))
            constraints = tools.cleanConstraints(body.get("minimum_credits"), body.get("earliest_start"), body.get("latest_end"), body.get("avoid_days"))
        except tools.ValidationError as e:
            return jsonify(success=False, error=str(e)), 400

        # Send goal to OpenRouter and get the agent's outcome
        try:
            outcome = agent.runAgent(connection, sid, scheduleID, buildGoal(query, constraints), constraints)
        except agent.AgentError as e:
            return jsonify(success=False, error=f"Agent error: {e}"), 502

        return jsonify(success=True, message=outcome["message"], suggestions=outcome["suggestions"], top_suggestions=outcome["top_suggestions"], other_suggestions=outcome["other_suggestions"], trace=agent.summarizeTrace(outcome["tool_results"]), stopped_because=outcome["stopped_because"])
    except sqlite3.Error:
        connection.rollback()
        app.logger.exception("database error from /api/agent")
        return jsonify(success=False, error="Database error"), 500
    finally:
        connection.close()

# Send the student's schedule back as a file that the student can download
@app.get("/api/schedule/export")
def APIexportSchedule():
    # Same login check as the tool endpoints
    sid = session.get("sid")
    if not sid:
        return jsonify(success=False, error="Not logged in"), 401

    connection = getConnection()

    try:
        scheduleID = database.get_or_create_schedule(connection, sid)
        connection.commit()

        scheduleData = schedule_file.buildScheduleFile(connection, scheduleID)
        if scheduleData is None:
            return jsonify(success=False, error="Your schedule is empty, so there is nothing to export."), 400

        # Attachment makes the browser download the file instead of showing it
        response = jsonify(scheduleData)
        response.headers["Content-Disposition"] = 'attachment; filename="nmt-schedule.json"'
        return response
    except sqlite3.Error:
        connection.rollback()
        app.logger.exception("Database error from /api/schedule/export")
        return jsonify(success=False, error="Database error"), 500
    finally:
        connection.close()

# Take an uploaded schedule file and replace the student's current schedule with its classes
@app.post("/api/schedule/import")
def APIimportSchedule():
    # Same login check as the tool endpoints
    sid = session.get("sid")
    if not sid:
        return jsonify(success=False, error="Not logged in"), 401

    # Check the upload before reading it
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return jsonify(success=False, error="Choose a schedule (.json) file to import"), 400
    if not upload.filename.lower().endswith(".json"):
        return jsonify(success=False, error="Only schedule files that end in .json can be imported."), 400

    try:
        fileData = json.loads(upload.read().decode("utf-8-sig", errors="replace"))
    except ValueError:
        return jsonify(success=False, error="This file is not a valid schedule file."), 400

    connection = getConnection()

    try:
        scheduleID = database.get_or_create_schedule(connection, sid)

        # An import deletes the current schedule, so student has to agree to it
        hasClasses = connection.execute("SELECT 1 FROM ScheduleSection WHERE schedule_id = ?", (scheduleID,)).fetchone()
        if hasClasses and request.form.get("replace") != "yes":
            return jsonify(success=False, error="Importing replaces your current schedule, so it has to be confirmed first."), 409

        # The deletion and the new classes are saved together or not at all (if anything goes wrong)
        report = schedule_file.importScheduleFile(connection, scheduleID, fileData)
        connection.commit()

        return jsonify(report)
    except schedule_file.ScheduleFileError as e:
        connection.rollback()
        return jsonify(success=False, error=str(e)), 400
    except sqlite3.Error:
        connection.rollback()
        app.logger.exception("Database error from /api/schedule/import")
        return jsonify(success=False, error="Database error"), 500
    finally:
        connection.close()

# Uploaded that are over the size limit get a JSON answer
@app.errorhandler(413)
def uploadTooLarge(error):
    return jsonify(success=False, error="That file is too large. Submitted files must be under 512 KB."), 413