import datetime
import re
import database
import services

# Mark a file as one that was made by the site
FILE_APP = "NMT Scheduler"
FILE_VERSION = 1

# Most classes on one imported file
MAX_IMPORT_SECTIONS = 20

class ScheduleFileError(ValueError):
    pass

# Builds the schedule file as a puthon dictionary
def buildScheduleFile(connection, scheduleID):
    sections = database.get_schedule(connection, scheduleID)
    if not sections:
        return None

    return {
        "app": FILE_APP,
        "version": FILE_VERSION,
        "exported": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        # The CRN and term are used by the import. Code and title are added if students reads the file
        "classes": [
            {
                "crn": str(section["crn"]),
                "term": str(section["term"]),
                "code": f"{section['subject']} {section['course_number']}-{section['section_number']}",
                "title": section["title"]
            }
            for section in sections
        ],
    }

# Read the file. Return the (CRN, term) of every class and asks how many entries could not be read
def parseScheduleFile(data):
    if not isinstance(data, dict) or data.get("app") != FILE_APP or not isinstance(data.get("classes"), list):
        raise ScheduleFileError("This does not look like a schedule that was exported from NMT Scheduler.")
    if data.get("version") != FILE_VERSION:
        raise ScheduleFileError("This schedule file was made by a different version of NMT Scheduler.")
    if len(data["classes"]) > MAX_IMPORT_SECTIONS:
        raise ScheduleFileError(f"This file lists more than {MAX_IMPORT_SECTIONS} classes, which is too many to import.")

    requests = []
    unreadable = 0

    for item in data["classes"]:
        CRN = str(item.get("crn", "")).strip() if isinstance(item, dict) else ""
        term = str(item.get("term", "")).strip() if isinstance(item, dict) else ""

        # Only digits are accepted, so nothing else from the file is used in the query
        if not re.fullmatch(r"[0-9]{3,10}", CRN) or not re.fullmatch(r"[0-9]{0,8}", term):
            unreadable += 1
            continue

        requests.append((CRN, term))

    if not requests:
        raise ScheduleFileError("This file does not list any classes.")

    return requests, unreadable

# Look up a section, returns "None" unless there is a match
def findSection(connection, CRN, term):
    sql = "SELECT section_id FROM section WHERE crn = ?"
    values = [CRN]
    if term:
        sql += " AND term = ?"
        values.append(term)

    rows = connection.execute(sql, values).fetchall()
    return rows[0][0] if len(rows) == 1 else None

def describeSection(connection, sectionID):
    row = connection.execute(
        "SELECT c.subject, c.course_number, s.section_number, c.title FROM Section AS s "
        "JOIN Course AS c ON c.course_id = s.course_id WHERE s.section_id = ?", (sectionID,)).fetchone()

    return {"section_id": sectionID, "code": f"{row[0]} {row[1]}-{row[2]}", "title": row[3]}

# Replace the student's schedule with the classes from the imported schedule
def importScheduleFile(connection, scheduleID, data):
    requests, unreadable = parseScheduleFile(data)

    # Find every class first before deleting anything
    found = []
    notFound = []

    for CRN, term in requests:
        sectionID = findSection(connection, CRN, term)

        if sectionID is None:
            notFound.append(f"CRN {CRN}")
        elif sectionID not in found:
            found.append(sectionID)

    # A file that can't import anything won't replace the student's current schedule
    if not found:
        raise ScheduleFileError("None of the classes in this file could be found, so your schedule was not changed")

    # Delete current schedule
    removed = connection.execute("DELETE FROM ScheduleSection WHERE schedule_id = ?", (scheduleID,)).rowcount

    report = {"success": True, "removed": removed, "added": [], "conflicts": [], "not_found": notFound, "unreadable_entries": unreadable}

    # Add the classes one at a time with the same conflict check as the "Add" button
    for sectionID in found:
        info = describeSection(connection, sectionID)

        check = services.check_conflicts(connection, scheduleID, sectionID)
        if not check.get("success"):
            report["not_found"].append(info["code"])
        elif check.get("conflict"):
            report["conflicts"].append(dict(info, reason="; ".join(check["reasons"])))
        else:
            added = services.add_to_schedule(connection, scheduleID, sectionID)
            if added.get("success"):
                report["added"].append(info)
            else:
                report["not_found"].append(info["code"])

    return report