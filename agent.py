import json
import os
import requests
import tools
import database
import time
import re

# Variables for config of AI
OPENROUTER_URL="https://openrouter.ai/api/v1/chat/completions"
MAX_TOOL_CALLS = 10
TIMEOUT_SECONDS = 60
MAX_ITERATIONS = 9
MAX_SECTIONS_TO_MODEL = 50
TOTAL_TIMEOUT_SECONDS = 120

# promt that is used to tell how the AI should behave and it's role
# INCLUDE ?????????
# * Knowledge of Lunch Times at New Mexico Tech
# * IDK WHAT ELSE
SYSTEM_PROMPT = (
    "Imagine that you are a course scheduler assistant for students who attend New Mexico Tech. "
    "Make sure not to invent courses that are not real. You can't and will not modify the student's schedule on your own accord. "
    "In your first response, call get_schedule and search_courses together at the same time since a new student won't have a schedule. "
    "Use get_schedule to see the student's current schedule. "
    "Use search_courses to look for a specific Requirement or Subject. "
    "The server already removes courses that overlap with a student's current schedule, or break their constraints, so every section in a serch result is valid. "
    "If a search result has a relaxed_constraint or a note, tell the student exactly what was relaxed. "
    "If a search result has no sections, do not search for the same thing again. Tell the student and ask them which constraint they are willing to relax. "
    "Use check_conflicts only to double check a specific section_id that a tool returned. "
    "Once you have search results, call check_conflicts on the top 5 suggestions. Then, answer in a few short sentences, listing at most five options from best to worst fit with one reason for each. "
    "Make sure to pass the student's constrains (minimum credits, earliest start, latest end, days to avoid) to the tools that accept them. "
    "Times are handled in 24 hour format (HH:MM or 17:00). "
    "When you output the Agent Response, Do not add extra output after listing the top five suggested classes. "
)

# List that contains the tools that OpenRouter can tell the AI that they are available
# Consists of "search_courses", "check_conflicts", and "get_schedule"
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_courses",
            "description": "Search for NMT courses using a given subject or general education requirement. Examples include PHYS, MATH, and AREA7",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "A requirement code such as AREA7 or a subject such as PHYS",
                    },
                    "minimum_credits": {
                        "type": "integer",
                        "description": "Optional. Only return sections that are greater than or equivalent to the minimum number of credits (0 to 7)"
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_conflicts",
            "description": "Check whether a course section conflicts with the user's current existing schedule or a given day restriction",
            "parameters": {
                "type": "object",
                "properties": {
                    "section_id": {
                        "type": "integer",
                        "description": "The section ID that is used to check for conflicts",
                    },
                    "avoid_days": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
                        },
                        "description": "Optional list of days that the student does not want classes on",
                    },
                    "earliest_start": {
                        "type": "string",
                        "description": "Optional. Earliest allowed start time of a class in 24 hour format (Example: 17:00)",
                    },
                    "latest_end": {
                        "type": "string",
                        "description": "Optional. Latest allowed end time for a class in 24 hour format (Example: 17:00)",
                    },
                },
                "required": ["section_id"],
            },
        },
    },
    {
        "type": "function", 
        "function": {
            "name": "get_schedule",
            "description": "Obtain all of the courses that are currently in the user's existing schedule",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
                "required": [],
            },
        },
    },
]

# Custom exception for errors that are related to the AI agent
class AgentError(Exception):
    "Error. Something went wrong"
    pass

# Function handles communication with OpenRouter
def callOpenRouter(messages):

    # Get API key and model from .env file
    APIkey = os.environ.get("OPENROUTER_API_KEY")
    model = os.environ.get("OPENROUTER_MODEL")

    if not APIkey or not model:
        raise AgentError("OPENROUTER_API_KEY or OPENROUTER_MODEL is not set correctly.")

    # Sends an HTTP POST request to the API endpoint OPENROUTER_URL with a json that contains the info we are sending
    try:
        response = requests.post(OPENROUTER_URL, headers={"Authorization": f"Bearer {APIkey}"}, json={"model": model, "messages": messages, "tools": TOOL_DEFINITIONS}, timeout=TIMEOUT_SECONDS)
    except requests.RequestException:
        raise AgentError("Could not reach the LLM provider.")
    
    if response.status_code != 200:
        raise AgentError(f"LLM provider returned HTTP {response.status_code}")

    # Convert the response into JSON format
    try:
        return response.json()
    except ValueError:
        raise AgentError("LLM provider returned an invalid JSON file.")

# Turn minutes after midnight into HH:MM
def hhmm(minutes):
    if minutes is None:
        return "TBA"
    return f"{minutes // 60:02d}:{minutes % 60:02d}"

# Shrinks tool result before it is sent back to model
def modelView(name, output):
    if name != "search_courses" or not output.get("success"):
        return output

    shown = output["sections"][:MAX_SECTIONS_TO_MODEL]
    view = {
        "success": True,
        "filter": output.get("filter"),
        "valid_sections_found": len(output["sections"]),
        "sections": [
            {
                "section_id": s["section_id"],
                "course": f"{s['subject']} {s['course_number']}-{s['section_number']}",
                "title": s["title"],
                "credit_hours": s["credit_hours"],
                "meetings": [{"days": m["days"], "start": hhmm(m["start_time"]), "end": hhmm(m["end_time"])} for m in s["meetings"]]
            }
            for s in shown
        ],
        "relaxed_constraint": output.get("relaxed_constraint")
    }   

    # Only include these portions if applicable
    if output.get("note"):
        view["note"] = output["note"]
    if output.get("needs_user_input"):
        view["needs_user_input"] = True

    return view

# Collect every valid section that the searches found, best fit first
def collectSuggestions(results):
    seen = set()
    suggestions = []

    for result in results:
        output = result["output"]
        if result["tool"] != "search_courses" or not output.get("success"):
            continue

        for section in output["sections"]:
            if section["section_id"] not in seen:
                seen.add(section["section_id"])
                suggestions.append(dict(section, relaxed_constraint=output.get("relaxed_constraint")))

    # Sort is stable, so catalog order is kept inside each group
    suggestions.sort(key=lambda s: s["relaxed_constraint"] is not None)
    return suggestions

def splitSuggestions(message, suggestions, limit=5):
    # Find where the model's answer mentions each section (e.g. "PHYS 1050-02")
    mentioned = []
    for section in suggestions:
        label = (r"(?<![A-Za-z0-9])" + re.escape(str(section["subject"])) + r"\s*" + re.escape(str(section["course_number"])) + r"\s*[-\s]\s*" + re.escape(str(section["section_number"])) + r"(?![A-Za-z0-9])")
        found = re.search(label, message or "", re.IGNORECASE)
        if found:
            mentioned.append((found.start(), section))

    # Keep the order that model listed them in 
    mentioned.sort(key=lambda pair: pair[0])
    top = [section for _, section in mentioned[:limit]]

    topIDs = {section["section_id"] for section in top}

    # if the agents names less than 5 sections, but there are other valid sections, fill the top 5 with the remaining
    for section in suggestions:
        if len(top) >= limit:
            break
        if section["section_id"] not in topIDs:
            top.append(section)
            topIDs.add(section["section_id"])

    others = [section for section in suggestions if section["section_id"] not in topIDs]
    return top, others

# Message that is used when the model does not write its own final answer
def fallBackMessage(suggestions, results, stoppedBecause):
    needsInput = any(r["output"].get("needs_user_input") for r in results)

    if suggestions:
        message = f"Found {len(suggestions)} section(s) that fit your schedule."
        if any(s["relaxed_constraint"] for s in suggestions):
            message += " some of them needed a constraint relaxed, which is noted on each one."
    elif needsInput:
        message = ("No sections fit your schedule and constraints, even when any one constraint is relaxed. Which would constraint would you like to relax? (earliest start, latest end, days to avoid, or minimum credits?)")
    else:
        message = "The agent did not find any sections."

    if stoppedBecause:
        message += f" (Stopped early: {stoppedBecause})"

    return message

# short version of what the agent did -> small enough to send to browser
def summarizeTrace(results):
    trace = []

    for r in results:
        output = r["output"]
        trace.append({
            "iteration": r["iteration"],
            "tool": r["tool"],
            "input": r["input"],
            "success": bool(output.get("success")),
            "error": output.get("error"),
            "section_count": len(output["sections"]) if isinstance(output.get("sections"), list) else None,
            "relaxed_constraint": output.get("relaxed_constraint")
        })

    return trace


# Handles the entire process for running the agent
def runAgent(connection, userID, scheduleID, goal, constraints):

    # Create the conversations that will be sent to OpenRouter (first = AI Instructions, second = student request)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": goal},
    ]    

    results = []
    finalMessage = ""
    stoppedBecause = None
    iterationsUsed = 0
    started = time.monotonic()

    for iteration in range(1, MAX_ITERATIONS + 1):
        # Stop if the whole request has taken too long
        if time.monotonic() - started > TOTAL_TIMEOUT_SECONDS:
            stoppedBecause = "Time limit reached."
            break

        iterationsUsed = iteration

        # Ask the model what it wants to do next
        try:
            data = callOpenRouter(messages)

            # Extract the model's message
            try:
                message = data["choices"][0]["message"]
            except(KeyError, IndexError, TypeError):
                raise AgentError("An unexpected response was given from the LLM provider")
        except AgentError:
            # If the first call fails, there is nothing to show, otherwise keep what was found
            if iteration == 1:
                raise
            stoppedBecause = "The LLM provider stopped responding"
            break

        # Get the requested tool call that the AI wants to execute
        toolCalls = message.get("tool_calls") or []
        if not toolCalls:
            finalMessage = message.get("content") or ""
            break

        # Clean up the tool calls. Every call needs an id and every id need an answer below
        calls = []
        for position, call in enumerate(toolCalls[:MAX_TOOL_CALLS]):
            function = call.get("function") or {}
            calls.append({
                "id": call.get("id") or f"call_{iteration}_{position}",
                "type": "function",
                "function": {"name": str(function.get("name", "")), "arguments": function.get("arguments") or "{}"},
            })

        # The model needs to see its own request before answering it
        messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": calls})

        for call in calls:
            name = call["function"]["name"]

            # The model sends the arguments as a JSON string, so first convert to python dictionary
            try:
                args = json.loads(call["function"]["arguments"])
            except (json.JSONDecodeError, TypeError):
                args = {}
            if not isinstance(args, dict):
                args = {}

            # Check agent perms, then execute the approved tool
            if name not in tools.AGENT_TOOLS:
                output = {"success": False, "error": "Tool is not allowed to be used by agent"}
            else:
                try:
                    output = tools.runTool(connection, scheduleID, name, args)
                except tools.ValidationError as e:
                    output = {"success": False, "error": str(e)}

            # The server enforces the student's constriants on every search
            if name == "search_courses":
                output = tools.constraintSearch(connection, scheduleID, output, constraints)

            # Record every tool call
            database.log_agent_tool(connection, userID, name, args, output, scheduleID, iteration_number=iteration)
            connection.commit()

            # Keep what happened so that it can be shown to the user
            results.append({"iteration": iteration, "tool": name, "input": args, "output": output})

            # Observe: send the results back to the model so that it can plan its next step
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(modelView(name, output))})
    else:
        # The loop ended without the model giving a final answer
        stoppedBecause = "iteration limit reached"

    suggestions = collectSuggestions(results)
    finalMessage = finalMessage.strip() or fallBackMessage(suggestions, results, stoppedBecause)
    topSuggestions, otherSuggestions = splitSuggestions(finalMessage, suggestions)

    # Log how the run ended
    database.log_agent_tool(connection, userID, "final_response", {}, {"message": finalMessage, "stopped_because": stoppedBecause}, scheduleID, iteration_number=max(iterationsUsed, 1))
    connection.commit()

    # return the final result
    return {"success": True, "message": finalMessage, "tool_results": results, "suggestions": suggestions, "top_suggestions": topSuggestions, "other_suggestions": otherSuggestions, "iterations": iterationsUsed, "stopped_because": stoppedBecause}
