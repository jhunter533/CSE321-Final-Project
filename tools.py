import database
import services
import re

VALID_DAYS = {"Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"}

AGENT_TOOLS = {"search_courses", "check_conflicts", "get_schedule"}
ALL_TOOLS = AGENT_TOOLS | {"add_to_schedule", "remove_from_schedule"}

# Custom exception for errors that are related to validation
class ValidationError(ValueError):
    pass

# cleanQuery validates the search query before the application searches the database
def cleanQuery(connection, value):
    # First, make sure query is actually valid
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("Query is required. (Ex: AREA7 or PHYS)")

    # Uppercase to AREA7 or PHYS, then retrieve the requirement codes and subjects
    value = value.strip().upper()
    codes = {row[0] for row in connection.execute("SELECT code FROM Requirement")}
    subjects = {row[0] for row in connection.execute("SELECT DISTINCT subject FROM Course")}

    # Check if the input actually exists within the database
    if value not in codes | subjects:
        raise ValidationError("Unknown Requirement or Subject")

    return value

# Validates the section IDs
def cleanSectionID(value):
    # Check if the value is actually real and not a bool
    if isinstance(value, bool):
        raise ValidationError("Section ID must be a positive integer.")

    # Check if the value is a string and if it only contains digits, then convert to int
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())

    # Make sure that the ID is a positive integer
    if not isinstance(value, int) or value <= 0:
        raise ValidationError("Section ID must be a positive integer.")

    return value

# Validate optional day restrictions
def cleanAvoidDay(value):
    # If no restrictions, function returns an empty list
    if value is None or value == "":
        return []

    # A single day name is treated as a list with one day
    if isinstance(value, str):
        value = [value]

    if not isinstance(value, (list, tuple)):
        raise ValidationError("Avoid Days must be a list of days (Ex: Monday)")

    chosenDays = []
    for item in value:
        # First check that every day is actually valid
        if not isinstance(item, str) or item.strip().capitalize() not in VALID_DAYS:
            raise ValidationError("Avoid days must be valid days (Ex: Monday)")

        day = item.strip().capitalize()
        if day not in chosenDays:
            chosenDays.append(day)

    return chosenDays

def cleanMinimumCredits(value):
    if value is None or value == "":
        return 0

    # Check if the value is a real number, if so, convert it to int
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,2}", value.strip()):
        value = int(value.strip())

    # Check that value converted properly and if its a VALID credit minimum (Tech has 0-6 credit classes, 7 for thesis?)
    if not isinstance(value, int) or not 0 <= value <= 7:
        raise ValidationError("Minimum credits must be a whole number from 0 to 7.")

    return value

def cleanTimeConstraints(value, label):
    if value is None or value == "":
        return None

    if isinstance(value, int):
        minutes = value
    elif isinstance(value, str):
        match = re.fullmatch(r"([0-9]{1,2}):([0-9]{2})(?::[0-9]{2})?", value.strip())
        if match is None:
            raise ValidationError(f"{label} must be a time (Ex: 09:30).")
        minutes = int(match.group(1)) * 60 + int(match.group(2))
    else:
        raise ValidationError(f"{label} must be a time (Ex: 09:30).")

    if not 0 <= minutes <= 1439:
        raise ValidationError(f"{label} must be a time between 00:00 and 23:59.")

    return minutes

# Validates all constrains at once and retuns them as one dictionary
def cleanConstraints(minimumCredits, earliestStart, latestEnd, avoidDays):
    constraints = {
        "minimum_credits": cleanMinimumCredits(minimumCredits),
        "earliest_start": cleanTimeConstraints(earliestStart, "Earliest start time"),
        "latest_end": cleanTimeConstraints(latestEnd, "Latest end time"),
        "avoid_days": cleanAvoidDay(avoidDays)
    }

    # Compare with "is not none" because 00:00 is minute 0
    start = constraints["earliest_start"]
    end = constraints["latest_end"]

    if start is not None and end is not None and start > end:
        raise ValidationError("Earliest start time cannot be later than the latest end time.")

    # If everything was checked and went through successfully, return the constraints
    return constraints

# Central dispather that takes a request, figure out what tool is used, valid input, then make the calls
def runTool(connection, scheduleID, name, args):
    if name not in ALL_TOOLS:
        raise ValidationError("Unknown Tool")

    # Tool expects arguments to be a python dictionary
    if not isinstance(args, dict):
        raise ValidationError("Arguments must be a JSON object")

    # If statements for checking what tool to use
    if name == "remove_from_schedule":
        return services.remove_from_schedule(connection, scheduleID, cleanSectionID(args.get("section_id")))
    if name == "search_courses":
       query = cleanQuery(connection, args.get("query"))
       credits = cleanMinimumCredits(args.get("minimum_credits"))
       return services.search_courses(connection, query, minimum_credits=credits)
    if name == "check_conflicts":
        return services.check_conflicts(connection, scheduleID, cleanSectionID(args.get("section_id")), cleanAvoidDay(args.get("avoid_days") or args.get("avoid_day")), cleanTimeConstraints(args.get("earliest_start"), "Earliest start"), cleanTimeConstraints(args.get("latest_end"), "Latest end"))
    if name == "add_to_schedule":
        sectionID = cleanSectionID(args.get("section_id"))

        # Refuse to double book at once. The server decides, not the page
        check = services.check_conflicts(connection, scheduleID, sectionID, "")
        if not check.get("success"):
            return check
        if check.get("conflict"):
            return {"success": False, "error": "Time conflict: " + "; ".join(check["reasons"])}

        # Add the course if there are no conflicts
        return services.add_to_schedule(connection, scheduleID, sectionID)

    # if name does not match above tools, it is get_schedule
    sections = database.get_schedule(connection, scheduleID)

    # Loop through every section in the student's schedule
    for section in sections:
        rows = connection.execute(
            "SELECT days, start_time, end_time, location, meeting_type FROM Meeting WHERE section_id = ? ORDER BY meeting_id", (section["section_id"],)).fetchall()

        # Takes every meeting record from database and converts it into a dictionary
        section["meetings"] = [{"days": r[0], "start_time": r[1], "end_time": r[2], "location": r[3], "meeting_type": r[4]} for r in rows]

    # Return the schedule
    return {"success": True, "schedule_id": scheduleID, "sections": sections}

# Constraints that can be relaxed when nothing fits, from least to most important
RELAX_ORDER = ["earliest_start", "latest_end", "avoid_days", "minimum_credits"]

# What the constraint becomes if removed
RELAXED_VALUES = {"earliest_start": None, "latest_end": None, "avoid_days": [], "minimum_credits": 0}

# Names that are used when telling the student which constraint was relaxed
CONSTRAINT_LABELS = {
    "earliest_start": "the earliest start time",
    "latest_end": "the latest end time",
    "avoid_days": "the days to avoid",
    "minimum_credits": "the minimum credits"
}

# A constraint counts as active if it actually restricts something
def isActive(value):
    return value is not None and value != 0 and value != []

# Decide if one section satisfies every constraint and fits within current schedule
def checkSectionFit(connection, scheduleID, section, constraints):
    if (section.get("credit_hours") or 0) < constraints["minimum_credits"]:
        return False

    check = services.check_conflicts(connection, scheduleID, section["section_id"], constraints["avoid_days"], constraints["earliest_start"], constraints["latest_end"])
    return bool(check.get("success")) and not check.get("conflict")

# Filters one search_courses result so that it only holds valid section
# If NOTHING fits -> relax one constraint at a time -> Say which one was relaxed (go by RELAX_ORDER)
def constraintSearch(connection, scheduleID, output, constraints):
    # If search failed, exit
    if not output.get("success"):
        return output

    # sections that are already in the shedule are never suggested again
    sectionsInSchedule = {s["section_id"] for s in database.get_schedule(connection, scheduleID)}
    candidates = [s for s in output["sections"] if s["section_id"] not in sectionsInSchedule]
    OGcount = len(output["sections"])

    # First check with every constraint chosen
    kept = [s for s in candidates if checkSectionFit(connection, scheduleID, s, constraints)]
    relaxed = None

    # If NOTHING fits -> start dropping constraints one at a time
    if not kept and candidates:
        for name in RELAX_ORDER:
            if not isActive(constraints[name]):
                continue

            looserConstraints = dict(constraints)
            looserConstraints[name] = RELAXED_VALUES[name]
            kept = [s for s in candidates if checkSectionFit(connection, scheduleID, s, looserConstraints)]

            if kept:
                relaxed = name
                break

    output["sections"] = kept
    output["removed"] = OGcount - len(kept)
    output["relaxed_constraint"] = relaxed

    # Notes that tell the model what happened so it can send to the student
    if relaxed:
        output["note"] = ("No section met every constraint. The following sections meet everything except " + CONSTRAINT_LABELS[relaxed] + ", which was relaxed. Tell the student this. ")

    elif not kept:
        output["note"] = ("No section fits, even when any single constraint is relaxed. Do not invent courses. Tell the student and ask which constraint they are willing to relax. ")
        output["needs_user_input"] = True

    return output
