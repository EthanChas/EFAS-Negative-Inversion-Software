"""The Favorites tab's list: the modules and plugin modules a person uses a lot, in the order they keep them - no Qt.

A module is named by its key: the controller's own key for the built-in ones ("exposure", "tonecurve"...), and `plugin:<plugin id>:<title>` for a module a plugin added. The list is
kept in the settings (quick_modules); a key whose module is not there now (a plugin that is switched off, a module this version no longer has) stays in the list and comes back with
it, but is not shown."""

MAX_ITEMS = 80
PLUGIN_PREFIX = "plugin:"


def plugin_key(plugin_id: str, title: str) -> str:
    return f"{PLUGIN_PREFIX}{plugin_id}:{title}"


def is_plugin_key(key: str) -> bool:
    return key.startswith(PLUGIN_PREFIX)


def clean(value) -> list[str]:
    """A list of keys from whatever the settings file held: strings only, each once, in order."""
    out: list[str] = []
    if isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, str) and item.strip() and item[:200] not in out:
                out.append(item[:200])
    return out[:MAX_ITEMS]


def add(keys: list[str], key: str) -> list[str]:
    """`key` at the end of the list (where a newly starred module goes), unless it is already in."""
    return list(keys) if key in keys else clean([*keys, key])


def remove(keys: list[str], key: str) -> list[str]:
    return [k for k in keys if k != key]


def move(keys: list[str], key: str, step: int, shown: list[str] | None = None) -> list[str]:
    """`key` moved `step` places up (negative) or down (positive) among the keys that are *shown*: a key whose module is away (a switched-off plugin) is stepped over, so one press
    always moves the module the person sees past the next one they see. Without `shown` every key counts."""
    keys = list(keys)
    if key not in keys:
        return keys
    visible = [k for k in keys if shown is None or k in shown]
    if key not in visible:
        return keys
    target = visible.index(key) + step
    if not 0 <= target < len(visible):
        return keys
    other = visible[target]
    i, j = keys.index(key), keys.index(other)
    keys.pop(i)
    keys.insert(j, key)
    return keys


def to_top(keys: list[str], key: str) -> list[str]:
    return [key, *[k for k in keys if k != key]] if key in keys else list(keys)


def arrange(keys: list[str], available: dict[str, object]) -> list[object]:
    """The modules of the list that are there now, in the list's order. `available` maps a key to its module."""
    return [available[k] for k in keys if k in available]
