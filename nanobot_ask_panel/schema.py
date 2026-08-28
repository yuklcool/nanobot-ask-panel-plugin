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

A2UI_BASIC_CATALOG_ID = "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json"
A2UI_SURFACE_ID_SCHEMA = {
    "type": "string",
    "minLength": 1,
    "maxLength": 128,
    "pattern": r"^[A-Za-z][A-Za-z0-9._:-]{0,127}$",
    "description": "Stable surface ID shared by every message in this UI stream.",
}
A2UI_VERSION_SCHEMA = {
    "type": "string",
    "enum": ["v0.9.1", "v0.9"],
    "description": "Use v0.9.1 for new surfaces; v0.9 is accepted for compatibility.",
}
A2UI_ACTION_SCHEMA = {
    "type": "object",
    "oneOf": [
        {
            "additionalProperties": False,
            "required": ["event"],
            "properties": {
                "event": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["name"],
                    "properties": {
                        "name": {"type": "string", "minLength": 1, "maxLength": 128},
                        "context": {"type": "object"},
                    },
                }
            },
        },
        {
            "additionalProperties": False,
            "required": ["functionCall"],
            "properties": {
                "functionCall": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["call"],
                    "properties": {
                        "call": {"type": "string", "minLength": 1, "maxLength": 128},
                        "args": {"type": "object"},
                        "returnType": {
                            "type": "string",
                            "enum": [
                                "string",
                                "number",
                                "boolean",
                                "array",
                                "object",
                                "any",
                                "void",
                            ],
                        },
                    },
                }
            },
        },
    ],
}
A2UI_BUTTON_COMPONENT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["id", "component", "child", "action"],
    "properties": {
        "id": {"type": "string", "minLength": 1, "maxLength": 128},
        "component": {"const": "Button"},
        "child": {
            "type": "string",
            "minLength": 1,
            "maxLength": 128,
            "description": (
                "ID of a separate Text or Icon component. Never put button text in a text field."
            ),
        },
        "variant": {"type": "string", "enum": ["default", "primary", "borderless"]},
        "action": A2UI_ACTION_SCHEMA,
        "accessibility": {"type": "object"},
        "weight": {"type": "number"},
        "checks": {"type": "array"},
        "isValid": {"type": "boolean"},
        "validationErrors": {"type": "array", "items": {"type": "string"}},
    },
}
A2UI_OTHER_COMPONENT_SCHEMA = {
    "type": "object",
    "required": ["id", "component"],
    "properties": {
        "id": {
            "type": "string",
            "minLength": 1,
            "maxLength": 128,
            "description": "Component ID. One component should use the ID root.",
        },
        "component": {
            "type": "string",
            "enum": [
                "AudioPlayer",
                "Card",
                "CheckBox",
                "ChoicePicker",
                "Column",
                "DateTimeInput",
                "Divider",
                "Icon",
                "Image",
                "List",
                "Modal",
                "Row",
                "Slider",
                "Tabs",
                "Text",
                "TextField",
                "Video",
            ],
        },
    },
    "additionalProperties": True,
}
A2UI_COMPONENT_SCHEMA = {
    "oneOf": [A2UI_BUTTON_COMPONENT_SCHEMA, A2UI_OTHER_COMPONENT_SCHEMA],
}
A2UI_MESSAGE_SCHEMA = {
    "type": "object",
    "oneOf": [
        {
            "additionalProperties": False,
            "required": ["version", "createSurface"],
            "properties": {
                "version": A2UI_VERSION_SCHEMA,
                "createSurface": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["surfaceId", "catalogId"],
                    "properties": {
                        "surfaceId": A2UI_SURFACE_ID_SCHEMA,
                        "catalogId": {
                            "type": "string",
                            "const": A2UI_BASIC_CATALOG_ID,
                        },
                        "theme": {"type": "object"},
                        "sendDataModel": {"type": "boolean"},
                    },
                },
            },
        },
        {
            "additionalProperties": False,
            "required": ["version", "updateComponents"],
            "properties": {
                "version": A2UI_VERSION_SCHEMA,
                "updateComponents": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["surfaceId", "components"],
                    "properties": {
                        "surfaceId": A2UI_SURFACE_ID_SCHEMA,
                        "components": {
                            "type": "array",
                            "minItems": 1,
                            "maxItems": 200,
                            "items": A2UI_COMPONENT_SCHEMA,
                        },
                    },
                },
            },
        },
        {
            "additionalProperties": False,
            "required": ["version", "updateDataModel"],
            "properties": {
                "version": A2UI_VERSION_SCHEMA,
                "updateDataModel": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["surfaceId", "value"],
                    "properties": {
                        "surfaceId": A2UI_SURFACE_ID_SCHEMA,
                        "path": {"type": "string", "maxLength": 512},
                        "value": {},
                    },
                },
            },
        },
        {
            "additionalProperties": False,
            "required": ["version", "deleteSurface"],
            "properties": {
                "version": A2UI_VERSION_SCHEMA,
                "deleteSurface": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["surfaceId"],
                    "properties": {"surfaceId": A2UI_SURFACE_ID_SCHEMA},
                },
            },
        },
    ],
}

RENDER_A2UI_PARAMETERS = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "messages": {
            "type": "array",
            "minItems": 1,
            "maxItems": 100,
            "items": A2UI_MESSAGE_SCHEMA,
            "description": (
                "Ordered A2UI v0.9.1 messages. A new or replaced surface must start with "
                "createSurface, followed by updateComponents and/or updateDataModel. A Button "
                "must reference a separate Text child and use action.event.name; never use the "
                "unsupported text plus action.name shorthand."
            ),
        },
        "wait_for_action": {
            "type": "boolean",
            "description": (
                "True when the UI contains a Button or other decision that must return to the "
                "agent. False for display-only cards."
            ),
        },
        "action_timeout_seconds": {
            "type": "number",
            "minimum": 5,
            "maximum": 3600,
            "description": (
                "Overall time to wait for the user Action when wait_for_action is true. "
                "Defaults to ASK_PANEL_A2UI_ACTION_TIMEOUT_SECONDS (300 seconds)."
            ),
        },
        "replace": {
            "type": "boolean",
            "description": (
                "Replace an existing stream with the same surfaceId. Use false to append only "
                "updateComponents, updateDataModel, or deleteSurface messages."
            ),
            "default": False,
        },
    },
    "required": ["messages", "wait_for_action"],
}
