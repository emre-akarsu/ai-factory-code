"""Scoring shared by the eval runners. Standard library only."""
import json
import re

CHECK_KEYS = {"must_mention", "must_not", "must_include", "tolerance"}
REVIEW_KEYS = {"must_mention", "must_not", "must_include", "flags"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DEFAULT_TOLERANCE = 0.01


def front_matter(text):
    out, lines = {}, text.splitlines()
    if not lines or lines[0].strip() != "---":
        return out
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" in line:
            key, value = line.split(":", 1)
            out[key.strip()] = value.strip()
    return out


def template(value):
    """Describe the shape of the expected answer without giving its values."""
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "date YYYY-MM-DD" if DATE.match(value) else "string"
    if value is None:
        return "null"
    if isinstance(value, list):
        return [template(value[0])] if value else []
    return {k: template(v) for k, v in value.items() if k not in CHECK_KEYS}


def norm(text):
    return re.sub(r"[\s_\-]+", " ", str(text)).strip().lower()


def compare(expected, actual, tol, path, failures):
    if isinstance(expected, bool):
        if actual is not expected:
            failures.append(f"{path}: expected {expected}, got {actual!r}")
    elif isinstance(expected, (int, float)):
        if isinstance(actual, bool) or not isinstance(actual, (int, float)):
            failures.append(f"{path}: expected number {expected}, got {actual!r}")
        elif abs(float(actual) - float(expected)) > tol:
            failures.append(f"{path}: expected {expected}, got {actual}")
    elif isinstance(expected, str):
        if not isinstance(actual, str) or norm(actual) != norm(expected):
            failures.append(f"{path}: expected {expected!r}, got {actual!r}")
    elif expected is None:
        if actual is not None:
            failures.append(f"{path}: expected null, got {actual!r}")
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            failures.append(f"{path}: expected a list of {len(expected)}, got {actual!r}")
            return
        left = list(actual)
        for n, item in enumerate(expected):
            for candidate in left:
                trial = []
                compare(item, candidate, tol, f"{path}[{n}]", trial)
                if not trial:
                    left.remove(candidate)
                    break
            else:
                failures.append(f"{path}[{n}]: no matching item for {item!r}")
    elif isinstance(expected, dict):
        if not isinstance(actual, dict):
            failures.append(f"{path}: expected an object, got {actual!r}")
            return
        for key, value in expected.items():
            if key in CHECK_KEYS or key in REVIEW_KEYS:
                continue
            if key not in actual:
                failures.append(f"{path}.{key}: missing")
            else:
                compare(value, actual[key], tol, f"{path}.{key}", failures)


def score(case, answer):
    expected = case["expected"]
    tol = float(expected.get("tolerance", DEFAULT_TOLERANCE))
    failures = []
    compare(expected, answer, tol, "$", failures)
    review = [{"check": k, "wanted": expected[k]} for k in sorted(REVIEW_KEYS) if k in expected]
    return failures, review


def extract_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the reply")
    return json.loads(text[start:end + 1])


def read_cases(path, approved_only=True):
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    rows = [r for r in rows if not r.get("example")]
    return [r for r in rows if r.get("owner_approved") is True] if approved_only else rows
