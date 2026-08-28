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
A2UI_COMPONENT_ID_SCHEMA = {
    "type": "string",
    "minLength": 1,
    "maxLength": 128,
    "description": "ID of another component in this surface.",
}
A2UI_DATA_BINDING_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["path"],
    "properties": {
        "path": {
            "type": "string",
            "description": "JSON Pointer path to a value in the surface data model.",
        }
    },
}
A2UI_FUNCTION_CALL_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["call", "args"],
    "properties": {
        "call": {"type": "string", "minLength": 1, "maxLength": 128},
        "args": {"type": "object"},
        "returnType": {
            "type": "string",
            "enum": ["string", "number", "boolean", "array", "object", "any", "void"],
        },
    },
}
A2UI_DYNAMIC_STRING_SCHEMA = {
    "oneOf": [
        {"type": "string"},
        A2UI_DATA_BINDING_SCHEMA,
        A2UI_FUNCTION_CALL_SCHEMA,
    ]
}
A2UI_DYNAMIC_NUMBER_SCHEMA = {
    "oneOf": [
        {"type": "number"},
        A2UI_DATA_BINDING_SCHEMA,
        A2UI_FUNCTION_CALL_SCHEMA,
    ]
}
A2UI_DYNAMIC_BOOLEAN_SCHEMA = {
    "oneOf": [
        {"type": "boolean"},
        A2UI_DATA_BINDING_SCHEMA,
        A2UI_FUNCTION_CALL_SCHEMA,
    ]
}
A2UI_DYNAMIC_STRING_LIST_SCHEMA = {
    "oneOf": [
        {"type": "array", "items": {"type": "string"}},
        A2UI_DATA_BINDING_SCHEMA,
        A2UI_FUNCTION_CALL_SCHEMA,
    ]
}
A2UI_DYNAMIC_VALUE_SCHEMA = {
    "oneOf": [
        {"type": "string"},
        {"type": "number"},
        {"type": "boolean"},
        {"type": "array"},
        A2UI_DATA_BINDING_SCHEMA,
        A2UI_FUNCTION_CALL_SCHEMA,
    ]
}
A2UI_CHILD_LIST_SCHEMA = {
    "oneOf": [
        {"type": "array", "items": A2UI_COMPONENT_ID_SCHEMA},
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["componentId", "path"],
            "properties": {
                "componentId": A2UI_COMPONENT_ID_SCHEMA,
                "path": {
                    "type": "string",
                    "description": "Data-model path containing component property objects.",
                },
            },
        },
    ]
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
                        "context": {
                            "type": "object",
                            "additionalProperties": A2UI_DYNAMIC_VALUE_SCHEMA,
                        },
                    },
                }
            },
        },
        {
            "additionalProperties": False,
            "required": ["functionCall"],
            "properties": {"functionCall": A2UI_FUNCTION_CALL_SCHEMA},
        },
    ],
}
A2UI_ACCESSIBILITY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "label": A2UI_DYNAMIC_STRING_SCHEMA,
        "description": A2UI_DYNAMIC_STRING_SCHEMA,
    },
}
A2UI_CHECK_RULE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["condition", "message"],
    "properties": {
        "condition": A2UI_DYNAMIC_BOOLEAN_SCHEMA,
        "message": {"type": "string"},
    },
}
A2UI_CHECKABLE_PROPERTIES = {
    "checks": {"type": "array", "items": A2UI_CHECK_RULE_SCHEMA},
    "isValid": {"type": "boolean"},
    "validationErrors": {"type": "array", "items": {"type": "string"}},
}
A2UI_COMMON_COMPONENT_PROPERTIES = {
    "accessibility": A2UI_ACCESSIBILITY_SCHEMA,
    "weight": {"type": "number", "description": "Relative flex-grow weight in a Row or Column."},
}


def _a2ui_component_schema(
    name: str,
    *,
    required: list[str] | None = None,
    properties: dict | None = None,
    description: str,
) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["id", "component", *(required or [])],
        "properties": {
            "id": {
                "type": "string",
                "minLength": 1,
                "maxLength": 128,
                "description": "Unique component ID. The top-level component normally uses root.",
            },
            "component": {"const": name},
            **A2UI_COMMON_COMPONENT_PROPERTIES,
            **(properties or {}),
        },
        "description": description,
    }


_A2UI_LAYOUT_PROPERTIES = {
    "children": A2UI_CHILD_LIST_SCHEMA,
    "justify": {
        "type": "string",
        "enum": ["start", "center", "end", "spaceBetween", "spaceAround", "spaceEvenly", "stretch"],
    },
    "align": {"type": "string", "enum": ["start", "center", "end", "stretch"]},
}
_A2UI_ICON_NAMES = [
    "accountCircle",
    "add",
    "arrowBack",
    "arrowForward",
    "attachFile",
    "calendarToday",
    "call",
    "camera",
    "check",
    "close",
    "delete",
    "download",
    "edit",
    "event",
    "error",
    "fastForward",
    "favorite",
    "favoriteOff",
    "folder",
    "help",
    "home",
    "info",
    "locationOn",
    "lock",
    "lockOpen",
    "mail",
    "menu",
    "moreVert",
    "moreHoriz",
    "notificationsOff",
    "notifications",
    "pause",
    "payment",
    "person",
    "phone",
    "photo",
    "play",
    "print",
    "refresh",
    "rewind",
    "search",
    "send",
    "settings",
    "share",
    "shoppingCart",
    "skipNext",
    "skipPrevious",
    "star",
    "starHalf",
    "starOff",
    "stop",
    "upload",
    "visibility",
    "visibilityOff",
    "volumeDown",
    "volumeMute",
    "volumeOff",
    "volumeUp",
    "warning",
]

A2UI_COMPONENT_SCHEMAS = [
    _a2ui_component_schema(
        "Text",
        required=["text"],
        properties={
            "text": A2UI_DYNAMIC_STRING_SCHEMA,
            "variant": {"type": "string", "enum": ["h1", "h2", "h3", "h4", "h5", "caption", "body"]},
        },
        description="Text with optional basic Markdown and a semantic style variant.",
    ),
    _a2ui_component_schema(
        "Image",
        required=["url"],
        properties={
            "url": A2UI_DYNAMIC_STRING_SCHEMA,
            "description": A2UI_DYNAMIC_STRING_SCHEMA,
            "fit": {"type": "string", "enum": ["contain", "cover", "fill", "none", "scaleDown"]},
            "variant": {
                "type": "string",
                "enum": ["icon", "avatar", "smallFeature", "mediumFeature", "largeFeature", "header"],
            },
        },
        description="Image loaded from a URL or dynamic string value.",
    ),
    _a2ui_component_schema(
        "Icon",
        required=["name"],
        properties={
            "name": {
                "oneOf": [
                    {"type": "string", "enum": _A2UI_ICON_NAMES},
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["svgPath"],
                        "properties": {"svgPath": {"type": "string"}},
                    },
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["path"],
                        "properties": {"path": {"type": "string"}},
                    },
                ]
            }
        },
        description="Built-in icon name or a custom path definition.",
    ),
    _a2ui_component_schema(
        "Video",
        required=["url"],
        properties={"url": A2UI_DYNAMIC_STRING_SCHEMA},
        description="Video player for a URL or dynamic string value.",
    ),
    _a2ui_component_schema(
        "AudioPlayer",
        required=["url"],
        properties={
            "url": A2UI_DYNAMIC_STRING_SCHEMA,
            "description": A2UI_DYNAMIC_STRING_SCHEMA,
        },
        description="Audio player with an optional accessible description.",
    ),
    _a2ui_component_schema(
        "Row",
        required=["children"],
        properties=_A2UI_LAYOUT_PROPERTIES,
        description="Horizontal layout containing referenced child components.",
    ),
    _a2ui_component_schema(
        "Column",
        required=["children"],
        properties=_A2UI_LAYOUT_PROPERTIES,
        description="Vertical layout containing referenced child components.",
    ),
    _a2ui_component_schema(
        "List",
        required=["children"],
        properties={
            "children": A2UI_CHILD_LIST_SCHEMA,
            "direction": {"type": "string", "enum": ["vertical", "horizontal"]},
            "align": {"type": "string", "enum": ["start", "center", "end", "stretch"]},
            "listStyle": {"type": "string", "enum": ["ordered", "unordered", "none"]},
        },
        description="Vertical or horizontal list of referenced child components.",
    ),
    _a2ui_component_schema(
        "Card",
        required=["child"],
        properties={"child": A2UI_COMPONENT_ID_SCHEMA},
        description="Card containing one referenced child; use a Row or Column for multiple items.",
    ),
    _a2ui_component_schema(
        "Tabs",
        required=["tabs"],
        properties={
            "tabs": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["title", "child"],
                    "properties": {
                        "title": A2UI_DYNAMIC_STRING_SCHEMA,
                        "child": A2UI_COMPONENT_ID_SCHEMA,
                    },
                },
            }
        },
        description="Tabbed view whose entries reference separately defined child components.",
    ),
    _a2ui_component_schema(
        "Modal",
        required=["trigger", "content"],
        properties={
            "trigger": A2UI_COMPONENT_ID_SCHEMA,
            "content": A2UI_COMPONENT_ID_SCHEMA,
        },
        description="Modal with referenced trigger and content components.",
    ),
    _a2ui_component_schema(
        "Divider",
        properties={"axis": {"type": "string", "enum": ["horizontal", "vertical"]}},
        description="Horizontal or vertical divider.",
    ),
    _a2ui_component_schema(
        "Button",
        required=["child", "action"],
        properties={
            "child": A2UI_COMPONENT_ID_SCHEMA,
            "variant": {"type": "string", "enum": ["default", "primary", "borderless"]},
            "action": A2UI_ACTION_SCHEMA,
            **A2UI_CHECKABLE_PROPERTIES,
        },
        description="Action button referencing a separate Text or Icon child component.",
    ),
    _a2ui_component_schema(
        "TextField",
        required=["label"],
        properties={
            "label": A2UI_DYNAMIC_STRING_SCHEMA,
            "value": A2UI_DYNAMIC_STRING_SCHEMA,
            "variant": {"type": "string", "enum": ["longText", "number", "shortText", "obscured"]},
            "validationRegexp": {"type": "string"},
            **A2UI_CHECKABLE_PROPERTIES,
        },
        description="Single-line, multiline, numeric, or obscured text input.",
    ),
    _a2ui_component_schema(
        "CheckBox",
        required=["label", "value"],
        properties={
            "label": A2UI_DYNAMIC_STRING_SCHEMA,
            "value": A2UI_DYNAMIC_BOOLEAN_SCHEMA,
            **A2UI_CHECKABLE_PROPERTIES,
        },
        description="Boolean checkbox with a label and literal or data-bound value.",
    ),
    _a2ui_component_schema(
        "ChoicePicker",
        required=["options", "value"],
        properties={
            "label": A2UI_DYNAMIC_STRING_SCHEMA,
            "variant": {"type": "string", "enum": ["multipleSelection", "mutuallyExclusive"]},
            "options": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["label", "value"],
                    "properties": {
                        "label": A2UI_DYNAMIC_STRING_SCHEMA,
                        "value": {"type": "string"},
                    },
                },
            },
            "value": A2UI_DYNAMIC_STRING_LIST_SCHEMA,
            "displayStyle": {"type": "string", "enum": ["checkbox", "chips"]},
            "filterable": {"type": "boolean"},
            **A2UI_CHECKABLE_PROPERTIES,
        },
        description="Single- or multiple-selection input backed by stable string values.",
    ),
    _a2ui_component_schema(
        "Slider",
        required=["max", "value"],
        properties={
            "label": A2UI_DYNAMIC_STRING_SCHEMA,
            "min": {"type": "number"},
            "max": {"type": "number"},
            "value": A2UI_DYNAMIC_NUMBER_SCHEMA,
            **A2UI_CHECKABLE_PROPERTIES,
        },
        description="Numeric slider with literal or data-bound current value.",
    ),
    _a2ui_component_schema(
        "DateTimeInput",
        required=["value"],
        properties={
            "value": A2UI_DYNAMIC_STRING_SCHEMA,
            "enableDate": {"type": "boolean"},
            "enableTime": {"type": "boolean"},
            "min": A2UI_DYNAMIC_STRING_SCHEMA,
            "max": A2UI_DYNAMIC_STRING_SCHEMA,
            "label": A2UI_DYNAMIC_STRING_SCHEMA,
            **A2UI_CHECKABLE_PROPERTIES,
        },
        description="Date and/or time input using an ISO 8601 string value.",
    ),
]
A2UI_COMPONENT_SCHEMA = {"oneOf": A2UI_COMPONENT_SCHEMAS}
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
A2UI_MESSAGES_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "maxItems": 100,
    "items": A2UI_MESSAGE_SCHEMA,
}

RENDER_A2UI_PARAMETERS = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "messages": {
            **A2UI_MESSAGES_SCHEMA,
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
                "Start a new interaction instance with a fresh record, even when reusing the "
                "same surfaceId; previous interaction history remains visible. Use false only "
                "to append updateComponents, updateDataModel, or deleteSurface messages to the "
                "latest interaction instance."
            ),
            "default": False,
        },
    },
    "required": ["messages", "wait_for_action"],
}
