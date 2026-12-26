"""Deliberately broken and corrected fixture implementations."""

def before(status: str) -> str:
    if status == "confirmed":
        return "record_success"
    if status == "rejected":
        return "record_failure"
    return "retry"


def after(status: str) -> str:
    if status == "confirmed":
        return "record_success"
    if status == "rejected":
        return "record_failure"
    return "reconcile_original_reference"
