REG_OK = 0
REG_FAIL = -1
REG_WARN = 1

RG_DONE = 0
RG_NOTENR = -1
RG_GRADED = -2
RG_HOLD = -3
RG_DROPCLOSE = -4
RG_ADDCLOSE = -5
RG_ALRENR = -6
RG_NOPRE = -7
RG_MAXCRD = -8
RG_WAITED = 2

CW_INPROG = "  "
CW_WDRAW = "W "

DB_ERROR_MESSAGE = "A database error occurred. No changes were made."

MESSAGES = {
    RG_DONE: "Done.",
    RG_WAITED: "Section full -- student placed on the waitlist.",
    RG_NOTENR: "Student is not enrolled in that section.",
    RG_GRADED: "Cannot drop: a grade has already been posted.",
    RG_HOLD: "Cannot proceed: student has a registration hold.",
    RG_DROPCLOSE: "Cannot drop: the drop deadline has passed.",
    RG_ADDCLOSE: "Cannot add: registration for this term is closed.",
    RG_ALRENR: "Student is already enrolled in that section.",
    RG_NOPRE: "Cannot add: prerequisites are not satisfied.",
    RG_MAXCRD: "Cannot add: would exceed the term credit limit.",
}

SUCCESS_CODES = {RG_DONE, RG_WAITED}


def message_for(result_code: int) -> str:
    return MESSAGES.get(result_code, DB_ERROR_MESSAGE)


def is_success(result_code: int) -> bool:
    return result_code in SUCCESS_CODES

