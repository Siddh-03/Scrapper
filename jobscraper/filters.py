"""Translate source-specific labels, with structured data taking priority over prose."""
import re

EMPLOYMENT = {
    "full-time": r"full[ -]?time",
    "part-time": r"part[ -]?time",
    "freelance": r"freelanc(?:e|er|ing)",
    "contract": r"contract(?:or|ual)?|fixed[ -]term",
    "internship": r"intern(?:ship)?",
    "temporary": r"temporary|temp",
    "apprenticeship": r"apprentice(?:ship)?",
    "volunteer": r"volunteer(?:ing)?",
}
MODES = {
    "hybrid": r"hybrid|partially remote",
    "on-site": r"on[ -]?site|in[ -]office|work from (?:the )?office|wfo|office[ -]based",
    "remote": r"remote(?:ly)?|work(?:ing)? from home|wfh|telecommut(?:e|ing)|work from anywhere|home[ -]?based",
    "flexible": r"flexible(?: work location| workplace| location| work mode)?",
}


def _labels(text, patterns, prose=False):
    text = text.lower().replace("_", " ").replace("‑", "-")
    found = []
    for label, pattern in patterns.items():
        for m in re.finditer(rf"\b(?:{pattern})\b", text):
            before = text[max(0, m.start() - 50):m.start()]
            after = text[m.end():m.end() + 35]
            if re.search(r"(?:no|non|not|without|cannot|isn't|can't|excluding)(?: a| fully| available| for)?[ -]+$", before):
                continue
            if re.match(r"\s*(?:is )?(?:not available|not allowed|not offered|not supported)", after):
                continue
            if prose:
                if label == "flexible" and m.group() == "flexible" and not re.search(r"(?:mode|location|workplace)\s*[:\-]\s*$", before):
                    continue
                if re.match(r"[ -]+(?:teams?|tools?|support|access|clients?|experience|employees|benefits|workers|management|law|negotiation|review|administration)\b", after):
                    continue
                if label in ("contract", "volunteer") and not (
                    re.search(r"(?:type|employment|term|duration|position|basis|on a|on|a|month|year)\s*[:\-]?\s*$", before)
                    or re.match(r"\s*(?:role|position|basis|job|opportunity|duration|:|$)", after)
                ):
                    continue
            found.append(label)
            break
    return found


def classify(job):
    types = _labels(job.job_type, EMPLOYMENT)
    title = _labels(job.title, EMPLOYMENT)
    # A workload (e.g. part-time) can coexist with a contract type.
    if types:
        types += [label for label in title if label not in types]
    else:
        types = title or _labels(job.description, EMPLOYMENT, True)
    if "full-time" not in types and re.search(
        r"\b(?:employment type|job type|type of job|position type)\s*[:\-]\s*full[ -]?time\b", job.description, re.I
    ):
        types.append("full-time")
    job.employment = types
    if not job.job_type:
        job.job_type = ", ".join(types)
    modes = (_labels(job.work_mode, MODES) or _labels(job.title + " " + job.location, MODES, True)
             or (["remote"] if job.remote else []) or _labels(job.description, MODES, True))
    if "hybrid" in modes:
        job.work_mode = "hybrid"
    elif "on-site" in modes and "remote" in modes and re.search(r"\b(?:days?|times?) (?:per |a )?week\b", job.description, re.I):
        job.work_mode = "hybrid"
    elif len(modes) > 1:
        job.work_mode = "flexible"
    else:
        job.work_mode = modes[0] if modes else ""
    job.remote = job.work_mode == "remote"


def fits(job, query):
    selected = query.employment
    if selected and not set(selected).intersection(job.employment):
        return False
    # Avoid conflicting full-time listings when searching for other arrangements.
    if selected and "full-time" in job.employment and "full-time" not in selected:
        return False
    return not query.work_modes or job.work_mode in query.work_modes
