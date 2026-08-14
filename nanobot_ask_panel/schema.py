"""JSON schemas exposed to nanobot's LLM tool interface."""

QUESTION_FIELDS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "maxItems": 100,
    "description": "Questions to show together in one browser form.",
    "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["id", "label", "type"],
        "properties": {
            "id": {
                "type": "string",
                "minLength": 1,
                "maxLength": 64,
                "description": (
                    "Stable answer key. Start with a letter and use only letters, numbers, ., _, or -."
                ),
            },
            "label": {
                "type": "string",
                "minLength": 1,
                "maxLength": 500,
                "description": "Question text shown to the user.",
            },
            "type": {
                "type": "string",
                "enum": [
                    "text",
                    "textarea",
                    "select",
                    "multiselect",
                    "number",
                    "date",
                    "file",
                ],
                "description": "Browser control used for the answer.",
            },
            "options": {
                "type": "array",
                "minItems": 1,
                "items": {"type": "string", "minLength": 1, "maxLength": 200},
                "description": "Required choices for select and multiselect fields.",
            },
            "placeholder": {
                "type": "string",
                "maxLength": 500,
                "description": "Optional input placeholder.",
            },
            "min": {"type": "number", "description": "Minimum number value."},
            "max": {"type": "number", "description": "Maximum number value."},
            "step": {"type": "number", "description": "Positive number input step."},
            "accept": {
                "type": "string",
                "maxLength": 500,
                "description": "Optional file MIME or extension filter, such as image/* or .pdf.",
            },
            "required": {
                "type": "boolean",
                "description": "Whether an answer is required. Defaults to true.",
            },
        },
    },
}

ASK_USER_QUESTIONS_PARAMETERS = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "title": {
            "type": "string",
            "maxLength": 500,
            "description": "Optional form heading.",
        },
        "questions": QUESTION_FIELDS_SCHEMA,
    },
    "required": ["questions"],
}

GET_PANEL_QUEUE_PARAMETERS = {
    "type": "object",
    "additionalProperties": False,
    "properties": {},
}
